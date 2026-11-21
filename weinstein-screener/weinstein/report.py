"""Self-contained HTML dashboard + CSV export of the screener results."""
from __future__ import annotations

import csv
import json
import math
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd

from .config import PROJECT_ROOT
from .pipeline import TickerResult

TEMPLATE = PROJECT_ROOT / "templates" / "dashboard.html"
LWC_JS = PROJECT_ROOT / "assets" / "lightweight-charts.standalone.production.js"


def _arr(s: pd.Series, digits: int) -> list:
    vals = s.to_numpy(dtype=float)
    return [None if math.isnan(v) else round(v, digits) for v in vals]


def _price_digits(close: pd.Series) -> int:
    med = float(np.nanmedian(close.to_numpy(dtype=float))) if len(close) else 100.0
    return 2 if med >= 10 else (4 if med >= 0.1 else 6)


def chart_payload(res: TickerResult, max_weeks: int) -> dict:
    """Columnar series for the detail chart (compact JSON)."""
    f = res.frame.iloc[-max_weeks:] if max_weeks else res.frame
    d = _price_digits(f["Close"]) + 1
    times = [int(ts.timestamp()) for ts in f.index]
    idx = np.arange(len(f))
    return {
        "t": times,
        "o": _arr(f["Open"], d), "h": _arr(f["High"], d), "l": _arr(f["Low"], d), "c": _arr(f["Close"], d),
        "v": [None if math.isnan(x) else int(x) for x in f["Volume"].to_numpy(dtype=float)],
        "ma": _arr(f["ma"], d), "ma10": _arr(f["ma_short"], d), "va": _arr(f["vol_avg"], 0),
        "mrs": _arr(f["mrs"], 2), "slope": _arr(f["slope"], 3),
        "st": [int(x) for x in f["stage"]],
        "bh": _arr(f["base_high"], d),
        "bu": [int(i) for i in idx[f["breakout_up"].to_numpy(dtype=bool)]],
        "bd": [int(i) for i in idx[f["breakout_down"].to_numpy(dtype=bool)]],
        "vr": _arr(f["vol_ratio"], 2),
        "partial": bool(f["partial"].iloc[-1]) if len(f) else False,
    }


def _clean(obj):
    """Replace NaN/inf with None recursively for strict JSON."""
    if isinstance(obj, float):
        return None if (math.isnan(obj) or math.isinf(obj)) else obj
    if isinstance(obj, dict):
        return {k: _clean(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [_clean(v) for v in obj]
    if isinstance(obj, (np.floating,)):
        return _clean(float(obj))
    if isinstance(obj, (np.integer,)):
        return int(obj)
    if isinstance(obj, np.bool_):
        return bool(obj)
    return obj


def build_payload(results: list[TickerResult], names: dict[str, str], failures: dict[str, str], cfg,
                  include_partial: bool) -> dict:
    rows, detail = [], {}
    for r in results:
        row = dict(r.summary)
        row["name"] = names.get(r.ticker, "")
        row["warnings"] = r.warnings
        rows.append(row)
        detail[r.ticker] = chart_payload(r, int(cfg.report["chart_max_weeks"]))
    weeks = sorted({r["week"] for r in rows})
    ind = cfg.ind
    return _clean({
        "meta": {
            "title": cfg.report["title"],
            "generated": datetime.now(timezone.utc).astimezone().strftime("%Y-%m-%d %H:%M"),
            "data_week": weeks[-1] if weeks else None,
            "include_partial": include_partial,
            "failures": [{"ticker": t, "reason": why} for t, why in sorted(failures.items())],
            "params": {
                "MM": f"{ind['ma_weeks']} sem.",
                "Pente": f"sur {ind['slope_lookback']} sem., plate si |p| ≤ {ind['flat_threshold']} %/sem",
                "Mansfield": f"SMA {ind['mansfield_weeks']} sem. du RS",
                "Base": f"{ind['base_lookback']} sem.",
                "Volume cassure": f"≥ ×{ind['breakout_volume_mult']:g} la moyenne {ind['volume_avg_weeks']} sem.",
                "Cassure fraîche": f"≤ {ind['fresh_breakout_weeks']} sem.",
                "Confirmation": f"{cfg.stages['confirm_weeks']} sem.",
                "Stop": f"plus bas {ind['stop_lookback']} sem.",
            },
            "thresholds": {"fresh": ind["fresh_breakout_weeks"], "vol_mult": ind["breakout_volume_mult"]},
        },
        "rows": rows,
        "detail": detail,
    })


def render_html(payload: dict) -> str:
    template = TEMPLATE.read_text(encoding="utf-8")
    lib = LWC_JS.read_text(encoding="utf-8")
    data = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
    title = payload["meta"]["title"].replace("<", "&lt;")
    return (template.replace("__TITLE__", title)
            .replace("/*__LWC_LIBRARY__*/", lib)
            .replace("__DATA_JSON__", data))


CSV_COLUMNS = ["ticker", "name", "stage", "stage_alert", "stage_pending", "signal", "score", "close", "dist_pct",
               "slope", "mrs", "mrs_dir", "weeks_since_up", "vol_ratio", "base_high", "stop", "benchmark", "week",
               "n_weeks", "sufficient"]


CSV_DIGITS = {"score": 1, "dist_pct": 2, "slope": 3, "mrs": 2, "vol_ratio": 2, "mrs_dir": 0, "weeks_since_up": 0}


def _csv_value(v, key: str):
    """French Excel friendly: comma decimals, rounded numbers, oui/non booleans."""
    if v is None:
        return ""
    if isinstance(v, bool):
        return "oui" if v else "non"
    if isinstance(v, float):
        return f"{v:.{CSV_DIGITS.get(key, 4)}f}".replace(".", ",")
    return v


def write_outputs(results: list[TickerResult], names: dict[str, str], failures: dict[str, str], cfg,
                  out_dir: Path, include_partial: bool) -> tuple[Path, Path]:
    out_dir.mkdir(parents=True, exist_ok=True)
    payload = build_payload(results, names, failures, cfg, include_partial)
    html_path = out_dir / "weinstein_dashboard.html"
    html_path.write_text(render_html(payload), encoding="utf-8")
    csv_path = out_dir / "weinstein_screener.csv"
    with csv_path.open("w", newline="", encoding="utf-8-sig") as fh:
        w = csv.DictWriter(fh, fieldnames=CSV_COLUMNS, extrasaction="ignore", delimiter=";")
        w.writeheader()
        for row in payload["rows"]:
            w.writerow({k: _csv_value(row.get(k), k) for k in CSV_COLUMNS})
    return html_path, csv_path
