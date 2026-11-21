"""Checklist of bullish criteria, derived signal and score for the latest closed week."""
from __future__ import annotations

import math
from typing import Any

import pandas as pd

OK, KO, NA = "ok", "ko", "na"

SIGNAL_BUY = "ACHAT (cassure)"
SIGNAL_WATCH = "SURVEILLER (base)"
SIGNAL_REDUCE = "ALLÉGER"
SIGNAL_SELL = "VENTE / SHORT"
SIGNAL_NEUTRAL = "NEUTRE"
SIGNAL_INSUFFICIENT = "HISTORIQUE INSUFFISANT"

CRITERIA_LABELS = {
    "stage2_confirmed": "Stage 2 confirmé",
    "slope_up": "Pente MM30 haussière",
    "price_above_ma": "Prix > MM30",
    "mrs_positive": "MRS > 0",
    "mrs_rising": "MRS en hausse",
    "fresh_breakout": "Cassure fraîche",
    "breakout_volume": "Volume de cassure ≥ seuil",
}


def _num(x: Any) -> float:
    try:
        v = float(x)
    except (TypeError, ValueError):
        return math.nan
    return v


def _status(cond: bool | None) -> str:
    return NA if cond is None else (OK if cond else KO)


def _known(*vals: float) -> bool:
    return all(not math.isnan(v) for v in vals)


def checklist(row: pd.Series, ind: dict) -> list[dict]:
    """Bullish criteria on one weekly row: status ok / ko / na and a short detail."""
    stage = int(row.get("stage", 0) or 0)
    slope, slope_dir = _num(row.get("slope")), _num(row.get("slope_dir"))
    close, ma = _num(row.get("Close")), _num(row.get("ma"))
    mrs, mrs_dir = _num(row.get("mrs")), _num(row.get("mrs_dir"))
    wsu = _num(row.get("weeks_since_up"))
    vol_ratio, vol_ok = _num(row.get("last_up_vol_ratio")), _num(row.get("last_up_vol_ok"))
    fresh_n = int(ind["fresh_breakout_weeks"])
    mult = float(ind["breakout_volume_mult"])

    items = [
        ("stage2_confirmed", None if stage == 0 else stage == 2, f"stade actuel : {stage or 'N/D'}"),
        ("slope_up", None if math.isnan(slope_dir) else slope_dir > 0,
         "n/d" if math.isnan(slope) else f"{slope:+.2f} %/sem"),
        ("price_above_ma", None if not _known(close, ma) else close > ma,
         "n/d" if not _known(close, ma) else f"{(close / ma - 1) * 100:+.1f} % vs MM30"),
        ("mrs_positive", None if math.isnan(mrs) else mrs > 0, "n/d" if math.isnan(mrs) else f"MRS {mrs:+.1f}"),
        ("mrs_rising", None if math.isnan(mrs_dir) else mrs_dir > 0,
         "n/d" if math.isnan(mrs_dir) else ("en hausse" if mrs_dir > 0 else "en baisse ou stable")),
        ("fresh_breakout", wsu <= fresh_n if not math.isnan(wsu) else False,
         "aucune cassure" if math.isnan(wsu) else f"il y a {int(wsu)} sem. (seuil ≤ {fresh_n})"),
    ]
    if math.isnan(wsu):
        vol_item = ("breakout_volume", False, "aucune cassure")
    elif math.isnan(vol_ok):
        vol_item = ("breakout_volume", None, "volume non disponible")
    else:
        vol_item = ("breakout_volume", vol_ok >= 1, f"×{vol_ratio:.1f} (seuil ×{mult:g})")
    items.append(vol_item)
    return [{"key": k, "label": CRITERIA_LABELS[k], "status": _status(c), "detail": d} for k, c, d in items]


def score(items: list[dict], weights: dict) -> float | None:
    """Weighted % of evaluable criteria that are met; None if nothing is evaluable."""
    total = sum(float(weights.get(i["key"], 1.0)) for i in items if i["status"] != NA)
    if total <= 0:
        return None
    got = sum(float(weights.get(i["key"], 1.0)) for i in items if i["status"] == OK)
    return round(100.0 * got / total, 1)


def derive_signal(row: pd.Series, cfg_ind: dict, cfg_sig: dict, confirm_weeks: int) -> str:
    stage = int(row.get("stage", 0) or 0)
    mrs, mrs_dir = _num(row.get("mrs")), _num(row.get("mrs_dir"))
    close, base_high = _num(row.get("Close")), _num(row.get("base_high"))
    wsu, wsd = _num(row.get("weeks_since_up")), _num(row.get("weeks_since_down"))
    vol_ok = _num(row.get("last_up_vol_ok"))
    fresh_n = int(cfg_ind["fresh_breakout_weeks"])
    sw = _num(row.get("stage_weeks"))
    stage_weeks = 0 if math.isnan(sw) else int(sw)
    alert = bool(row.get("stage_alert", False))

    mrs_pos_up = _known(mrs, mrs_dir) and mrs > 0 and mrs_dir > 0
    if stage == 2 and not alert and not math.isnan(wsu) and wsu <= fresh_n and vol_ok >= 1 and mrs_pos_up:
        return SIGNAL_BUY
    if stage == 4 and _known(mrs, mrs_dir) and mrs < 0 and mrs_dir < 0 and not math.isnan(wsd):
        # the breakdown must belong to the current decline (or be fresh)
        if wsd <= max(stage_weeks + confirm_weeks, fresh_n):
            return SIGNAL_SELL
    if stage == 3 or (stage == 2 and alert):
        return SIGNAL_REDUCE
    if stage == 1 and _known(close, base_high, mrs_dir) and mrs_dir > 0:
        gap = (base_high / close - 1.0) * 100.0
        if 0 <= gap < float(cfg_sig["near_resistance_pct"]):
            return SIGNAL_WATCH
    return SIGNAL_NEUTRAL


def evaluate(row: pd.Series, cfg, sufficient: bool = True) -> dict:
    """Checklist, score and signal for one row (normally the last closed week)."""
    items = checklist(row, cfg.ind)
    sig = derive_signal(row, cfg.ind, cfg.signals, int(cfg.stages["confirm_weeks"])) if sufficient \
        else SIGNAL_INSUFFICIENT
    return {"checklist": items, "score": score(items, cfg.weights), "signal": sig}
