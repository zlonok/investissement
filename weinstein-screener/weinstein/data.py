"""Market data: batch download from Yahoo Finance, disk cache, weekly resampling."""
from __future__ import annotations

import logging
import re
import time
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from pathlib import Path

import numpy as np
import pandas as pd

OHLCV = ["Open", "High", "Low", "Close", "Volume"]

log = logging.getLogger("weinstein")


# --------------------------------------------------------------------------- cache

def _cache_file(cache_dir: Path, ticker: str) -> Path:
    safe = re.sub(r"[^A-Za-z0-9._-]", "_", ticker.replace("^", "IDX_"))
    return cache_dir / "daily" / f"{safe}.parquet"


def _cache_fresh(path: Path, ttl_hours: float) -> bool:
    return path.exists() and (time.time() - path.stat().st_mtime) < ttl_hours * 3600


def _read_cache(path: Path) -> pd.DataFrame | None:
    try:
        df = pd.read_parquet(path)
        df.index = pd.DatetimeIndex(df.index)
        return df
    except Exception:  # corrupted cache -> re-download
        return None


def _write_cache(path: Path, df: pd.DataFrame) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    df.to_parquet(path)


# --------------------------------------------------------------------------- download

def clean_daily(df: pd.DataFrame) -> pd.DataFrame:
    """Normalise a single-ticker daily frame: OHLCV columns, naive sorted index, no empty rows."""
    if df is None or df.empty:
        return pd.DataFrame(columns=OHLCV)
    df = df.copy()
    for col in OHLCV:
        if col not in df.columns:
            df[col] = np.nan
    df = df[OHLCV].apply(pd.to_numeric, errors="coerce")
    idx = pd.DatetimeIndex(df.index)
    if idx.tz is not None:
        idx = idx.tz_localize(None)
    df.index = idx.normalize()
    df = df[~df.index.duplicated(keep="last")].sort_index()
    return df.dropna(subset=["Close"])


def _split_download(raw: pd.DataFrame, tickers: list[str]) -> dict[str, pd.DataFrame]:
    out: dict[str, pd.DataFrame] = {}
    if raw is None or raw.empty:
        return out
    if isinstance(raw.columns, pd.MultiIndex):
        level0 = set(raw.columns.get_level_values(0))
        for t in tickers:
            if t in level0:
                out[t] = clean_daily(raw[t])
    elif len(tickers) == 1:
        out[tickers[0]] = clean_daily(raw)
    return out


def _download_batch(tickers: list[str], years: int) -> dict[str, pd.DataFrame]:
    import yfinance as yf

    raw = yf.download(
        tickers,
        period=f"{years}y",
        interval="1d",
        auto_adjust=True,
        group_by="ticker",
        threads=True,
        progress=False,
    )
    return _split_download(raw, tickers)


@dataclass
class FetchResult:
    daily: dict[str, pd.DataFrame] = field(default_factory=dict)
    failures: dict[str, str] = field(default_factory=dict)
    from_cache: int = 0
    downloaded: int = 0


def fetch_daily(tickers: list[str], cfg, refresh: bool = False) -> FetchResult:
    """Return daily bars for each ticker, using the disk cache when fresh.

    Never raises for individual tickers: problems end up in `FetchResult.failures`.
    """
    logging.getLogger("yfinance").setLevel(logging.CRITICAL)
    d = cfg.data
    cache_dir = cfg.resolve(d["cache_dir"])
    res = FetchResult()
    todo: list[str] = []

    for t in tickers:
        path = _cache_file(cache_dir, t)
        if not refresh and _cache_fresh(path, float(d["cache_ttl_hours"])):
            cached = _read_cache(path)
            if cached is not None and not cached.empty:
                res.daily[t] = cached
                res.from_cache += 1
                continue
        todo.append(t)

    batch_size = max(1, int(d["batch_size"]))
    max_retries = max(0, int(d["max_retries"]))
    backoff = float(d["backoff_seconds"])
    years = int(d["period_years"])
    errors: dict[str, str] = {}

    pending = list(todo)
    for attempt in range(max_retries + 1):
        if not pending:
            break
        if attempt:
            wait = backoff * (2 ** (attempt - 1))
            print(f"  … nouvelle tentative {attempt}/{max_retries} pour {len(pending)} ticker(s) dans {wait:.0f}s")
            time.sleep(wait)
        missing: list[str] = []
        for i in range(0, len(pending), batch_size):
            batch = pending[i:i + batch_size]
            try:
                got = _download_batch(batch, years)
            except Exception as exc:  # network error, rate limit, ...
                got = {}
                for t in batch:
                    errors[t] = f"erreur de téléchargement : {exc.__class__.__name__}: {exc}"[:200]
            for t in batch:
                df = got.get(t)
                if df is not None and not df.empty:
                    res.daily[t] = df
                    res.downloaded += 1
                    errors.pop(t, None)
                    _write_cache(_cache_file(cache_dir, t), df)
                else:
                    errors.setdefault(t, "aucune donnée (ticker invalide, délisté ou sans historique)")
                    missing.append(t)
        pending = missing

    for t in pending:
        # fall back to a stale cache rather than losing the ticker
        stale = _read_cache(_cache_file(cache_dir, t)) if _cache_file(cache_dir, t).exists() else None
        if stale is not None and not stale.empty:
            res.daily[t] = stale
            print(f"  ⚠ {t} : téléchargement impossible, utilisation du cache périmé")
        else:
            res.failures[t] = errors.get(t, "aucune donnée")
    return res


