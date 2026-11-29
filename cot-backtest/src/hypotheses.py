"""Les 3 hypothèses inter-marchés PRÉ-ENREGISTRÉES (voir DECISIONS.md, entrée du 2026-11-29). Aucune autre relation n'est testée ici."""
import numpy as np
import pandas as pd
from statsmodels.stats.multitest import multipletests

from src.align import BACKTEST_START, HORIZONS, entry_date, forward_returns, publication_date
from src.backtest import PERIODS, cell_stats

# id, (source du signal, colonne), marché cible, côtés testés, mesure principale
HYPOTHESES = [
    dict(id="H1", signal=("zn", "lf_pct156"), target="nq", sides=("high", "low"), primary="ret"),
    dict(id="H2", signal=("6j", "lf_d4pct156"), target="nq", sides=("low",), primary="dd"),
    dict(id="H3a_DX", signal=("dx", "lf_pct156"), target="dx", sides=("high", "low"), primary="ret"),
    dict(id="H3b_USDrecon", signal=("usd", "usd_lf_pct156"), target="dx", sides=("high", "low"), primary="ret"),
]
LEVELS = {"90/10": 90, "80/20": 80}  # 90/10 = principal ; 80/20 = sensibilité (hors famille corrigée)


def target_outcomes(report_dates: pd.Series, close: pd.Series) -> pd.DataFrame:
    """Dates d'entrée, rendements et drawdowns du marché cible, calculés sur SES jours de bourse."""
    f = pd.DataFrame({"report_date": report_dates.to_numpy()})
    f["pub_date"] = f["report_date"].map(publication_date)
    f["entry_date"] = [entry_date(p, close.index) for p in f["pub_date"]]
    f = f.join(forward_returns(close, f["entry_date"], with_dd=True))
    return f[f["entry_date"] >= BACKTEST_START]


def run_hypotheses(ind: pd.DataFrame, usd: pd.DataFrame, prices: pd.DataFrame) -> pd.DataFrame:
    rows = []
    for hyp in HYPOTHESES:
        src, col = hyp["signal"]
        sig_df = usd[["report_date", col]] if src == "usd" else ind[ind.market == src][["report_date", col]]
        d = target_outcomes(sig_df["report_date"], prices[hyp["target"]].dropna()).merge(sig_df, on="report_date").sort_values("report_date")
        for pname, (lo, hi) in PERIODS.items():
            m = np.ones(len(d), bool)
            if lo: m &= (d["entry_date"] >= lo).to_numpy()
            if hi: m &= (d["entry_date"] <= hi).to_numpy()
            sub = d[m]
            for h in HORIZONS:
                x, ret, dd = sub[col].to_numpy(), sub[f"ret_{h}w"].to_numpy(), sub[f"dd_{h}w"].to_numpy()
                v = ~np.isnan(x) & ~np.isnan(ret) & ~np.isnan(dd)
                x, ret, dd = x[v], ret[v], dd[v]
                for lvl, pct in LEVELS.items():
                    for side in hyp["sides"]:
                        sig = x > pct if side == "high" else x < 100 - pct
                        for outcome, y in (("ret", ret), ("dd", dd)):
                            s = cell_stats(y, sig, None, h, dd if outcome == "ret" else None)
                            rows.append(dict(hyp=hyp["id"], signal=f"{src}:{col}", target=hyp["target"], level=lvl, side=side,
                                             horizon_w=h, period=pname, outcome=outcome,
                                             primary=(lvl == "90/10" and pname == "full" and outcome == hyp["primary"]), **s))
    res = pd.DataFrame(rows)
    res["nw_q_bh"] = np.nan
    p = res["primary"] & res["nw_p"].notna()
    res.loc[p, "nw_q_bh"] = multipletests(res.loc[p, "nw_p"], method="fdr_bh")[1]
    return res


def h3_consistency(res: pd.DataFrame, ind: pd.DataFrame, usd: pd.DataFrame) -> dict:
    """Cohérence DX vs USD reconstruit : concordance du signe de l'écart, corrélation des percentiles, recouvrement des signaux."""
    p = res[(res.hyp.str.startswith("H3")) & (res.level == "90/10") & (res.period == "full") & (res.outcome == "ret")]
    a = p[p.hyp == "H3a_DX"].set_index(["side", "horizon_w"])["diff_vs_ref"]
    b = p[p.hyp == "H3b_USDrecon"].set_index(["side", "horizon_w"])["diff_vs_ref"]
    j = pd.concat([a, b], axis=1, keys=["dx", "usd"]).dropna()
    dxs = ind[ind.market == "dx"].set_index("report_date")
    u = usd.set_index("report_date")
    both = pd.concat([dxs["lf_pct156"], u["usd_lf_pct156"]], axis=1, keys=["dx", "usd"]).dropna()
    both = both[both.index >= BACKTEST_START]
    lv = pd.concat([dxs["lf_net_pct_oi"], u["usd_lf_net"]], axis=1, keys=["dx", "usd"]).dropna()
    over = {}
    for side, f in (("high", lambda s: s > 90), ("low", lambda s: s < 10)):
        A, B = f(both["dx"]), f(both["usd"])
        over[side] = dict(n_dx=int(A.sum()), n_usd=int(B.sum()), n_both=int((A & B).sum()),
                          jaccard=float((A & B).sum() / max((A | B).sum(), 1)))
    return dict(sign_agreement=float((np.sign(j.dx) == np.sign(j.usd)).mean()), n_pairs=len(j),
                corr_pct156=float(both["dx"].corr(both["usd"])), corr_levels=float(lv["dx"].corr(lv["usd"])),
                opposite_extremes=int((((both.dx > 80) & (both.usd < 20)) | ((both.dx < 20) & (both.usd > 80))).sum()),
                n_weeks=len(both), overlap=over)
