"""Étape 5 : rapport HTML autonome (plotly embarqué) à partir du dataset et de results.csv."""
from pathlib import Path

import pandas as pd
import plotly.graph_objects as go
from plotly.subplots import make_subplots

from src.indicators import GROUPS

ROOT = Path(__file__).resolve().parent.parent
MARKET_FR = {"copper": "Cuivre (HG)", "gold": "Or (GC)", "silver": "Argent (SI)"}
TABLE_COLS = {"indicator": "indicateur", "level": "seuils", "side": "extrême", "horizon_w": "horizon (sem.)",
              "n_obs": "obs.", "n_episodes": "épisodes", "n_indep": "obs. indép.", "mean": "moy. signal",
              "median": "médiane", "hit_rate": "taux réussite", "ref_mean": "moy. référence", "diff_vs_ref": "écart vs réf.",
              "nw_t": "t NW", "nw_p": "p NW", "nw_q_bh": "q BH", "indep_t": "t indép."}


def price_figure(market: str, ds: pd.DataFrame, prices: pd.DataFrame) -> go.Figure:
    d = ds[ds.market == market].sort_values("entry_date")
    fig = make_subplots(rows=3, cols=1, shared_xaxes=True, vertical_spacing=0.05, row_heights=[0.5, 0.25, 0.25],
                        subplot_titles=("Prix (front-month continu, sauts au roll)",
                                        "Managed Money — rang percentile 156 sem.", "Producer/Merchant — rang percentile 156 sem."))
    px = prices[market].dropna()
    fig.add_trace(go.Scatter(x=px.index, y=px.values, name="prix", line=dict(color="#1f2937", width=1)), row=1, col=1)
    for row, g in ((2, "mm"), (3, "pm")):
        fig.add_trace(go.Scatter(x=d["entry_date"], y=d[f"{g}_pct156"], name=GROUPS[g], line=dict(width=1.2)), row=row, col=1)
        fig.add_hrect(y0=90, y1=100, fillcolor="#dc2626", opacity=0.15, line_width=0, row=row, col=1)
        fig.add_hrect(y0=0, y1=10, fillcolor="#2563eb", opacity=0.15, line_width=0, row=row, col=1)
        fig.add_hline(y=80, line_dash="dot", line_width=0.7, row=row, col=1)
        fig.add_hline(y=20, line_dash="dot", line_width=0.7, row=row, col=1)
    fig.update_layout(height=720, showlegend=False, margin=dict(t=50, b=20), template="plotly_white")
    return fig


def fmt_table(df: pd.DataFrame) -> str:
    t = df[list(TABLE_COLS)].rename(columns=TABLE_COLS).copy()
    for c in ("moy. signal", "médiane", "moy. référence", "écart vs réf."):
        t[c] = (t[c] * 100).round(2).astype(str) + " %"
    t["taux réussite"] = (t["taux réussite"] * 100).round(0).astype("Int64").astype(str) + " %"
    for c in ("t NW", "p NW", "q BH", "t indép."):
        t[c] = t[c].round(3)
    return t.fillna("").to_html(index=False, border=0, classes="t", na_rep="")


def build_report(ds: pd.DataFrame, res: pd.DataFrame, prices: pd.DataFrame) -> Path:
    fam = res[res.family_main]
    n_tests, n_p05 = len(fam), int((fam.nw_p < 0.05).sum())
    parts = [f"""<html><head><meta charset="utf-8"><title>Backtest COT</title><style>
body{{font-family:system-ui,sans-serif;max-width:1250px;margin:auto;padding:16px;color:#1f2937}}
table.t{{border-collapse:collapse;font-size:12px}} .t td,.t th{{padding:2px 7px;border-bottom:1px solid #e5e7eb;text-align:right}}
.warn{{background:#fef3c7;padding:10px 14px;border-radius:6px}} details{{margin:6px 0}} summary{{cursor:pointer;font-weight:600}}
</style></head><body><h1>Backtest du positionnement COT — cuivre, or, argent</h1>
<div class="warn"><b>Lecture prudente.</b> Famille principale : {n_tests} tests (seuils 90/10 et 80/20, sans filtre, période complète).
{n_p05} ont p&nbsp;(Newey-West) &lt; 0,05 contre ≈ {round(0.05 * n_tests)} attendus par hasard ; <b>{int((fam.nw_q_bh < 0.10).sum())}</b> restent significatifs
après correction Benjamini-Hochberg (q &lt; 0,10). Les tests sont corrélés entre eux. Rendements simples, entrée à la première clôture
après publication ; référence = moyenne de toutes les semaines. Les lignes « t indép. » utilisent uniquement des débuts d'épisodes non chevauchants.</div>"""]
    for market, label in MARKET_FR.items():
        parts.append(f"<h2>{label}</h2>")
        parts.append(price_figure(market, ds, prices).to_html(full_html=False, include_plotlyjs=(market == "copper")))
        for g, gname in GROUPS.items():
            sub = fam[(fam.market == market) & (fam.group == g)].sort_values(["indicator", "level", "side", "horizon_w"])
            parts.append(f"<details><summary>{label} — {gname} : rendements conditionnels (période complète, seuils 90/10 et 80/20)</summary>{fmt_table(sub)}</details>")
        rob = res[(res.market == market) & (res.indicator == "pct156") & (res.level == "90/10") & (res["filter"] == "none")
                  & (res.horizon_w == 13)].sort_values(["group", "side", "period"])
        parts.append(f"<details><summary>{label} — robustesse par sous-période (pct156, 90/10, 13 sem.)</summary>"
                     f"{fmt_table(rob.assign(indicator=rob.group + ' / ' + rob.period))}</details>")
        conf = res[(res.market == market) & (res.indicator == "pct156") & (res.level == "90/10") & (res["filter"] != "none")
                   & (res.period == "full") & (res.horizon_w == 13)].sort_values(["group", "side", "filter"])
        parts.append(f"<details><summary>{label} — confirmation par le prix (pct156, 90/10, 13 sem. ; réf. = semaines de même tendance)</summary>"
                     f"{fmt_table(conf.assign(indicator=conf.group + ' / ' + conf['filter']))}</details>")
    parts.append("</body></html>")
    out = ROOT / "output" / "report.html"
    out.write_text("\n".join(parts), encoding="utf-8")
    return out
