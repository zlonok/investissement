"""Chargement de config/markets.yaml : un jeu de marchés = type de rapport COT + groupes + marchés."""
from dataclasses import dataclass
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent


@dataclass(frozen=True)
class Group:
    key: str
    prefix: str
    label: str
    tested: bool


@dataclass(frozen=True)
class Market:
    key: str
    code: str
    fragment: str
    ticker: str
    label: str
    backtest: bool


@dataclass(frozen=True)
class MarketSet:
    name: str
    cot_report: str
    raw_tag: str
    output_dir: Path
    processed_name: str
    drawdown: bool
    show_oi: bool
    indicators: tuple
    groups: dict
    markets: dict

    @property
    def tested_groups(self) -> dict:
        return {k: g for k, g in self.groups.items() if g.tested}

    @property
    def backtest_markets(self) -> dict:
        return {k: m for k, m in self.markets.items() if m.backtest}


def load_set(name: str) -> MarketSet:
    cfg = yaml.safe_load((ROOT / "config" / "markets.yaml").read_text(encoding="utf-8"))["sets"][name]
    return MarketSet(
        name=name, cot_report=cfg["cot_report"], raw_tag=cfg["raw_tag"], output_dir=ROOT / cfg["output_dir"],
        processed_name=cfg["processed_name"], drawdown=cfg["drawdown"], show_oi=cfg["show_oi"],
        indicators=tuple(cfg["indicators"]),
        groups={k: Group(k, **v) for k, v in cfg["groups"].items()},
        markets={str(k): Market(str(k), code=str(v["code"]), fragment=v["fragment"], ticker=v["ticker"],
                                label=v["label"], backtest=v["backtest"]) for k, v in cfg["markets"].items()},
    )
