"""Étape 4 : rendements conditionnels aux extrêmes COT, comparés à la référence inconditionnelle.

Significativité (rendements chevauchants, règle 4 de CLAUDE.md) : deux approches sont toujours rapportées côte à côte
  - régression y ~ const (+ tendance) + signal avec erreurs Newey-West (maxlags = horizon en semaines) ;
  - observations indépendantes : première semaine de chaque épisode, espacées d'au moins `horizon` semaines.
"""
import numpy as np
import pandas as pd
import statsmodels.api as sm
from scipy import stats
from statsmodels.stats.multitest import multipletests

from src.align import HORIZONS
from src.config import MarketSet

MIN_EPISODES_NW = 10  # sous ce nombre d'épisodes, l'erreur-type HAC n'est pas fiable : p-value non calculée
# niveaux (haut, bas) exprimés en rang percentile ; main = niveaux du cahier des charges, le reste = sensibilité
LEVELS = {"95/5": 95, "90/10": 90, "85/15": 85, "80/20": 80, "75/25": 75, "70/30": 70}
MAIN_LEVELS = ("90/10", "80/20")
FILTERS = {"none": None, "stage2": "stage2", "stage4": "stage4"}
PERIODS = {"full": (None, None), "2010-2017": (None, "2017-12-31"), "2018+": ("2018-01-01", None)}


def threshold(indicator: str, pct: float) -> tuple[float, float]:
    """(seuil haut, seuil bas). Z-score : quantiles de la loi normale équivalents au rang percentile (90 -> 1.28)."""
    if indicator == "z156":
        z = stats.norm.ppf(pct / 100)
        return z, -z
    return pct, 100 - pct


def episode_starts(sig: np.ndarray) -> np.ndarray:
    """Indices des premières semaines des suites de semaines consécutives en signal."""
    return np.flatnonzero(sig & ~np.r_[False, sig[:-1]])


def independent_idx(starts: np.ndarray, h: int) -> np.ndarray:
    """Sous-ensemble de débuts d'épisodes espacés d'au moins h semaines (rendements non chevauchants)."""
    keep, last = [], -10**9
    for i in starts:
        if i - last >= h:
            keep.append(i); last = i
    return np.array(keep, dtype=int)


def newey_west(y: np.ndarray, sig: np.ndarray, filt: np.ndarray | None, h: int):
    """Coefficient du signal, t et p Newey-West ; contrôle l'état de tendance quand un filtre est utilisé."""
    cols = [np.ones(len(y)), sig.astype(float)] + ([filt.astype(float)] if filt is not None else [])
    X = np.column_stack(cols)
    if sig.sum() < 3 or (~sig).sum() < 3 or (filt is not None and np.linalg.matrix_rank(X) < X.shape[1]):
        return np.nan, np.nan, np.nan
    r = sm.OLS(y, X).fit(cov_type="HAC", cov_kwds={"maxlags": h})
    return r.params[1], r.tvalues[1], r.pvalues[1]


def cell_stats(y, sig, filt, h, dd=None):
    """Statistiques d'une cellule (une série de rendements y, un signal booléen, un filtre de tendance optionnel)."""
    ref_mask = filt if filt is not None else np.ones(len(y), bool)
    ref_mean, ref_hit = (y[ref_mask].mean(), (y[ref_mask] > 0).mean()) if ref_mask.sum() else (np.nan, np.nan)
    n = int(sig.sum())
    out = dict(n_obs=n, n_episodes=len(episode_starts(sig)), ref_mean=ref_mean, ref_hit=ref_hit)
    if n:
        ys = y[sig]
        out.update(mean=ys.mean(), median=np.median(ys), hit_rate=(ys > 0).mean(), diff_vs_ref=ys.mean() - ref_mean)
    ind = independent_idx(episode_starts(sig), h)
    out["n_indep"] = len(ind)
    if len(ind) >= 5:
        yi = y[ind]
        t, p = stats.ttest_1samp(yi, ref_mean)
        out.update(indep_mean=yi.mean(), indep_t=t, indep_p=p)
    nan3 = (np.nan, np.nan, np.nan)
    out["nw_coef"], out["nw_t"], out["nw_p"] = newey_west(y, sig, filt, h) if out["n_episodes"] >= MIN_EPISODES_NW else nan3
    if dd is not None:  # drawdown maximal sur l'horizon (négatif) : même signal, même référence, même garde-fou
        out.update(dd_ref_mean=dd[ref_mask].mean(), dd_ref_median=np.median(dd[ref_mask]))
        if n:
            out.update(dd_mean=dd[sig].mean(), dd_median=np.median(dd[sig]), dd_diff_mean=dd[sig].mean() - dd[ref_mask].mean())
        out["dd_nw_coef"], out["dd_nw_t"], out["dd_nw_p"] = (
            newey_west(dd, sig, filt, h) if out["n_episodes"] >= MIN_EPISODES_NW else nan3)
    return out


def run_backtest(ds: pd.DataFrame, ms: MarketSet) -> pd.DataFrame:
    rows = []
    for market, m in ds.groupby("market"):
        m = m.sort_values("report_date").reset_index(drop=True)
        for pname, (lo, hi) in PERIODS.items():
            mask = np.ones(len(m), bool)
            if lo: mask &= (m["entry_date"] >= lo).to_numpy()
            if hi: mask &= (m["entry_date"] <= hi).to_numpy()
            sub = m[mask].reset_index(drop=True)
            for g in ms.tested_groups:
                for ind in ms.indicators:
                    x = sub[f"{g}_{ind}"].to_numpy()
                    for h in HORIZONS:
                        ret = sub[f"ret_{h}w"].to_numpy()
                        ddv = sub[f"dd_{h}w"].to_numpy() if ms.drawdown else None
                        valid = ~np.isnan(x) & ~np.isnan(ret)
                        if valid.sum() < 50:
                            continue
                        xv, yv = x[valid], ret[valid]
                        dv = ddv[valid] if ms.drawdown else None
                        trend = {"stage2": sub["stage2"].to_numpy()[valid], "stage4": sub["stage4"].to_numpy()[valid]}
                        for lvl, pct in LEVELS.items():
                            t_hi, t_lo = threshold(ind, pct)
                            for side, sig0 in (("high", xv > t_hi), ("low", xv < t_lo)):
                                for fname, fkey in FILTERS.items():
                                    filt = trend[fkey] if fkey else None
                                    sig = sig0 & filt if fkey else sig0
                                    s = cell_stats(yv, sig, filt, h, dv)
                                    rows.append(dict(market=market, period=pname, group=g, indicator=ind, level=lvl,
                                                     side=side, filter=fname, horizon_w=h, **s))
    res = pd.DataFrame(rows)
    # famille principale pour la correction de comparaisons multiples : niveaux du cahier des charges, sans filtre, période complète
    fam = (res["level"].isin(MAIN_LEVELS) & (res["filter"] == "none") & (res["period"] == "full") & res["nw_p"].notna())
    res["family_main"] = fam
    res["nw_q_bh"] = np.nan
    res.loc[fam, "nw_q_bh"] = multipletests(res.loc[fam, "nw_p"], method="fdr_bh")[1]
    return res
