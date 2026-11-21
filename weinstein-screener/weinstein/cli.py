"""Command line interface: `python -m weinstein run ...`."""
from __future__ import annotations

import argparse
import sys
import time
from collections import Counter
from pathlib import Path

import pandas as pd

from .config import load_config
from .data import fetch_daily, fetch_names
from .indicators import classify_slope, slope_distribution
from .pipeline import analyze
from .signals import SIGNAL_BUY
from .stages import classify_stages
from .universe import load_universe


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="python -m weinstein",
                                description="Screener Stage Analysis (Stan Weinstein) sur données hebdomadaires Yahoo Finance.")
    p.add_argument("command", nargs="?", default="run", choices=["run"], help="commande (par défaut : run)")
    p.add_argument("--universe", "-u", help="fichier de tickers, nom de watchlist, 'sp500', ou liste séparée par des virgules")
    p.add_argument("--out", "-o", default="output", help="dossier de sortie (par défaut : output/)")
    p.add_argument("--benchmark", "-b", help="indice de référence par défaut (remplace ^GSPC ; les suffixes et overrides restent prioritaires)")
    p.add_argument("--refresh", action="store_true", help="ignorer le cache et tout re-télécharger")
    p.add_argument("--include-partial-week", action="store_true", help="classer sur la semaine en cours (incomplète)")
    p.add_argument("--diagnose", metavar="TICKER", help="afficher la distribution des pentes de la MM30 pour calibrer flat_threshold")
    p.add_argument("--config", "-c", help="chemin vers un config.yaml")
    p.add_argument("--no-names", action="store_true", help="ne pas rechercher les noms des sociétés")
    return p


def _resolve_out(out: str, cfg) -> Path:
    p = Path(out).expanduser()
    return p if p.is_absolute() else Path.cwd() / p


def diagnose(ticker: str, cfg, refresh: bool, include_partial: bool) -> int:
    ticker = ticker.upper()
    bench = cfg.benchmark_for(ticker)
    res = fetch_daily([ticker, bench], cfg, refresh=refresh)
    if ticker not in res.daily:
        print(f"✗ {ticker} : {res.failures.get(ticker, 'aucune donnée')}")
        return 1
    r = analyze(ticker, res.daily[ticker], bench, res.daily.get(bench), cfg, include_partial=include_partial)
    f = r.frame.loc[~r.frame["partial"]] if not include_partial else r.frame
    thr = float(cfg.ind["flat_threshold"])
    print(f"\nDiagnostic {ticker} (indice {bench}) — {len(f)} semaines clôturées, dernière : {f.index[-1]:%Y-%m-%d}")
    print(f"Pente MM{cfg.ind['ma_weeks']} = (MM_t / MM_t-{cfg.ind['slope_lookback']} - 1) / "
          f"{cfg.ind['slope_lookback']} x 100, en %/semaine\n")
    print("Quantiles de la pente :")
    print(slope_distribution(f["slope"]).round(3).to_string())
    print("\nEffet du seuil 'plate' (flat_threshold) :")
    rows = []
    for t in sorted({0.05, 0.10, 0.15, 0.20, 0.30, thr}):
        sd = classify_slope(f["slope"], t)
        tmp = f.copy()
        tmp["slope_dir"] = sd
        st = classify_stages(tmp, int(cfg.stages["confirm_weeks"]))["stage"]
        st = st[st > 0]
        changes = int((st != st.shift()).sum() - 1) if len(st) else 0
        years = max(len(st) / 52, 1e-9)
        cnt = st.value_counts(normalize=True)
        rows.append({
            "seuil": f"{t:.2f}" + (" *" if abs(t - thr) < 1e-12 else ""),
            "% plate": round(100 * (sd == 0).mean(), 1),
            "% hausse": round(100 * (sd > 0).mean(), 1),
            "% baisse": round(100 * (sd < 0).mean(), 1),
            "chgts stade/an": round(changes / years, 2),
            **{f"% S{k}": round(100 * cnt.get(k, 0), 1) for k in (1, 2, 3, 4)},
        })
    print(pd.DataFrame(rows).to_string(index=False))
    print("  (* = seuil actuel ; beaucoup de changements de stade par an = seuil trop bas ou confirmation trop courte)")
    cols = ["Close", "ma", "slope", "slope_dir", "dist_pct", "mrs", "mrs_dir", "stage_raw", "stage", "stage_pending"]
    print("\n12 dernières semaines :")
    print(f[cols].tail(12).round(2).to_string())
    s = r.summary
    print(f"\nStade {s['stage']}{' (alerte : clôture sous la MM30)' if s['stage_alert'] else ''} — signal : {s['signal']}"
          f" — score : {s['score']}")
    return 0