def fetch_names(tickers: list[str], cfg, known: dict[str, str] | None = None) -> dict[str, str]:
    """Company short names via yfinance, cached in cache/names.json (best effort)."""
    import json
    from concurrent.futures import ThreadPoolExecutor

    names = dict(known or {})
    path = cfg.resolve(cfg.data["cache_dir"]) / "names.json"
    cached: dict[str, str] = {}
    if path.exists():
        try:
            cached = json.loads(path.read_text(encoding="utf-8"))
        except Exception:
            cached = {}
    for t in tickers:
        if t not in names and cached.get(t):
            names[t] = cached[t]
    missing = [t for t in tickers if t not in names]
    if missing and cfg.data.get("fetch_names", True):
        import yfinance as yf

        def lookup(t: str) -> tuple[str, str]:
            try:
                info = yf.Ticker(t).get_info()
                return t, info.get("shortName") or info.get("longName") or ""
            except Exception:
                return t, ""

        with ThreadPoolExecutor(max_workers=8) as pool:
            for t, n in pool.map(lookup, missing):
                if n:
                    names[t] = n
                    cached[t] = n
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(cached, ensure_ascii=False, indent=0), encoding="utf-8")
    return names


# --------------------------------------------------------------------------- weekly

def to_weekly(daily: pd.DataFrame) -> pd.DataFrame:
    """Resample daily bars to weeks ending Friday (W-FRI).

    Open=first, High=max, Low=min, Close=last, Volume=sum. The index label is the
    Friday of each week, even if the last trading day was earlier (holiday).
    Weeks without any trading day are dropped. Volume is NaN when no volume was
    reported for the whole week (min_count=1), and 0 stays 0 (handled downstream).
    """
    daily = clean_daily(daily)
    if daily.empty:
        return pd.DataFrame(columns=OHLCV + ["last_day"])
    rs = daily.resample("W-FRI", label="right", closed="right")
    weekly = pd.DataFrame({
        "Open": rs["Open"].first(),
        "High": rs["High"].max(),
        "Low": rs["Low"].min(),
        "Close": rs["Close"].last(),
        "Volume": rs["Volume"].sum(min_count=1),
    })
    last_day = pd.Series(daily.index, index=daily.index).resample("W-FRI", label="right", closed="right").last()
    weekly["last_day"] = last_day
    return weekly.dropna(subset=["Close"])


def week_is_closed(week_end: pd.Timestamp, now: datetime | None = None, close_utc_hour: int = 22) -> bool:
    """A W-FRI week is closed once Friday `close_utc_hour`:00 UTC has passed."""
    now = now or datetime.now(timezone.utc)
    if now.tzinfo is None:
        now = now.replace(tzinfo=timezone.utc)
    cutoff = datetime(week_end.year, week_end.month, week_end.day, tzinfo=timezone.utc) + timedelta(hours=close_utc_hour)
    return now >= cutoff


def split_partial_week(weekly: pd.DataFrame, now: datetime | None = None, close_utc_hour: int = 22
                       ) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Return (closed weeks, partial current week or empty frame)."""
    if weekly.empty:
        return weekly, weekly.iloc[0:0]
    last = weekly.index[-1]
    if week_is_closed(last, now, close_utc_hour):
        return weekly, weekly.iloc[0:0]
    return weekly.iloc[:-1], weekly.iloc[-1:]


def align_benchmark(stock_weekly: pd.DataFrame, bench_weekly: pd.DataFrame) -> pd.Series:
    """Benchmark weekly close on the stock's weeks; ffill at most one missing week."""
    bench = bench_weekly["Close"].sort_index()
    union = bench.index.union(stock_weekly.index)
    return bench.reindex(union).ffill(limit=1).reindex(stock_weekly.index)
