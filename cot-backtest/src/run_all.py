"""Pipeline complet : python -m src.run_all"""
from pathlib import Path

from src.align import build_dataset
from src.backtest import run_backtest
from src.download import load_cot, load_prices
from src.indicators import compute_indicators
from src.report import build_report

ROOT = Path(__file__).resolve().parent.parent


def main():
    (ROOT / "data" / "processed").mkdir(parents=True, exist_ok=True)
    (ROOT / "output").mkdir(exist_ok=True)
    cot, prices = load_cot(), load_prices()
    ds = build_dataset(compute_indicators(cot), prices)
    ds.to_parquet(ROOT / "data" / "processed" / "dataset.parquet")
    res = run_backtest(ds)
    res.to_csv(ROOT / "output" / "results.csv", index=False)
    build_report(ds, res, prices)
    print(f"dataset: {len(ds)} lignes ; résultats: {len(res)} lignes ; famille principale: {int(res.family_main.sum())} tests")
    return ds, res


if __name__ == "__main__":
    main()
