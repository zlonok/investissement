"""Per-ticker analysis: weekly bars -> indicators -> stages -> signal."""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from datetime import datetime

import pandas as pd

from .data import align_benchmark, split_partial_week, to_weekly
from .indicators import compute_indicators
from .signals import evaluate
from .stages import classify_stages


@dataclass
class TickerResult:
    ticker: str
    benchmark: str
    frame: pd.DataFrame                  # all weeks incl. the partial one (flag column `partial`)
    summary: dict = field(default_factory=dict)
    warnings: list[str] = field(default_factory=list)


def _f(x) -> float | None:
    try:
        v = float(x)
    except (TypeError, ValueError):
        return None
    return None if math.isnan(v) else v


def analyze(ticker: str, daily: pd.DataFrame, benchmark: str, bench_daily: pd.DataFrame | None, cfg,
            include_partial: bool = False, now: datetime | None = None) -> TickerResult:
    weekly = to_weekly(daily)
    if weekly.empty:
        raise ValueError("aucune barre hebdomadaire")
    closed, partial = split_partial_week(weekly, now, int(cfg.data["week_close_utc_hour"]))
    full = pd.concat([closed, partial])
    full["partial"] = [False] * len(closed) + [True] * len(partial)

    warnings: list[str] = []
    bench_close = None
    if bench_daily is not None and not bench_daily.empty:
        bench_close = align_benchmark(full, to_weekly(bench_daily))
        missing = int(bench_close.isna().sum())
        if missing > 0 and bench_close.notna().any():
            first_ok = bench_close.first_valid_index()
            gaps = int(bench_close.loc[first_ok:].isna().sum())
            if gaps:
                warnings.append(f"{gaps} semaine(s) sans cours de l'indice {benchmark}")
    else:
        warnings.append(f"indice {benchmark} indisponible : RS de Mansfield non calculable")

    # Indicators/stages only use data <= t, so computing them with the partial week
    # appended leaves every closed week unchanged; the partial row is display-only
    # unless include_partial is set.
    frame = classify_stages(compute_indicators(full, bench_close, cfg.ind), int(cfg.stages["confirm_weeks"]))

    use = frame if include_partial or closed.empty else frame.loc[~frame["partial"]]
    n_closed = int((~frame["partial"]).sum())
    sufficient = n_closed >= cfg.min_history_weeks
    if not sufficient:
        warnings.append(f"historique insuffisant : {n_closed} semaines < {cfg.min_history_weeks}")
    last = use.iloc[-1]
    ev = evaluate(last, cfg, sufficient=sufficient)
    summary = {
        "ticker": ticker,
        "benchmark": benchmark,
        "week": use.index[-1].strftime("%Y-%m-%d"),
        "last_day": pd.Timestamp(last["last_day"]).strftime("%Y-%m-%d"),
        "partial_used": bool(last["partial"]),
        "has_partial": bool(len(partial)),
        "n_weeks": n_closed,
        "sufficient": sufficient,
        "stage": int(last["stage"]),
        "stage_alert": bool(last["stage_alert"]),
        "stage_pending": int(last["stage_pending"]),
        "stage_weeks": int(last["stage_weeks"]),
        "close": _f(last["Close"]),
        "ma": _f(last["ma"]),
        "dist_pct": _f(last["dist_pct"]),
        "slope": _f(last["slope"]),
        "slope_dir": _f(last["slope_dir"]),
        "mrs": _f(last["mrs"]),
        "mrs_dir": _f(last["mrs_dir"]),
        "weeks_since_up": _f(last["weeks_since_up"]),
        "weeks_since_down": _f(last["weeks_since_down"]),
        "vol_ratio": _f(last["last_up_vol_ratio"]),
        "base_high": _f(last["base_high"]),
        "base_low": _f(last["base_low"]),
        "stop": _f(last["stop"]),
        **ev,
    }
    if partial.shape[0]:
        p = frame.iloc[-1]
        summary["partial_close"] = _f(p["Close"])
        summary["partial_week"] = frame.index[-1].strftime("%Y-%m-%d")
    return TickerResult(ticker=ticker, benchmark=benchmark, frame=frame, summary=summary, warnings=warnings)