def run(args) -> int:
    t0 = time.time()
    cfg = load_config(args.config)
    if args.benchmark:
        cfg.raw["benchmarks"]["default"] = args.benchmark
    include_partial = bool(args.include_partial_week or cfg.data.get("include_partial_week"))
    if args.no_names:
        cfg.raw["data"]["fetch_names"] = False

    if args.diagnose:
        return diagnose(args.diagnose, cfg, args.refresh, include_partial)

    try:
        tickers, known_names = load_universe(args.universe, cfg)
    except Exception as exc:
        print(f"✗ Univers : {exc}")
        return 2
    if not tickers:
        print("✗ Univers vide.")
        return 2
    bench_of = {t: cfg.benchmark_for(t) for t in tickers}
    benches = sorted(set(bench_of.values()))
    print(f"▶ {len(tickers)} ticker(s), indice(s) de référence : {', '.join(benches)}")
    print("▶ Téléchargement / cache Yahoo Finance…")
    symbols = list(dict.fromkeys(tickers + benches))
    fetched = fetch_daily(symbols, cfg, refresh=args.refresh)
    print(f"  {fetched.downloaded} téléchargé(s), {fetched.from_cache} depuis le cache")

    failures: dict[str, str] = {t: why for t, why in fetched.failures.items() if t in bench_of}
    for b in benches:
        if b in fetched.failures:
            print(f"  ⚠ indice {b} indisponible : le RS de Mansfield ne sera pas calculé pour les tickers concernés")

    print("▶ Analyse hebdomadaire…")
    results = []
    for t in tickers:
        if t not in fetched.daily:
            continue
        b = bench_of[t]
        try:
            results.append(analyze(t, fetched.daily[t], b, fetched.daily.get(b), cfg, include_partial=include_partial))
        except Exception as exc:  # never crash the run for one ticker
            failures[t] = f"erreur d'analyse : {exc.__class__.__name__}: {exc}"[:200]

    names = fetch_names([r.ticker for r in results], cfg, known_names) if results else {}
    out_dir = _resolve_out(args.out, cfg)
    from .report import write_outputs
    html_path, csv_path = write_outputs(results, names, failures, cfg, out_dir, include_partial)

    # --- console recap
    stages = Counter(r.summary["stage"] for r in results if r.summary["sufficient"])
    signals = Counter(r.summary["signal"] for r in results)
    print("\n=== Récapitulatif ===")
    week = max((r.summary["week"] for r in results), default="n/d")
    print(f"Semaine analysée : {week}{' (semaine en cours incluse)' if include_partial else ' (dernière semaine clôturée)'}")
    print("Stades : " + " | ".join(f"S{k} : {stages.get(k, 0)}" for k in (1, 2, 3, 4)))
    print("Signaux : " + " | ".join(f"{k} : {v}" for k, v in signals.most_common()))
    buys = [r.ticker for r in results if r.summary["signal"] == SIGNAL_BUY]
    if buys:
        print(f"ACHAT (cassure) : {', '.join(buys)}")
    warn = [(r.ticker, w) for r in results for w in r.warnings]
    if warn:
        print(f"\nAvertissements ({len(warn)}) :")
        for t, w in warn:
            print(f"  • {t} : {w}")
    if failures:
        print(f"\nÉchecs ({len(failures)}) :")
        for t, why in sorted(failures.items()):
            print(f"  ✗ {t} : {why}")
    print(f"\n✓ Tableau de bord : {html_path}")
    print(f"✓ CSV            : {csv_path}")
    print(f"  ({len(results)} ticker(s) analysé(s) en {time.time() - t0:.1f}s)")
    return 0


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        return run(args)
    except KeyboardInterrupt:
        print("\nInterrompu.")
        return 130


if __name__ == "__main__":
    sys.exit(main())
