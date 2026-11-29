import numpy as np
import pandas as pd
import pytest

from src import align
from src.config import load_set
from src.indicators import compute_indicators, cot_index, pct_rank, zscore

MS = load_set("commodities")


def synthetic_cot(n=400, seed=0):
    rng = np.random.default_rng(seed)
    dates = pd.date_range("2006-06-13", periods=n, freq="7D")
    return pd.DataFrame({
        "market": "gold", "report_date": dates, "oi": rng.integers(2e5, 4e5, n),
        "mm_long": rng.integers(5e4, 1.5e5, n), "mm_short": rng.integers(1e4, 8e4, n),
        "pm_long": rng.integers(1e4, 5e4, n), "pm_short": rng.integers(5e4, 1.2e5, n)})


INDICATORS = [c for c in compute_indicators(synthetic_cot(), MS).columns if c not in ("market", "report_date")]


@pytest.mark.parametrize("t", [200, 300, 399])
def test_no_lookahead_in_indicators(t):
    """La valeur à t calculée sur la série complète = celle calculée avec uniquement les données jusqu'à t."""
    cot = synthetic_cot()
    full = compute_indicators(cot, MS).set_index("report_date")
    trunc = compute_indicators(cot.iloc[: t + 1], MS).set_index("report_date")
    d = cot["report_date"].iloc[t]
    pd.testing.assert_series_equal(full.loc[d, INDICATORS], trunc.loc[d, INDICATORS], check_names=False)


def test_future_change_does_not_alter_past_indicators():
    cot = synthetic_cot()
    base = compute_indicators(cot, MS).set_index("report_date")
    cot2 = cot.copy()
    cot2.loc[300:, ["mm_long", "mm_short", "pm_long", "oi"]] *= 3  # on bouleverse le futur
    alt = compute_indicators(cot2, MS).set_index("report_date")
    cut = cot["report_date"].iloc[299]
    pd.testing.assert_frame_equal(base.loc[:cut, INDICATORS], alt.loc[:cut, INDICATORS])


def test_indicator_known_values():
    s = pd.Series([1.0, 2, 3, 4, 5, 3])
    assert cot_index(s, 5).iloc[4] == 100
    assert cot_index(s, 5).iloc[5] == pytest.approx(100 / 3)  # fenêtre [2,3,4,5,3] : (3-2)/(5-2)
    assert pct_rank(s, 5).iloc[5] == pytest.approx(60)  # 3 valeurs sur 5 <= 3 (2, 3, 3)
    assert np.isnan(zscore(s, 5).iloc[3])  # fenêtre incomplète


@pytest.mark.parametrize("report,expected", [
    ("2025-11-10", "2025-11-14"), ("2025-11-25", "2025-12-01"),  # Thanksgiving -> lundi
    ("2025-12-23", "2025-12-29"), ("2025-12-30", "2026-01-05"),  # Noël / Nouvel An jeudi
    ("2024-07-02", "2024-07-08"),  # 4 juillet jeudi -> lundi
    ("2024-01-16", "2024-01-19"),  # semaine normale
])
def test_publication_date_matches_cftc_calendar(report, expected, monkeypatch):
    monkeypatch.setattr(align, "SHUTDOWN_PUBLICATION", {})
    assert align.publication_date(pd.Timestamp(report)) == pd.Timestamp(expected)


def test_publication_shifted_report_dates_use_nominal_tuesday():
    # 2007-01-03 (mercredi, deuil Ford) et 2007-12-24 (lundi) : publication le vendredi de la même semaine
    assert align.publication_date(pd.Timestamp("2007-01-03")).day_of_week == 4
    assert align.publication_date(pd.Timestamp("2007-12-24")) == pd.Timestamp("2007-12-28")


def test_shutdown_override():
    assert align.publication_date(pd.Timestamp("2025-10-07")) == pd.Timestamp("2025-11-21")


def test_entry_strictly_after_publication():
    days = pd.bdate_range("2024-01-01", "2024-02-29")
    fri = pd.Timestamp("2024-01-19")
    assert align.entry_date(fri, days) == pd.Timestamp("2024-01-22")  # jamais le jour même
    assert align.entry_date(pd.Timestamp("2024-01-20"), days) == pd.Timestamp("2024-01-22")  # publication un samedi


def test_dataset_entry_after_publication_after_report_and_returns_from_entry():
    cot = synthetic_cot(n=700)
    ind = compute_indicators(cot, MS)
    days = pd.bdate_range("2006-01-01", "2021-01-01")
    px = pd.DataFrame({"gold": np.linspace(100, 300, len(days))}, index=days)
    ds = align.build_dataset(ind, px, MS)
    assert (ds["pub_date"] > ds["report_date"]).all() and (ds["entry_date"] > ds["pub_date"]).all()
    assert ds["entry_date"].min() >= align.BACKTEST_START
    r = ds.iloc[10]
    exp = px["gold"].iloc[px.index.searchsorted(r["entry_date"] + pd.Timedelta(weeks=4))] / r["entry_price"] - 1
    assert r["ret_4w"] == pytest.approx(exp)


def test_trend_flag_uses_only_past_prices():
    """Modifier les prix après la publication ne change pas le drapeau de tendance connu à la publication."""
    days = pd.bdate_range("2006-01-01", "2021-01-01")
    rng = np.random.default_rng(1)
    close = pd.Series(100 + np.cumsum(rng.normal(0, 1, len(days))), index=days)
    t = pd.Timestamp("2015-06-12")
    a = align.weekly_trend(close).set_index("week_end").loc[:t]
    close2 = close.copy(); close2[close2.index > t] *= 5
    b = align.weekly_trend(close2).set_index("week_end").loc[:t]
    pd.testing.assert_frame_equal(a, b)
