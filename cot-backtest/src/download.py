"""Étape 1 : téléchargement des données COT (CFTC) et des prix (yfinance), avec cache parquet."""
import os
import tempfile
from pathlib import Path

import cot_reports
import pandas as pd
import yfinance as yf

ROOT = Path(__file__).resolve().parent.parent
RAW = ROOT / "data" / "raw"

# Années téléchargées. Le rapport disaggregated commence en 2006 : les années 2006-2009 ne servent
# que de période de chauffe aux indicateurs glissants (voir DECISIONS.md) ; les tests démarrent en 2010.
COT_FIRST_YEAR = 2006
BACKTEST_START = pd.Timestamp("2010-01-01")

# code CFTC -> (nom court, fragment attendu dans Market_and_Exchange_Names, ticker yfinance)
MARKETS = {
    "085692": ("copper", "COPPER", "HG=F"),
    "088691": ("gold", "GOLD - COMMODITY EXCHANGE", "GC=F"),
    "084691": ("silver", "SILVER - COMMODITY EXCHANGE", "SI=F"),
}

# colonnes vérifiées dans la sortie réelle de cot_reports (rapport disaggregated_fut)
COT_COLS = {
    "Report_Date_as_YYYY-MM-DD": "report_date",
    "CFTC_Contract_Market_Code": "code",
    "Market_and_Exchange_Names": "market_name",
    "Open_Interest_All": "oi",
    "M_Money_Positions_Long_All": "mm_long",
    "M_Money_Positions_Short_All": "mm_short",
    "Prod_Merc_Positions_Long_All": "pm_long",
    "Prod_Merc_Positions_Short_All": "pm_short",
}


HIST_LAST_YEAR = 2016  # l'archive historique de la CFTC couvre 2006-2016 ; les fichiers annuels n'existent qu'à partir de 2010


def _in_tmpdir(fn, *args, **kwargs):
    """cot_reports extrait ses fichiers dans le répertoire courant : on travaille dans un dossier temporaire."""
    cwd = os.getcwd()
    with tempfile.TemporaryDirectory() as tmp:
        os.chdir(tmp)
        try:
            return fn(*args, **kwargs)
        finally:
            os.chdir(cwd)


def _fetch_cot_hist() -> pd.DataFrame:
    """Archive 2006-2016 (cache parquet)."""
    RAW.mkdir(parents=True, exist_ok=True)
    path = RAW / "cot_disagg_fut_2006_2016.parquet"
    if path.exists():
        return pd.read_parquet(path)
    df = _in_tmpdir(cot_reports.cot_hist, "disaggregated_fut", store_txt=False, verbose=False)
    df.to_parquet(path)
    return df


def _fetch_cot_year(year: int) -> pd.DataFrame:
    """Fichier annuel (cache parquet). L'année en cours est toujours retéléchargée."""
    path = RAW / f"cot_disagg_fut_{year}.parquet"
    if path.exists() and year < pd.Timestamp.today().year:
        return pd.read_parquet(path)
    df = _in_tmpdir(cot_reports.cot_year, year, "disaggregated_fut", store_txt=False, verbose=False)
    df.to_parquet(path)
    return df


def load_cot() -> pd.DataFrame:
    """COT filtré sur nos 3 marchés (par code CFTC, avec contrôle du nom), une ligne par semaine et marché."""
    frames = [_fetch_cot_hist()] + [_fetch_cot_year(y) for y in range(HIST_LAST_YEAR + 1, pd.Timestamp.today().year + 1)]
    df = pd.concat(frames, ignore_index=True)
    df["CFTC_Contract_Market_Code"] = df["CFTC_Contract_Market_Code"].astype(str).str.strip().str.zfill(6)
    df = df[df["CFTC_Contract_Market_Code"].isin(MARKETS)][list(COT_COLS)].rename(columns=COT_COLS)
    df["report_date"] = pd.to_datetime(df["report_date"])
    # contrôle : le nom du marché doit correspondre au code attendu
    for code, (name, fragment, _) in MARKETS.items():
        names = df.loc[df["code"] == code, "market_name"].unique()
        if len(names) == 0 or not all(fragment in n for n in names):
            raise RuntimeError(f"Marché inattendu pour le code {code} ({name}) : {names}")
    df["market"] = df["code"].map({c: v[0] for c, v in MARKETS.items()})
    dup = df.duplicated(["market", "report_date"]).sum()
    if dup:
        raise RuntimeError(f"{dup} doublons (marché, date) dans le COT : à investiguer")
    return df.sort_values(["market", "report_date"]).reset_index(drop=True)


def load_prices() -> pd.DataFrame:
    """Prix journaliers (clôtures ajustées non utilisées : séries front-month continues, sauts au roll)."""
    RAW.mkdir(parents=True, exist_ok=True)
    out = {}
    for code, (name, _, ticker) in MARKETS.items():
        path = RAW / f"price_{name}.parquet"
        if path.exists():
            out[name] = pd.read_parquet(path)["close"]
            continue
        h = yf.download(ticker, start="2005-01-01", auto_adjust=False, progress=False)
        if h.empty:
            raise RuntimeError(f"yfinance n'a rien renvoyé pour {ticker}")
        close = h["Close"].squeeze().rename("close")
        close.index = pd.to_datetime(close.index).tz_localize(None)
        close.dropna().to_frame().to_parquet(path)
        out[name] = close.dropna()
    return pd.DataFrame(out)


if __name__ == "__main__":
    cot = load_cot()
    print(cot.groupby("market")["report_date"].agg(["min", "max", "count"]))
    px = load_prices()
    print(px.describe())
    print(px.tail())
