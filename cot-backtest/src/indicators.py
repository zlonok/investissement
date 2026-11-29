"""Étape 2 : indicateurs de positionnement. Toutes les fenêtres sont causales (valeur du jour incluse, rien de futur)."""
import numpy as np
import pandas as pd

from src.config import MarketSet

# Base des indicateurs : position nette en % de l'open interest (l'OI a fortement varié sur 20 ans, ce qui rend
# les contrats bruts non stationnaires). Voir DECISIONS.md.
BASE = "net_pct_oi"


def cot_index(s: pd.Series, window: int) -> pd.Series:
    """Indice COT classique (x - min) / (max - min) * 100 sur `window` semaines, valeur courante incluse."""
    lo, hi = s.rolling(window).min(), s.rolling(window).max()
    return ((s - lo) / (hi - lo).replace(0, np.nan)) * 100


def pct_rank(s: pd.Series, window: int) -> pd.Series:
    """Rang percentile glissant : % des valeurs de la fenêtre (courante incluse) <= valeur courante."""
    return s.rolling(window).apply(lambda w: (w <= w[-1]).mean() * 100, raw=True)


def zscore(s: pd.Series, window: int) -> pd.Series:
    """Z-score glissant (écart-type d'échantillon), valeur courante incluse."""
    r = s.rolling(window)
    return (s - r.mean()) / r.std().replace(0, np.nan)


def compute_indicators(cot: pd.DataFrame, ms: MarketSet) -> pd.DataFrame:
    """Une ligne par (marché, semaine) ; colonnes `<groupe>_<indicateur>`. Groupes non testés : position nette seulement."""
    out = []
    for market, g in cot.sort_values("report_date").groupby("market"):
        g = g.set_index("report_date")
        res = pd.DataFrame(index=g.index)
        res["market"] = market
        res["oi"] = g["oi"]
        for k, grp in ms.groups.items():
            net = g[f"{k}_long"] - g[f"{k}_short"]
            res[f"{k}_net"] = net
            res[f"{k}_net_pct_oi"] = net / g["oi"] * 100
            if not grp.tested:
                continue
            base = res[f"{k}_{BASE}"] if BASE != "net" else net
            res[f"{k}_cotidx26"] = cot_index(base, 26)
            res[f"{k}_cotidx156"] = cot_index(base, 156)
            res[f"{k}_pct156"] = pct_rank(base, 156)
            res[f"{k}_pct260"] = pct_rank(base, 260)
            res[f"{k}_z156"] = zscore(base, 156)
            # variation sur 4 semaines de la position nette, en rang percentile glissant 156 sem. (causal)
            res[f"{k}_d4pct156"] = pct_rank(base.diff(4), 156)
        out.append(res.reset_index())
    return pd.concat(out, ignore_index=True)
