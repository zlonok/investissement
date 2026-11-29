"""Étape 5 : rapport HTML autonome (plotly embarqué) à partir du dataset et de results.csv. Paramétré par jeu de marchés."""
from pathlib import Path

import pandas as pd
import plotly.graph_objects as go
from plotly.subplots import make_subplots

from src.config import MarketSet

TABLE_COLS = {"indicator": "indicateur", "level": "seuils", "side": "extrême", "horizon_w": "horizon (sem.)",
              "n_obs": "obs.", "n_episodes": "épisodes", "n_indep": "obs. indép.", "mean": "moy. signal",
              "median": "médiane", "hit_rate": "taux réussite", "ref_mean": "moy. référence", "diff_vs_ref": "écart vs réf.",
              "nw_t": "t NW", "nw_p": "p NW", "nw_q_bh": "q BH", "indep_t": "t indép."}
DD_COLS = {"dd_mean": "DD moy. signal", "dd_ref_mean": "DD moy. réf.", "dd_diff_mean": "écart DD", "dd_nw_p": "p NW (DD)"}


def price_figure(market: str, label: str, ds: pd.DataFrame, prices: pd.DataFrame, ms: MarketSet) -> go.Figure:
    d = ds[ds.market == market].sort_values("entry_date")
    groups = ms.tested_groups
    n = 1 + len(groups) + (1 if ms.show_oi else 0)
    titles = ["Prix (front-month continu, sauts au roll)"] + [f"{g.label} — rang percentile 156 sem." for g in groups.values()]
    if ms.show_oi:
        titles.append("Open interest (contrats)")
    heights = [0.4] + [0.6 / (n - 1)] * (n - 1)
    fig = make_subplots(rows=n, cols=1, shared_xaxes=True, vertical_spacing=0.04, row_heights=heights, subplot_titles=titles)
    px = prices[market].dropna()
    fig.add_trace(go.Scatter(x=px.index, y=px.values, name="prix", line=dict(color="#1f2937", width=1)), row=1, col=1)
    for row, (k, g) in enumerate(groups.items(), start=2):
        fig.add_trace(go.Scatter(x=d["entry_date"], y=d[f"{k}_pct156"], name=g.label, line=dict(width=1.2)), row=row, col=1)
        fig.add_hrect(y0=90, y1=100, fillcolor="#dc2626", opacity=0.15, line_width=0, row=row, col=1)
        fig.add_hrect(y0=0, y1=10, fillcolor="#2563eb", opacity=0.15, line_width=0, row=row, col=1)
        fig.add_hline(y=80, line_dash="dot", line_width=0.7, row=row, col=1)
        fig.add_hline(y=20, line_dash="dot", line_width=0.7, row=row, col=1)
    if ms.show_oi:
        fig.add_trace(go.Scatter(x=d["entry_date"], y=d["oi"], name="OI", line=dict(color="#6b7280", width=1)), row=n, col=1)
    fig.update_layout(height=260 * n + 100, showlegend=False, margin=dict(t=50, b=20), template="plotly_white")
    return fig


def fmt_table(df: pd.DataFrame, with_dd: bool = False) -> str:
    cols = {**TABLE_COLS, **(DD_COLS if with_dd else {})}
    t = df[list(cols)].rename(columns=cols).copy()
    for c in ("moy. signal", "médiane", "moy. référence", "écart vs réf.") + (("DD moy. signal", "DD moy. réf.", "écart DD") if with_dd else ()):
        t[c] = (t[c] * 100).round(2).astype(str) + " %"
    t["taux réussite"] = (t["taux réussite"] * 100).round(0).astype("Int64").astype(str) + " %"
    for c in ("t NW", "p NW", "q BH", "t indép.") + (("p NW (DD)",) if with_dd else ()):
        t[c] = t[c].round(3)
    return t.fillna("").to_html(index=False, border=0, classes="t", na_rep="")


def build_report(ds: pd.DataFrame, res: pd.DataFrame, prices: pd.DataFrame, ms: MarketSet,
                 intro_html: str = "", extra_sections: tuple = ()) -> Path:
    fam = res[res.family_main]
    n_tests, n_p05 = len(fam), int((fam.nw_p < 0.05).sum())
    title = "Backtest du positionnement COT — " + ", ".join(m.label for m in ms.backtest_markets.values())
    parts = [f"""<html><head><meta charset="utf-8"><title>Backtest COT</title><style>
body{{font-family:system-ui,sans-serif;max-width:1250px;margin:auto;padding:16px;color:#1f2937}}
table.t{{border-collapse:collapse;font-size:12px}} .t td,.t th{{padding:2px 7px;border-bottom:1px solid #e5e7eb;text-align:right}}
.warn{{background:#fef3c7;padding:10px 14px;border-radius:6px;margin:8px 0}} details{{margin:6px 0}} summary{{cursor:pointer;font-weight:600}}
</style></head><body><h1>{title}</h1>
<div class="warn"><b>Lecture prudente.</b> Famille principale : {n_tests} tests (seuils 90/10 et 80/20, sans filtre, période complète).
{n_p05} ont p&nbsp;(Newey-West) &lt; 0,05 contre ≈ {round(0.05 * n_tests)} attendus par hasard ; <b>{int((fam.nw_q_bh < 0.10).sum())}</b> restent significatifs
après correction Benjamini-Hochberg (q &lt; 0,10). Les tests sont corrélés entre eux. Rendements simples, entrée à la première clôture
après publication ; référence = moyenne de toutes les semaines. Les lignes « t indép. » utilisent uniquement des débuts d'épisodes non chevauchants.</div>{intro_html}"""]
    first = True
    for market, m in ms.backtest_markets.items():
        label = m.label
        parts.append(f"<h2>{label}</h2>")
        parts.append(price_figure(market, label, ds, prices, ms).to_html(full_html=False, include_plotlyjs=first))
        first = False
        for g, grp in ms.tested_groups.items():
            sub = fam[(fam.market == market) & (fam.group == g)].sort_values(["indicator", "level", "side", "horizon_w"])
            parts.append(f"<details><summary>{label} — {grp.label} : rendements conditionnels (période complète, seuils 90/10 et 80/20)</summary>{fmt_table(sub, ms.drawdown)}</details>")
        rob = res[(res.market == market) & (res.indicator == "pct156") & (res.level == "90/10") & (res["filter"] == "none")
                  & (res.horizon_w == 13)].sort_values(["group", "side", "period"])
        parts.append(f"<details><summary>{label} — robustesse par sous-période (pct156, 90/10, 13 sem.)</summary>"
                     f"{fmt_table(rob.assign(indicator=rob.group + ' / ' + rob.period), ms.drawdown)}</details>")
        conf = res[(res.market == market) & (res.indicator == "pct156") & (res.level == "90/10") & (res["filter"] != "none")
                   & (res.period == "full") & (res.horizon_w == 13)].sort_values(["group", "side", "filter"])
        parts.append(f"<details><summary>{label} — confirmation par le prix (pct156, 90/10, 13 sem. ; réf. = semaines de même tendance)</summary>"
                     f"{fmt_table(conf.assign(indicator=conf.group + ' / ' + conf['filter']), ms.drawdown)}</details>")
    parts.extend(extra_sections)
    parts.append("</body></html>")
    out = ms.output_dir / "report.html"
    out.write_text("\n".join(parts), encoding="utf-8")
    return out
