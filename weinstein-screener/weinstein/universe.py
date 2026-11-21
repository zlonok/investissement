"""Ticker universe: text files, named watchlists and the S&P 500 list from Wikipedia."""
from __future__ import annotations

import json
import time
from io import StringIO
from pathlib import Path

from .config import Config

SP500_URL = "https://en.wikipedia.org/wiki/List_of_S%26P_500_companies"
SP500_CACHE_DAYS = 7


def parse_ticker_file(path: Path) -> list[str]:
    """One ticker per line; '#' starts a comment (full line or inline)."""
    tickers: list[str] = []
    for line in path.read_text(encoding="utf-8").splitlines():
        token = line.split("#", 1)[0].strip()
        if token:
            tickers.append(token.split()[0].upper())
    return tickers


def fetch_sp500(cfg: Config) -> tuple[list[str], dict[str, str]]:
    """Return S&P 500 tickers (Yahoo format) and names, cached for a week."""
    cache = cfg.resolve(cfg.data["cache_dir"]) / "sp500.json"
    if cache.exists() and time.time() - cache.stat().st_mtime < SP500_CACHE_DAYS * 86400:
        payload = json.loads(cache.read_text(encoding="utf-8"))
        return payload["tickers"], payload["names"]

    import pandas as pd
    import requests

    resp = requests.get(SP500_URL, headers={"User-Agent": "Mozilla/5.0 (weinstein-screener)"}, timeout=30)
    resp.raise_for_status()
    table = pd.read_html(StringIO(resp.text), attrs={"id": "constituents"})[0]
    tickers = [str(s).strip().replace(".", "-") for s in table["Symbol"]]
    names = dict(zip(tickers, (str(n) for n in table["Security"])))
    cache.parent.mkdir(parents=True, exist_ok=True)
    cache.write_text(json.dumps({"tickers": tickers, "names": names}), encoding="utf-8")
    return tickers, names


def load_universe(spec: str | None, cfg: Config) -> tuple[list[str], dict[str, str]]:
    """Resolve a universe spec.

    `spec` is a comma-separated list where each item is either `sp500`, a path to a
    ticker file, or the name of a watchlist in `watchlists/<name>.txt`.
    Returns (unique tickers in order, known names).
    """
    spec = spec or cfg.raw.get("universe") or "tickers.txt"
    tickers: list[str] = []
    names: dict[str, str] = {}
    for item in (s.strip() for s in str(spec).split(",")):
        if not item:
            continue
        if item.lower() == "sp500":
            t, n = fetch_sp500(cfg)
            tickers += t
            names.update(n)
            continue
        candidates = [Path(item).expanduser(), cfg.resolve(item), cfg.resolve(Path("watchlists") / f"{item}.txt")]
        path = next((p for p in candidates if p.is_file()), None)
        if path is None:
            raise FileNotFoundError(f"Univers introuvable : '{item}' (ni fichier, ni watchlist, ni 'sp500')")
        tickers += parse_ticker_file(path)
    seen: set[str] = set()
    unique = [t for t in tickers if not (t in seen or seen.add(t))]
    return unique, names
