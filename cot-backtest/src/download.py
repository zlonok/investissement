"""Étape 1 : téléchargement des données COT (CFTC) et des prix (yfinance), avec cache parquet.
Paramétré par un jeu de marchés (config/markets.yaml) : type de rapport, groupes de participants, marchés."""
import os
import tempfile
from pathlib import Path

import cot_reports
import pandas as pd
import yfinance as yf

from src.config import MarketSet

ROOT = Path(__file__).resolve().parent.parent
RAW = ROOT / "data" / "raw"

# Années téléchargées. Les rapports démarrent en 2006 : 2006-2009 ne servent que de période de chauffe aux indicateurs
# glissants (voir DECISIONS.md) ; les tests démarrent en 2010.
COT_FIRST_YEAR = 2006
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


def _fetch_cot_hist(ms: MarketSet) -> pd.DataFrame:
    """Archive 2006-2016 (cache parquet)."""
    RAW.mkdir(parents=True, exist_ok=True)
    path = RAW / f"cot_{ms.raw_tag}_2006_2016.parquet"
    if path.exists():
        return pd.read_parquet(path)
    df = _in_tmpdir(cot_reports.cot_hist, ms.cot_report, store_txt=False, verbose=False)
    df.to_parquet(path)
    return df


def _fetch_cot_year(ms: MarketSet, year: int) -> pd.DataFrame:
    """Fichier annuel (cache parquet). L'année en cours est toujours retéléchargée."""
    path = RAW / f"cot_{ms.raw_tag}_{year}.parquet"
    if path.exists() and year < pd.Timestamp.today().year:
        return pd.read_parquet(path)
    df = _in_tmpdir(cot_reports.cot_year, year, ms.cot_report, store_txt=False, verbose=False)
    df.to_parquet(path)
    return df


def cot_columns(ms: MarketSet) -> dict:
    """Colonnes COT à garder -> noms internes (<groupe>_long, <groupe>_short, oi). Noms vérifiés dans les données réelles."""
    cols = {"Report_Date_as_YYYY-MM-DD": "report_date", "CFTC_Contract_Market_Code": "code",
            "Market_and_Exchange_Names": "market_name", "Open_Interest_All": "oi"}
    for k, g in ms.groups.items():
        cols[f"{g.prefix}_Positions_Long_All"] = f"{k}_long"
        cols[f"{g.prefix}_Positions_Short_All"] = f"{k}_short"
    return cols


def load_cot(ms: MarketSet) -> pd.DataFrame:
    """COT filtré sur les marchés du jeu (par code CFTC, avec contrôle du nom), une ligne par semaine et marché."""
    frames = [_fetch_cot_hist(ms)] + [_fetch_cot_year(ms, y) for y in range(HIST_LAST_YEAR + 1, pd.Timestamp.today().year + 1)]
    df = pd.concat(frames, ignore_index=True)
    df["CFTC_Contract_Market_Code"] = df["CFTC_Contract_Market_Code"].astype(str).str.strip().str.zfill(6)
    by_code = {m.code.zfill(6): m for m in ms.markets.values()}
    df = df[df["CFTC_Contract_Market_Code"].isin(by_code)][list(cot_columns(ms))].rename(columns=cot_columns(ms))
    df["report_date"] = pd.to_datetime(df["report_date"])
    # contrôle : le nom du marché doit correspondre au code attendu, à toutes les dates
    for code, m in by_code.items():
        names = df.loc[df["code"] == code, "market_name"].unique()
        frags = [f.strip().upper() for f in m.fragment.split("|")]  # plusieurs libellés admis si le marché a été renommé
        if len(names) == 0 or not all(any(f in n.upper() for f in frags) for n in names):
            raise RuntimeError(f"Marché inattendu pour le code {code} ({m.key}) : {names}")
    df["market"] = df["code"].map({c: m.key for c, m in by_code.items()})
    dup = df.duplicated(["market", "report_date"]).sum()
    if dup:
        raise RuntimeError(f"{dup} doublons (marché, date) dans le COT : à investiguer")
    return df.sort_values(["market", "report_date"]).reset_index(drop=True)


def load_prices(ms: MarketSet) -> pd.DataFrame:
    """Prix journaliers (clôtures non ajustées : séries front-month continues, sauts au roll)."""
    RAW.mkdir(parents=True, exist_ok=True)
    out = {}
    for m in ms.markets.values():
        path = RAW / f"price_{m.key}.parquet"
        if path.exists():
            out[m.key] = pd.read_parquet(path)["close"]
            continue
        h = yf.download(m.ticker, start="2005-01-01", auto_adjust=False, progress=False)
        if h.empty:
            raise RuntimeError(f"yfinance n'a rien renvoyé pour {m.ticker}")
        close = h["Close"].squeeze().rename("close")
        close.index = pd.to_datetime(close.index).tz_localize(None)
        close.dropna().to_frame().to_parquet(path)
        out[m.key] = close.dropna()
    return pd.DataFrame(out)
