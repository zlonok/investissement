"""Compléments propres aux futures financiers : position USD reconstruite, basis trade, hypothèses inter-marchés."""
import numpy as np
import pandas as pd
import plotly.graph_objects as go
from plotly.subplots import make_subplots

from src.align import BACKTEST_START
from src.hypotheses import h3_consistency, run_hypotheses
from src.usd import CONTRACT_SIZE, usd_indicators

BASIS_WINDOW = 52          # semaines
BASIS_THRESHOLD = -0.8     # corrélation LF/AM <= seuil : forte symétrie (fixé a priori, voir DECISIONS.md)


def basis_correlation(ind: pd.DataFrame) -> pd.DataFrame:
    """Corrélation glissante (52 sem.) entre position nette % OI des Leveraged Funds et des Asset Managers, par marché."""
    out = []
    for m, g in ind.groupby("market"):
        g = g.sort_values("report_date")
        c = g["lf_net_pct_oi"].rolling(BASIS_WINDOW).corr(g["am_net_pct_oi"])
        out.append(pd.DataFrame({"report_date": g["report_date"], "market": m, "corr": c.to_numpy()}))
    return pd.concat(out, ignore_index=True)


def _periods(flag: pd.Series) -> list:
    """Suites de semaines consécutives où le drapeau est vrai -> [(début, fin, nb semaines)]."""
    f = flag.fillna(False).to_numpy(); d = flag.index.to_numpy(); res, i = [], 0
    while i < len(f):
        if f[i]:
            j = i
            while j + 1 < len(f) and f[j + 1]:
                j += 1
            res.append((pd.Timestamp(d[i]).date(), pd.Timestamp(d[j]).date(), j - i + 1)); i = j + 1
        else:
            i += 1
    return res


def basis_section(bc: pd.DataFrame, labels: dict) -> str:
    bc = bc[bc.report_date >= BACKTEST_START]
    fig = make_subplots(rows=1, cols=1)
    for m, g in bc.groupby("market"):
        fig.add_trace(go.Scatter(x=g.report_date, y=g["corr"], name=labels.get(m, m), line=dict(width=1.1)))
    fig.add_hline(y=BASIS_THRESHOLD, line_dash="dot", line_color="#dc2626")
    fig.update_layout(height=380, template="plotly_white", margin=dict(t=30, b=20), yaxis_title="corrélation 52 sem. LF / AM")
    rows = []
    for m, g in bc.groupby("market"):
        s = g.set_index("report_date")["corr"]
        flag = s <= BASIS_THRESHOLD
        per = [p for p in _periods(flag) if p[2] >= 8]
        rows.append(f"<tr><td>{labels.get(m, m)}</td><td>{flag.mean() * 100:.0f} %</td><td>{s.median():.2f}</td>"
                    f"<td>{'; '.join(f'{a} → {b} ({n} sem.)' for a, b, n in per) or '—'}</td></tr>")
    tbl = ("<table class='t'><tr><th>marché</th><th>% semaines corr. ≤ -0,8</th><th>corr. médiane</th><th>périodes (≥ 8 sem. consécutives)</th></tr>"
           + "".join(rows) + "</table>")
    return ("<h2>Biais du basis trade</h2><p>Une partie des positions vendeuses des Leveraged Funds (indices actions, surtout Treasuries) correspond à des arbitrages "
            "comptant-futures et non à des paris directionnels ; le COT ne permet pas de l'isoler. Une forte symétrie (AM longs ≈ LF vendeurs, corrélation ≤ -0,8) "
            "en est un indice, pas une preuve. Aucun test ne filtre sur ce critère : à garder en tête pour la lecture, ZN en particulier.</p>"
            + fig.to_html(full_html=False, include_plotlyjs=False) + tbl)


