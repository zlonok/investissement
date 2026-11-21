import math

import numpy as np
import pandas as pd

from conftest import weekly_frame
from weinstein.indicators import compute_indicators
from weinstein.signals import (NA, OK, SIGNAL_BUY, SIGNAL_NEUTRAL, SIGNAL_REDUCE, SIGNAL_SELL,
                               SIGNAL_WATCH, checklist, derive_signal, evaluate, score)
from weinstein.stages import classify_stages


def _row(**kw):
    base = dict(stage=2, stage_alert=False, stage_weeks=10, Close=110.0, ma=100.0, slope=0.5, slope_dir=1.0,
                mrs=5.0, mrs_dir=1.0, weeks_since_up=1.0, weeks_since_down=math.nan,
                last_up_vol_ratio=2.5, last_up_vol_ok=1.0, base_high=105.0)
    base.update(kw)
    return pd.Series(base)


def _sig(cfg, **kw):
    return derive_signal(_row(**kw), cfg.ind, cfg.signals, 2)


def test_signals(cfg):
    assert _sig(cfg) == SIGNAL_BUY
    assert _sig(cfg, last_up_vol_ok=0.0) == SIGNAL_NEUTRAL
    assert _sig(cfg, weeks_since_up=8.0) == SIGNAL_NEUTRAL
    assert _sig(cfg, mrs_dir=-1.0) == SIGNAL_NEUTRAL
    assert _sig(cfg, stage_alert=True) == SIGNAL_REDUCE
    assert _sig(cfg, stage=3) == SIGNAL_REDUCE
    assert _sig(cfg, stage=4, mrs=-5.0, mrs_dir=-1.0, weeks_since_down=3.0) == SIGNAL_SELL
    assert _sig(cfg, stage=4, mrs=-5.0, mrs_dir=-1.0, weeks_since_down=math.nan) == SIGNAL_NEUTRAL
    assert _sig(cfg, stage=1, Close=102.0, base_high=105.0) == SIGNAL_WATCH
    assert _sig(cfg, stage=1, Close=90.0, base_high=105.0) == SIGNAL_NEUTRAL


def test_score_renormalises_on_evaluable_criteria(cfg):
    items = checklist(_row(last_up_vol_ok=math.nan), cfg.ind)
    status = {i["key"]: i["status"] for i in items}
    assert status["breakout_volume"] == NA
    assert all(s == OK for k, s in status.items() if k != "breakout_volume")
    assert score(items, cfg.weights) == 100.0
    assert score(checklist(_row(), cfg.ind), cfg.weights) == 100.0
    weights = dict(cfg.weights, fresh_breakout=3.0)
    assert score(checklist(_row(weeks_since_up=9.0), cfg.ind), weights) == round(100 * 6 / 9, 1)


def test_end_to_end_buy_on_volume_breakout(cfg):
    # long advance with a consolidation, then a breakout on 3x volume
    up = 100 * 1.01 ** np.arange(100)
    flat = np.full(26, up[-1])
    close = np.r_[up, flat, up[-1] * 1.06, up[-1] * 1.08]
    vol = np.full(len(close), 1e6)
    vol[len(up) + len(flat)] = 3e6
    w = weekly_frame(close, vol)
    bench = pd.Series(np.full(len(close), 1000.0), index=w.index)
    bench.iloc[-60:] = np.linspace(1000, 900, 60)  # weakening index => rising MRS
    df = classify_stages(compute_indicators(w, bench, cfg.ind), 2)
    out = evaluate(df.iloc[-1], cfg)
    assert out["signal"] == SIGNAL_BUY, (out, df.iloc[-1][["stage", "slope", "mrs", "mrs_dir"]])
    vol[len(up) + len(flat)] = 1e6
    df2 = classify_stages(compute_indicators(weekly_frame(close, vol), bench, cfg.ind), 2)
    assert evaluate(df2.iloc[-1], cfg)["signal"] != SIGNAL_BUY
