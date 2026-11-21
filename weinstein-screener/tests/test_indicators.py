import numpy as np
import pandas as pd
import pytest

from conftest import four_stage_path, weekly_frame
from weinstein.indicators import compute_indicators
from weinstein.pipeline import analyze
from weinstein.stages import classify_stages


def _run(frame, cfg, bench=None):
    return classify_stages(compute_indicators(frame, bench, cfg.ind), cfg.stages["confirm_weeks"])


def test_ma_and_slope_formula(cfg):
    w = weekly_frame(np.linspace(100, 200, 60))
    df = compute_indicators(w, None, cfg.ind)
    t = 50
    ma = w["Close"].iloc[t - 29:t + 1].mean()
    ma4 = w["Close"].iloc[t - 33:t - 3].mean()
    assert df["ma"].iloc[t] == pytest.approx(ma)
    assert df["slope"].iloc[t] == pytest.approx((ma / ma4 - 1) / 4 * 100)
    assert df["slope_dir"].iloc[t] == 1
    assert np.isnan(df["slope"].iloc[32]) and not np.isnan(df["slope"].iloc[33])


def test_mansfield_rs_formula_and_alignment(cfg):
    rng = np.random.default_rng(1)
    stock = weekly_frame(100 * np.exp(np.cumsum(rng.normal(0.002, 0.03, 120))))
    bench_close = pd.Series(1000 * np.exp(np.cumsum(rng.normal(0.001, 0.02, 120))), index=stock.index)
    df = compute_indicators(stock, bench_close, cfg.ind)
    t = 100
    rs = stock["Close"] / bench_close
    expected = (rs.iloc[t] / rs.iloc[t - 51:t + 1].mean() - 1) * 100
    assert df["mrs"].iloc[t] == pytest.approx(expected)
    assert np.isnan(df["mrs"].iloc[50]) and not np.isnan(df["mrs"].iloc[51])
    assert df["mrs_slope"].iloc[t] == pytest.approx(df["mrs"].iloc[t] - df["mrs"].iloc[t - 4])
    crosses = df["mrs_cross"]
    signs = np.sign(df["mrs"])
    for i in np.flatnonzero(crosses.to_numpy()):
        assert signs.iloc[i] != signs.iloc[i - 1]


def _base_then_breakout(breakout_volume):
    close = np.r_[np.full(40, 100.0), 105.0, 107.0, 108.0]
    vol = np.full(len(close), 1e6)
    vol[40] = breakout_volume
    return weekly_frame(close, vol)


def test_breakout_with_volume(cfg):
    df = compute_indicators(_base_then_breakout(3e6), None, cfg.ind)
    assert df["base_high"].iloc[40] == pytest.approx(101.0)       # previous 26 highs, current excluded
    assert df["breakout_up"].iloc[40] and not df["breakout_up"].iloc[41]  # follow-through is not a new event
    assert df["vol_ratio"].iloc[40] == pytest.approx(3.0)
    assert df["breakout_vol_ok"].iloc[40] == 1
    assert df["weeks_since_up"].iloc[42] == 2 and df["fresh_up"].iloc[42]
    assert df["last_up_vol_ok"].iloc[42] == 1


def test_breakout_without_enough_volume(cfg):
    df = compute_indicators(_base_then_breakout(1.5e6), None, cfg.ind)
    assert df["breakout_up"].iloc[40]
    assert df["breakout_vol_ok"].iloc[40] == 0
    assert df["last_up_vol_ratio"].iloc[42] == pytest.approx(1.5)


def test_breakout_volume_missing_is_not_evaluable(cfg):
    df = compute_indicators(_base_then_breakout(0.0), None, cfg.ind)
    assert df["breakout_up"].iloc[40]
    assert np.isnan(df["breakout_vol_ok"].iloc[40])
    assert np.isnan(df["last_up_vol_ok"].iloc[42])


def test_breakdown_symmetric(cfg):
    w = weekly_frame(np.r_[np.full(40, 100.0), 94.0, 92.0])
    df = compute_indicators(w, None, cfg.ind)
    assert df["base_low"].iloc[40] == pytest.approx(99.0)
    assert df["breakout_down"].iloc[40] and not df["breakout_down"].iloc[41]


def test_no_look_ahead(cfg):
    rng = np.random.default_rng(7)
    n = 300
    stock = weekly_frame(100 * np.exp(np.cumsum(rng.normal(0.001, 0.04, n))) * four_stage_path()[:n] / 100,
                         rng.uniform(5e5, 3e6, n))
    bench = pd.Series(1000 * np.exp(np.cumsum(rng.normal(0.001, 0.02, n))), index=stock.index)
    full = _run(stock, cfg, bench)
    for t in (90, 150, 210, 260, n - 1):
        trunc = _run(stock.iloc[:t + 1], cfg, bench.iloc[:t + 1])
        pd.testing.assert_series_equal(full.iloc[t], trunc.iloc[t], check_names=False)
        pd.testing.assert_frame_equal(full.iloc[:t + 1], trunc)


def test_insufficient_history_is_flagged(cfg):
    idx = pd.bdate_range("2024-01-01", periods=60 * 5)
    c = np.linspace(10, 20, len(idx))
    daily = pd.DataFrame({"Open": c, "High": c, "Low": c, "Close": c, "Volume": 1e5}, index=idx)
    res = analyze("NEW", daily, "^GSPC", daily, cfg)
    assert not res.summary["sufficient"]
    assert res.summary["signal"] == "HISTORIQUE INSUFFISANT"
