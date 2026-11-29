"""Position nette USD reconstruite à partir des futures de devises CME (6E, 6J, 6B, 6S, 6C, 6A)."""
import numpy as np
import pandas as pd

from src.indicators import pct_rank, zscore

# Taille des contrats : recoupée sur cmegroup.com, non lue à la source (voir DECISIONS.md).
CONTRACT_SIZE = {"6e": 125_000, "6j": 12_500_000, "6b": 62_500, "6s": 125_000, "6c": 100_000, "6a": 100_000}


def usd_position(cot: pd.DataFrame, prices: pd.DataFrame, group: str) -> pd.Series:
    """Position USD (> 0 = long dollar) par date d'arrêté : -(somme des expositions notionnelles en USD des devises).
    Exposition = (long - short) du groupe x taille du contrat x dernier cours <= date d'arrêté (jamais de cours postérieur)."""
    total = None
    for ccy, size in CONTRACT_SIZE.items():
        c = cot[cot.market == ccy].set_index("report_date").sort_index()
        net = c[f"{group}_long"] - c[f"{group}_short"]
        px = prices[ccy].dropna().sort_index()
        last_px = pd.Series(px.index.searchsorted(net.index, side="right") - 1, index=net.index)  # dernier jour <= date
        if (last_px < 0).any():
            raise RuntimeError(f"Pas de cours de {ccy} avant certaines dates d'arrêté")
        notional = net * size * px.to_numpy()[last_px.to_numpy()]
        total = notional if total is None else total.add(notional, fill_value=np.nan)
    return -total


def usd_indicators(cot: pd.DataFrame, prices: pd.DataFrame) -> pd.DataFrame:
    """Position USD (LF et AM) + rang percentile / z-score 156 semaines, une ligne par date d'arrêté."""
    out = pd.DataFrame()
    for g in ("lf", "am"):
        s = usd_position(cot, prices, g)
        out[f"usd_{g}_net"] = s
        out[f"usd_{g}_pct156"] = pct_rank(s, 156)
        out[f"usd_{g}_z156"] = zscore(s, 156)
    return out.rename_axis("report_date").reset_index()
