"""Étape 3 : alignement temporel COT / prix (aucun look-ahead).

Chaîne : date d'arrêté (mardi) -> date de publication -> première clôture STRICTEMENT postérieure (entrée)
-> rendements futurs. Les indicateurs COT sont attachés à la semaine d'arrêté, donc connus à la publication.
"""
import numpy as np
import pandas as pd
from pandas.tseries.holiday import USFederalHolidayCalendar
from pandas.tseries.offsets import CustomBusinessDay

from src.config import MarketSet

HORIZONS = (4, 8, 13, 26)  # semaines
BACKTEST_START = pd.Timestamp("2010-01-01")
MA_WEEKS = 30
MA_SLOPE_WEEKS = 4  # "MA qui monte" : MA30 > MA30 d'il y a 4 semaines (voir DECISIONS.md)

_HOLIDAYS = USFederalHolidayCalendar().holidays("2005-01-01", "2030-12-31")
_BDAY = CustomBusinessDay(holidays=_HOLIDAYS)

# Shutdown 2025 : dates de publication réelles du rattrapage (CFTC, annonce du 9 déc. 2025, calendrier accéléré).
SHUTDOWN_PUBLICATION = {
    "2025-09-30": "2025-11-19", "2025-10-07": "2025-11-21", "2025-10-14": "2025-11-25",
    "2025-10-21": "2025-12-02", "2025-10-28": "2025-12-05", "2025-11-04": "2025-12-09",
    "2025-11-10": "2025-12-10", "2025-11-18": "2025-12-12", "2025-11-25": "2025-12-15",
    "2025-12-02": "2025-12-17", "2025-12-09": "2025-12-19", "2025-12-16": "2025-12-23",
    "2025-12-23": "2025-12-29",
}
SHUTDOWN_PUBLICATION = {pd.Timestamp(k): pd.Timestamp(v) for k, v in SHUTDOWN_PUBLICATION.items()}


def publication_date(report_date: pd.Timestamp) -> pd.Timestamp:
    """Date de publication : vendredi de la semaine de l'arrêté, décalé d'un jour ouvré par jour férié fédéral
    tombant du mercredi au vendredi (ex. Thanksgiving -> lundi). Le mardi nominal sert de base car la CFTC
    décale parfois la date d'arrêté au lundi/mercredi (férié le mardi)."""
    report_date = pd.Timestamp(report_date).normalize()
    if report_date in SHUTDOWN_PUBLICATION:
        return SHUTDOWN_PUBLICATION[report_date]
    tuesday = report_date + pd.Timedelta(days=1 - report_date.day_of_week)
    friday = tuesday + pd.Timedelta(days=3)
    n_hol = _HOLIDAYS.isin(pd.date_range(tuesday + pd.Timedelta(days=1), friday)).sum()
    return friday + n_hol * _BDAY if n_hol else friday


def entry_date(pub: pd.Timestamp, trading_days: pd.DatetimeIndex) -> pd.Timestamp:
    """Première séance de bourse STRICTEMENT après la publication (la publication a lieu à 15h30 ET, après le règlement)."""
    i = trading_days.searchsorted(pub, side="right")
    return trading_days[i] if i < len(trading_days) else pd.NaT


def forward_returns(close: pd.Series, entries: pd.Series, with_dd: bool = False) -> pd.DataFrame:
    """Rendement simple entre la clôture d'entrée et la première clôture >= entrée + h semaines (NaN si hors données).
    Avec `with_dd` : drawdown maximal (négatif) de la clôture d'entrée à la clôture de sortie, par rapport au plus haut
    atteint depuis l'entrée."""
    idx = close.index
    vals = close.to_numpy()
    out = {f"ret_{h}w": [] for h in HORIZONS}
    if with_dd:
        out.update({f"dd_{h}w": [] for h in HORIZONS})
    for d in entries:
        i0 = idx.get_loc(d) if not pd.isna(d) else None
        for h in HORIZONS:
            j = idx.searchsorted(d + pd.Timedelta(weeks=h), side="left") if i0 is not None else None
            ok = j is not None and j < len(idx)
            out[f"ret_{h}w"].append(vals[j] / vals[i0] - 1 if ok else np.nan)
            if with_dd:
                seg = vals[i0:j + 1] if ok else None
                out[f"dd_{h}w"].append((seg / np.maximum.accumulate(seg) - 1).min() if ok else np.nan)
    return pd.DataFrame(out, index=entries.index)


def weekly_trend(close: pd.Series) -> pd.DataFrame:
    """Tendance hebdomadaire (clôture du vendredi). Bull = clôture > MA30 et MA30 en hausse (stade 2 de Weinstein) ;
    bear = clôture < MA30 et MA30 en baisse (stade 4). `week_end` est la date de la barre : connue à cette date."""
    w = close.resample("W-FRI").last().dropna()
    ma = w.rolling(MA_WEEKS).mean()
    rising = ma > ma.shift(MA_SLOPE_WEEKS)
    falling = ma < ma.shift(MA_SLOPE_WEEKS)
    return pd.DataFrame({"week_end": w.index, "stage2": (w > ma) & rising & ma.notna(),
                         "stage4": (w < ma) & falling & ma.notna()})


def build_dataset(ind: pd.DataFrame, prices: pd.DataFrame, ms: MarketSet) -> pd.DataFrame:
    """Une ligne par (marché, semaine d'arrêté) : indicateurs + dates + rendements futurs + tendance connue à la publication."""
    frames = []
    for market, g in ind.groupby("market"):
        if market not in ms.backtest_markets:
            continue
        close = prices[market].dropna()
        g = g.sort_values("report_date").copy()
        g["pub_date"] = g["report_date"].map(publication_date)
        g["entry_date"] = [entry_date(p, close.index) for p in g["pub_date"]]
        g["entry_price"] = g["entry_date"].map(close)
        g = g.join(forward_returns(close, g["entry_date"], with_dd=ms.drawdown).set_index(g.index))
        # tendance : dernière barre hebdo terminée AVANT l'entrée et au plus tard à la publication
        tr = weekly_trend(close)
        tr["week_end"] = tr["week_end"].astype("datetime64[ns]")
        g["pub_date"] = g["pub_date"].astype("datetime64[ns]")
        g = pd.merge_asof(g.sort_values("pub_date"), tr, left_on="pub_date", right_on="week_end", direction="backward")
        frames.append(g)
    ds = pd.concat(frames, ignore_index=True)
    ds = ds[ds["entry_date"] >= BACKTEST_START]  # 2006-2009 = chauffe uniquement
    return ds.sort_values(["market", "report_date"]).reset_index(drop=True)
