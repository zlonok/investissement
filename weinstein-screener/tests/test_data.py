from datetime import datetime, timezone

import numpy as np
import pandas as pd

from weinstein.data import align_benchmark, split_partial_week, to_weekly, week_is_closed


def _daily(dates, closes, volumes=None):
    idx = pd.DatetimeIndex(pd.to_datetime(dates))
    c = np.asarray(closes, dtype=float)
    return pd.DataFrame({"Open": c - 1, "High": c + 2, "Low": c - 2, "Close": c,
                         "Volume": volumes if volumes is not None else np.full(len(c), 100.0)}, index=idx)


def test_weekly_resample_ohlcv_and_friday_label():
    # Mon 2024-03-25 .. Thu 2024-03-28 (Good Friday closed), then Mon-Fri next week
    dates = ["2024-03-25", "2024-03-26", "2024-03-27", "2024-03-28",
             "2024-04-01", "2024-04-02", "2024-04-03", "2024-04-04", "2024-04-05"]
    closes = [10, 12, 11, 13, 20, 21, 19, 22, 23]
    w = to_weekly(_daily(dates, closes, np.arange(1, 10) * 10.0))
    assert list(w.index) == [pd.Timestamp("2024-03-29"), pd.Timestamp("2024-04-05")]
    first = w.iloc[0]
    assert first["Open"] == 9 and first["Close"] == 13
    assert first["High"] == 15 and first["Low"] == 8
    assert first["Volume"] == 10 + 20 + 30 + 40
    assert first["last_day"] == pd.Timestamp("2024-03-28")
    assert w.iloc[1]["Open"] == 19 and w.iloc[1]["Close"] == 23 and w.iloc[1]["Volume"] == 50 + 60 + 70 + 80 + 90


def test_weekly_resample_missing_volume_is_nan():
    d = _daily(["2024-01-08", "2024-01-09"], [1, 2])
    d["Volume"] = np.nan
    assert np.isnan(to_weekly(d)["Volume"].iloc[0])


def test_partial_week_detection():
    friday = pd.Timestamp("2026-11-20")
    assert not week_is_closed(friday, datetime(2026, 11, 20, 15, tzinfo=timezone.utc))
    assert week_is_closed(friday, datetime(2026, 11, 20, 22, tzinfo=timezone.utc))
    assert week_is_closed(friday, datetime(2026, 11, 21, 9, tzinfo=timezone.utc))
    w = to_weekly(_daily(["2026-11-13", "2026-11-17", "2026-11-18"], [1, 2, 3]))
    closed, partial = split_partial_week(w, datetime(2026, 11, 18, 18, tzinfo=timezone.utc))
    assert list(closed.index) == [pd.Timestamp("2026-11-13")]
    assert list(partial.index) == [pd.Timestamp("2026-11-20")]


def test_benchmark_alignment_ffill_limited_to_one_week():
    idx = pd.date_range("2024-01-05", periods=6, freq="W-FRI")
    stock = pd.DataFrame({"Close": np.arange(6.0)}, index=idx)
    bench = pd.DataFrame({"Close": [10.0, 12.0, 15.0]}, index=idx[[0, 2, 5]])  # weeks 1, 3, 4 missing
    aligned = align_benchmark(stock, bench)
    assert aligned.iloc[0] == 10 and aligned.iloc[1] == 10     # 1 missing week -> ffill
    assert aligned.iloc[2] == 12 and aligned.iloc[3] == 12     # first of 2 missing -> ffill
    assert np.isnan(aligned.iloc[4])                           # second missing -> NaN
    assert aligned.iloc[5] == 15
