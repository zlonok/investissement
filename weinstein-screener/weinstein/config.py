"""Configuration loading: built-in defaults deep-merged with an optional YAML file."""
from __future__ import annotations

import copy
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml

PROJECT_ROOT = Path(__file__).resolve().parent.parent

DEFAULTS: dict[str, Any] = {
    "universe": "tickers.txt",
    "data": {
        "period_years": 10,          # daily history to download (>= 5 years recommended)
        "cache_dir": "cache",
        "cache_ttl_hours": 12,
        "batch_size": 50,
        "max_retries": 3,
        "backoff_seconds": 2.0,
        "fetch_names": True,         # look up company names via yfinance (cached)
        "week_close_utc_hour": 22,   # a W-FRI week counts as closed after Friday HH:00 UTC
        "include_partial_week": False,
    },
    "benchmarks": {
        "default": "^GSPC",
        "by_suffix": {
            ".SW": "^SSMI",
            ".PA": "^FCHI",
            ".DE": "^GDAXI",
            ".L": "^FTSE",
        },
        "overrides": {},
    },
    "indicators": {
        "ma_weeks": 30,
        "ma_short_weeks": 10,
        "slope_lookback": 4,
        "flat_threshold": 0.10,      # %/week
        "mansfield_weeks": 52,
        "mrs_slope_lookback": 4,
        "base_lookback": 26,
        "volume_avg_weeks": 4,
        "breakout_volume_mult": 2.0,
        "fresh_breakout_weeks": 4,
        "stop_lookback": 12,
    },
    "stages": {
        "confirm_weeks": 2,
    },
    "signals": {
        "near_resistance_pct": 5.0,
    },
    "weights": {
        "stage2_confirmed": 1.0,
        "slope_up": 1.0,
        "price_above_ma": 1.0,
        "mrs_positive": 1.0,
        "mrs_rising": 1.0,
        "fresh_breakout": 1.0,
        "breakout_volume": 1.0,
    },
    "report": {
        "chart_max_weeks": 520,      # weeks of history embedded per ticker
        "title": "Screener Weinstein — Stage Analysis",
    },
}


def _deep_merge(base: dict, override: dict) -> dict:
    out = copy.deepcopy(base)
    for key, value in (override or {}).items():
        if isinstance(value, dict) and isinstance(out.get(key), dict):
            out[key] = _deep_merge(out[key], value)
        else:
            out[key] = value
    return out


@dataclass
class Config:
    raw: dict = field(default_factory=lambda: copy.deepcopy(DEFAULTS))
    base_dir: Path = PROJECT_ROOT

    @property
    def data(self) -> dict:
        return self.raw["data"]

    @property
    def ind(self) -> dict:
        return self.raw["indicators"]

    @property
    def stages(self) -> dict:
        return self.raw["stages"]

    @property
    def signals(self) -> dict:
        return self.raw["signals"]

    @property
    def weights(self) -> dict:
        return self.raw["weights"]

    @property
    def benchmarks(self) -> dict:
        return self.raw["benchmarks"]

    @property
    def report(self) -> dict:
        return self.raw["report"]

    @property
    def min_history_weeks(self) -> int:
        """Weeks needed for a meaningful MA30 + Mansfield RS (30 + 52 by default)."""
        return int(self.ind["ma_weeks"]) + int(self.ind["mansfield_weeks"])

    def resolve(self, path: str | Path) -> Path:
        p = Path(path).expanduser()
        return p if p.is_absolute() else (self.base_dir / p)

    def benchmark_for(self, ticker: str) -> str:
        bm = self.benchmarks
        overrides = bm.get("overrides") or {}
        if ticker in overrides:
            return overrides[ticker]
        # longest matching suffix wins
        for suffix in sorted(bm.get("by_suffix") or {}, key=len, reverse=True):
            if ticker.upper().endswith(suffix.upper()):
                return bm["by_suffix"][suffix]
        return bm["default"]


def load_config(path: str | Path | None = None) -> Config:
    """Load config.yaml (or the given path) on top of DEFAULTS."""
    candidate = Path(path).expanduser() if path else PROJECT_ROOT / "config.yaml"
    user: dict = {}
    base_dir = PROJECT_ROOT
    if candidate.exists():
        with candidate.open("r", encoding="utf-8") as fh:
            user = yaml.safe_load(fh) or {}
        base_dir = candidate.resolve().parent
    elif path:
        raise FileNotFoundError(f"Fichier de configuration introuvable : {candidate}")
    return Config(raw=_deep_merge(DEFAULTS, user), base_dir=base_dir)