def usd_section(usd: pd.DataFrame, ind: pd.DataFrame, cons: dict, prices: pd.DataFrame) -> str:
    d = usd[usd.report_date >= BACKTEST_START]
    dx = ind[ind.market == "dx"].set_index("report_date")
    fig = make_subplots(rows=2, cols=1, shared_xaxes=True, vertical_spacing=0.08,
                        subplot_titles=("Position USD reconstruite (Md$, + = long dollar)", "Net % OI des Leveraged Funds sur le DX"))
    fig.add_trace(go.Scatter(x=d.report_date, y=d.usd_lf_net / 1e9, name="USD reconstruit LF", line=dict(width=1.2)), row=1, col=1)
    fig.add_trace(go.Scatter(x=d.report_date, y=d.usd_am_net / 1e9, name="USD reconstruit AM", line=dict(width=1.2)), row=1, col=1)
    dd = dx[dx.index >= BACKTEST_START]
    fig.add_trace(go.Scatter(x=dd.index, y=dd.lf_net_pct_oi, name="DX LF", line=dict(width=1.2, color="#1f2937")), row=2, col=1)
    fig.update_layout(height=520, template="plotly_white", margin=dict(t=50, b=20))
    ov = cons["overlap"]
    sizes = ", ".join(f"{k.upper()} {v:,}".replace(",", " ") for k, v in CONTRACT_SIZE.items())
    oi = dx["oi"]; oi = oi[oi.index >= BACKTEST_START]
    oi_txt = f"médiane {oi.median():,.0f}, minimum {oi.min():,.0f}".replace(",", " ")
    return (f"<h2>Position USD reconstruite (6E, 6J, 6B, 6S, 6C, 6A) vs DX</h2>"
            f"<div class='warn'>Tailles de contrat utilisées : {sizes}. Recoupées sur cmegroup.com, <b>non lues à la source</b> (voir DECISIONS.md). "
            f"Open interest du DX (depuis 2010) : {oi_txt} contrats (faible : sensible aux flux de quelques acteurs).</div>"
            + fig.to_html(full_html=False, include_plotlyjs=False)
            + f"<p>Corrélation des niveaux (DX LF net % OI vs USD reconstruit LF) : <b>{cons['corr_levels']:.2f}</b> ; corrélation des rangs percentiles 156 sem. : "
              f"<b>{cons['corr_pct156']:.2f}</b> ({cons['n_weeks']} semaines). Semaines d'extrêmes opposés (une série > 80, l'autre < 20) : {cons['opposite_extremes']}. "
              f"Recouvrement des signaux 90/10 — côté haut : {ov['high']['n_both']} semaines communes sur {ov['high']['n_dx']} (DX) et {ov['high']['n_usd']} (USD) ; "
              f"côté bas : {ov['low']['n_both']} sur {ov['low']['n_dx']} et {ov['low']['n_usd']}. "
              f"Concordance du signe de l'écart vs référence (H3, 90/10, {cons['n_pairs']} couples côté x horizon) : {cons['sign_agreement'] * 100:.0f} %.</p>")


def hyp_section(hres: pd.DataFrame) -> str:
    def tbl(df):
        cols = ["hyp", "side", "horizon_w", "level", "period", "outcome", "n_obs", "n_episodes", "n_indep", "mean", "median", "ref_mean", "diff_vs_ref",
                "nw_t", "nw_p", "nw_q_bh", "indep_t", "indep_p"]
        t = df[cols].copy()
        for c in ("mean", "median", "ref_mean", "diff_vs_ref"):
            t[c] = (t[c] * 100).round(2).astype(str) + " %"
        for c in ("nw_t", "nw_p", "nw_q_bh", "indep_t", "indep_p"):
            t[c] = t[c].round(3)
        return t.fillna("").to_html(index=False, border=0, classes="t")
    prim = hres[hres.primary].sort_values(["hyp", "side", "horizon_w"])
    n = len(prim); n05 = int((prim.nw_p < 0.05).sum()); nq = int((prim.nw_q_bh < 0.10).sum())
    txt = (f"<h2>Hypothèses inter-marchés pré-enregistrées</h2><div class='warn'>Seules H1, H2 et H3 sont testées (définitions et seuils figés dans DECISIONS.md "
           f"avant tout calcul). Famille corrigée : {n} tests principaux (H1 : 8, H2 : 4, H3 : 16) ; {n05} ont p NW &lt; 0,05 (≈ {0.05 * n:.1f} attendus par hasard) ; "
           f"<b>{nq}</b> avec q (Benjamini-Hochberg) &lt; 0,10. Pour H2 la mesure principale est le <b>drawdown</b> du NQ (négatif : un écart négatif = drawdown plus profond).</div>")
    out = txt + f"<details open><summary>Tests principaux (90/10, période complète)</summary>{tbl(prim)}</details>"
    for h in hres.hyp.unique():
        sub = hres[(hres.hyp == h) & ~hres.primary & (hres.outcome.isin(["ret", "dd"]))].sort_values(["level", "outcome", "side", "period", "horizon_w"])
        out += f"<details><summary>{h} — compléments : 80/20, sous-périodes, autre mesure (exploratoire)</summary>{tbl(sub)}</details>"
    return out


def build_extras(ds, cot, ind, prices, ms):
    """Calcule USD reconstruit, basis trade et hypothèses ; écrit les CSV ; renvoie (intro_html, sections html)."""
    usd = usd_indicators(cot, prices)
    usd.to_csv(ms.output_dir / "usd_reconstruit.csv", index=False)
    hres = run_hypotheses(ind, usd, prices)
    hres.to_csv(ms.output_dir / "hypotheses.csv", index=False)
    cons = h3_consistency(hres, ind, usd)
    bc = basis_correlation(ind)
    labels = {k: m.label for k, m in ms.markets.items()}
    return "", (usd_section(usd, ind, cons, prices), basis_section(bc[bc.market.isin(ms.backtest_markets)], labels), hyp_section(hres)), hres, cons
