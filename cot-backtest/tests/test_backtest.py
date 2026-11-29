import numpy as np
import pandas as pd
import pytest

from src.backtest import cell_stats, episode_starts, independent_idx, threshold


def test_episode_starts_groups_consecutive_weeks():
    sig = np.array([0, 1, 1, 1, 0, 0, 1, 0, 1, 1], bool)
    assert list(episode_starts(sig)) == [1, 6, 8]


def test_independent_idx_spacing():
    assert list(independent_idx(np.array([1, 3, 10, 12, 30]), 8)) == [1, 10, 30]


def test_threshold_zscore_matches_normal_quantiles():
    hi, lo = threshold("z156", 90)
    assert hi == pytest.approx(1.2816, abs=1e-3) and lo == -hi
    assert threshold("pct156", 80) == (80, 20)


def test_cell_stats_reference_and_diff():
    y = np.array([0.01, 0.02, -0.01, 0.03, 0.0, 0.04, -0.02, 0.01, 0.02, 0.0] * 10)
    sig = np.zeros(len(y), bool); sig[[10, 11, 40, 41, 42, 70, 90]] = True
    s = cell_stats(y, sig, None, 4)
    assert s["n_obs"] == 7 and s["n_episodes"] == 4
    assert s["ref_mean"] == pytest.approx(y.mean())
    assert s["diff_vs_ref"] == pytest.approx(y[sig].mean() - y.mean())


def test_filtered_reference_uses_same_trend_state():
    y = np.r_[np.full(50, 0.10), np.full(50, -0.10)]
    filt = np.r_[np.ones(50, bool), np.zeros(50, bool)]
    sig = np.zeros(100, bool); sig[5:8] = True
    assert cell_stats(y, sig & filt, filt, 4)["ref_mean"] == pytest.approx(0.10)


def test_newey_west_not_reported_with_too_few_episodes():
    rng = np.random.default_rng(0)
    y = rng.normal(0, 0.05, 300)
    sig = np.zeros(300, bool); sig[[10, 11, 12, 100]] = True  # 2 épisodes
    assert np.isnan(cell_stats(y, sig, None, 4)["nw_p"])
