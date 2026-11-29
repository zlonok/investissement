"""Pipeline complet : python -m src.run_all [--set commodities|financials|all]"""
import argparse
from pathlib import Path

from src.align import build_dataset
from src.backtest import run_backtest
from src.config import load_set
from src.download import load_cot, load_prices
from src.indicators import compute_indicators
from src.report import build_report
from src.fin_extras import build_extras

ROOT = Path(__file__).resolve().parent.parent


def run_set(name: str):
    ms = load_set(name)
    (ROOT / "data" / "processed").mkdir(parents=True, exist_ok=True)
    ms.output_dir.mkdir(parents=True, exist_ok=True)
    cot, prices = load_cot(ms), load_prices(ms)
    ind = compute_indicators(cot, ms)
    ds = build_dataset(ind, prices, ms)
    ds.to_parquet(ROOT / "data" / "processed" / ms.processed_name)
    res = run_backtest(ds, ms)
    res.to_csv(ms.output_dir / "results.csv", index=False)
    intro, extra = "", ()
    if name == "financials":
        intro, extra, hres, cons = build_extras(ds, cot, ind, prices, ms)
    build_report(ds, res, prices, ms, intro, extra)
    print(f"[{name}] dataset: {len(ds)} lignes ; résultats: {len(res)} lignes ; famille principale: {int(res.family_main.sum())} tests")
    return ds, res


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--set", default="commodities", choices=["commodities", "financials", "all"])
    a = ap.parse_args()
    for name in (["commodities", "financials"] if a.set == "all" else [a.set]):
        run_set(name)


if __name__ == "__main__":
    main()
