import numpy as np
import pytest

from conftest import four_stage_path, weekly_frame
from weinstein.indicators import compute_indicators
from weinstein.stages import classify_stages, raw_stage


@pytest.fixture
def staged(cfg):
    w = weekly_frame(four_stage_path())
    return classify_stages(compute_indicators(w, None, cfg.ind), cfg.stages["confirm_weeks"])


@pytest.mark.parametrize("week,expected", [
    (70, 1),    # initial base: flat MA, no prior trend
    (120, 2),   # advance
    (195, 3),   # top: MA flattened after an advance
    (240, 4),   # decline
    (325, 1),   # new base after the decline
])
def test_series_goes_through_four_stages(staged, week, expected):
    assert staged["stage"].iloc[week] == expected


def test_stage_order_through_cycle(staged):
    seq = staged["stage"][staged["stage"] > 0]
    changes = seq[seq.ne(seq.shift())].tolist()
    # collapse into the sequence of distinct phases
    assert changes[:5] == [1, 2, 3, 4, 1]


def test_rules_table():
    assert raw_stage(1, True, 1, 4) == 2
    assert raw_stage(-1, False, 3, 2) == 4
    assert raw_stage(0, True, 2, 2) == 3
    assert raw_stage(0, False, 4, 4) == 1
    assert raw_stage(0, True, None, None) == 1
    assert raw_stage(1, False, 2, 2) == 2          # pullback in Stage 2 (alert)
    assert raw_stage(1, False, 3, 2) == 3
    assert raw_stage(1, False, 1, 4) == 1          # documented deviation
    assert raw_stage(-1, True, 4, 4) == 1
    assert raw_stage(-1, True, 2, 2) == 3


def test_stage2_alert_when_close_below_ma(cfg):
    path = np.r_[100 * 1.01 ** np.arange(80), 100 * 1.01 ** 79 * 0.8]  # MA30 lags ~14% behind a 1%/week trend
    df = classify_stages(compute_indicators(weekly_frame(path), None, cfg.ind), 2)
    last = df.iloc[-1]
    assert last["stage"] == 2 and last["stage_alert"] and last["Close"] < last["ma"]


def test_anti_flicker_needs_consecutive_weeks(cfg):
    df = compute_indicators(weekly_frame(np.linspace(100, 300, 80)), None, cfg.ind)
    df["slope_dir"] = 1.0
    df["above"] = True
    df.loc[df.index[50], ["slope_dir", "above"]] = [-1.0, False]      # one-week blip
    df.loc[df.index[60:62], ["slope_dir", "above"]] = [-1.0, False]   # two weeks -> confirmed
    out = classify_stages(df, confirm_weeks=2)
    assert out["stage"].iloc[50] == 2 and out["stage_pending"].iloc[50] == 4
    assert out["stage"].iloc[51] == 2 and out["stage_pending"].iloc[51] == 0
    assert out["stage"].iloc[60] == 2 and out["stage"].iloc[61] == 4
    one = classify_stages(df, confirm_weeks=1)
    assert one["stage"].iloc[50] == 4
