"""Weinstein stage classification as a state machine over the full weekly history.

Stages: 1 = base, 2 = advance, 3 = top, 4 = decline, 0 = not computable yet.
"""
from __future__ import annotations

import math

import numpy as np
import pandas as pd

STAGE_NAMES = {0: "N/D", 1: "Stage 1", 2: "Stage 2", 3: "Stage 3", 4: "Stage 4"}


def raw_stage(slope_dir: float, above: bool, prev: int | None, last_trend: int | None) -> int:
    """Candidate stage for one week given the previous confirmed stage.

    prev: previous confirmed stage (None at the start of the history).
    last_trend: last confirmed trending stage, 2 or 4 (None if none yet).
    """
    after_decline = last_trend in (None, 4)
    if slope_dir > 0 and above:
        return 2
    if slope_dir < 0 and not above:
        return 4
    if slope_dir == 0:
        return 1 if after_decline else 3
    if slope_dir > 0:  # rising MA, close below it
        if prev == 2:
            return 2  # pullback inside an advance: stays 2, flagged by the alert column
        if prev == 3:
            return 3
        return 1      # deviation (see README): late base after a decline, not a top
    # falling MA, close above it
    return 1 if after_decline else 3


def classify_stages(df: pd.DataFrame, confirm_weeks: int = 2) -> pd.DataFrame:
    """Add stage columns to an indicator frame (needs `slope_dir` and `above`).

    stage_raw     candidate stage computed from the rules for each week
    stage         confirmed stage (a change needs `confirm_weeks` consecutive weeks)
    stage_alert   confirmed Stage 2 but the close is below the MA
    stage_pending candidate stage waiting for confirmation (0 if none)
    stage_weeks   weeks spent in the current confirmed stage (1 = first week)
    """
    confirm_weeks = max(1, int(confirm_weeks))
    n = len(df)
    raw = np.zeros(n, dtype=int)
    conf = np.zeros(n, dtype=int)
    alert = np.zeros(n, dtype=bool)
    pending = np.zeros(n, dtype=int)
    weeks = np.zeros(n, dtype=int)

    confirmed: int | None = None
    last_trend: int | None = None
    cand: int | None = None
    cand_count = 0
    in_stage = 0

    slope_dir = df["slope_dir"].to_numpy(dtype=float)
    above_col = df["above"].to_numpy(dtype=object)
    for i in range(n):
        sd, ab = slope_dir[i], above_col[i]
        if math.isnan(sd) or ab is None or (isinstance(ab, float) and math.isnan(ab)):
            continue
        above = bool(ab)
        r = raw_stage(sd, above, confirmed, last_trend)
        raw[i] = r
        if confirmed is None:
            confirmed, in_stage = r, 0
        elif r == confirmed:
            cand, cand_count = None, 0
        else:
            cand_count = cand_count + 1 if r == cand else 1
            cand = r
            if cand_count >= confirm_weeks:
                confirmed, in_stage = r, 0
                cand, cand_count = None, 0
        in_stage += 1
        if confirmed in (2, 4):
            last_trend = confirmed
        conf[i] = confirmed
        weeks[i] = in_stage
        alert[i] = confirmed == 2 and not above
        pending[i] = cand or 0

    out = df.copy()
    out["stage_raw"] = raw
    out["stage"] = conf
    out["stage_alert"] = alert
    out["stage_pending"] = pending
    out["stage_weeks"] = weeks
    return out
