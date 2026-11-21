"""Weekly indicators: MA30 and slope, Mansfield RS, base breakouts with volume, stop.

Every column at row t only uses rows <= t (rolling windows and shifts only), so
truncating the input after t never changes the value at t.
"""
from __future__ import annotations

import numpy as np
import pandas as pd


def sma(s: pd.Series, n: int) -> pd.Series:
    return s.rolling(n, min_periods=n).mean()


def ma_slope_pct(ma: pd.Series, lookback: int) -> pd.Series:
    """Average weekly % change of the MA over `lookback` weeks."""
    return (ma / ma.shift(lookback) - 1.0) / lookback * 100.0


def classify_slope(slope: pd.Series, flat_threshold: float) -> pd.Series:
    """+1 rising, -1 falling, 0 flat, NaN when unknown."""
    out = pd.Series(np.where(slope > flat_threshold, 1.0, np.where(slope < -flat_threshold, -1.0, 0.0)),
                    index=slope.index)
    return out.where(slope.notna())


def mansfield_rs(close: pd.Series, bench_close: pd.Series, n: int) -> tuple[pd.Series, pd.Series]:
    """RS = close / benchmark ; MRS = (RS / SMA_n(RS) - 1) * 100."""
    rs = close / bench_close
    mrs = (rs / sma(rs, n) - 1.0) * 100.0
    return rs, mrs


def _events_since(event: pd.Series) -> tuple[pd.Series, np.ndarray]:
    """Weeks since the last True in `event` (0 on the event week) and the position of that event."""
    pos = np.arange(len(event), dtype=float)
    last = pd.Series(np.where(event.to_numpy(dtype=bool), pos, np.nan), index=event.index).ffill()
    return last.rsub(pos).rename(None), last.to_numpy()


def compute_indicators(weekly: pd.DataFrame, bench_close: pd.Series | None, ind: dict) -> pd.DataFrame:
    """Return `weekly` with indicator columns added.

    weekly: closed weekly bars (Open, High, Low, Close, Volume), sorted ascending.
    bench_close: benchmark weekly close aligned on the same index (may contain NaN).
    """
    df = weekly.copy()
    close, high, low = df["Close"], df["High"], df["Low"]

    # --- moving averages and slope
    df["ma"] = sma(close, int(ind["ma_weeks"]))
    df["ma_short"] = sma(close, int(ind["ma_short_weeks"]))
    df["slope"] = ma_slope_pct(df["ma"], int(ind["slope_lookback"]))
    df["slope_dir"] = classify_slope(df["slope"], float(ind["flat_threshold"]))
    df["dist_pct"] = (close / df["ma"] - 1.0) * 100.0
    df["above"] = (close > df["ma"]).where(df["ma"].notna())

    # --- Mansfield relative strength
    if bench_close is not None:
        df["bench"] = bench_close.reindex(df.index)
        df["rs"], df["mrs"] = mansfield_rs(close, df["bench"], int(ind["mansfield_weeks"]))
    else:
        df["bench"] = np.nan
        df["rs"] = np.nan
        df["mrs"] = np.nan
    lb = int(ind["mrs_slope_lookback"])
    df["mrs_slope"] = df["mrs"] - df["mrs"].shift(lb)
    df["mrs_dir"] = np.sign(df["mrs_slope"]).where(df["mrs_slope"].notna())
    prev = df["mrs"].shift(1)
    cross = np.where((prev <= 0) & (df["mrs"] > 0), 1, np.where((prev >= 0) & (df["mrs"] < 0), -1, 0))
    df["mrs_cross"] = pd.Series(cross, index=df.index).where(df["mrs"].notna() & prev.notna(), 0).astype(int)

    # --- volume (0 is treated as "not reported")
    vol = df["Volume"].where(df["Volume"] > 0)
    nv = int(ind["volume_avg_weeks"])
    df["vol_avg"] = vol.shift(1).rolling(nv, min_periods=nv).mean()
    df["vol_ratio"] = vol / df["vol_avg"]

    # --- base and breakouts (resistance excludes the tested week)
    nb = int(ind["base_lookback"])
    df["base_high"] = high.shift(1).rolling(nb, min_periods=nb).max()
    df["base_low"] = low.shift(1).rolling(nb, min_periods=nb).min()
    above_base = (close > df["base_high"]) & df["base_high"].notna()
    below_base = (close < df["base_low"]) & df["base_low"].notna()
    # an event is the first week closing beyond the base, not every follow-through week
    df["breakout_up"] = above_base & ~above_base.shift(1, fill_value=False)
    df["breakout_down"] = below_base & ~below_base.shift(1, fill_value=False)

    mult = float(ind["breakout_volume_mult"])
    # True / False / NaN (not evaluable) on breakout weeks
    vol_ok = pd.Series(np.where(df["vol_ratio"] >= mult, 1.0, 0.0), index=df.index).where(df["vol_ratio"].notna())
    df["breakout_vol_ok"] = vol_ok.where(df["breakout_up"])

    df["weeks_since_up"], last_up = _events_since(df["breakout_up"])
    df["weeks_since_down"], last_down = _events_since(df["breakout_down"])
    ratio = df["vol_ratio"].to_numpy()
    okv = vol_ok.to_numpy()
    lu = np.where(np.isnan(last_up), 0, last_up).astype(int)
    df["last_up_vol_ratio"] = np.where(np.isnan(last_up), np.nan, ratio[lu])
    df["last_up_vol_ok"] = np.where(np.isnan(last_up), np.nan, okv[lu])
    df["last_up_level"] = np.where(np.isnan(last_up), np.nan, df["base_high"].to_numpy()[lu])
    fresh = int(ind["fresh_breakout_weeks"])
    df["fresh_up"] = df["weeks_since_up"] <= fresh
    df["fresh_down"] = df["weeks_since_down"] <= fresh

    # --- indicative stop: lowest low of the last N weeks (including the current one)
    ns = int(ind["stop_lookback"])
    df["stop"] = low.rolling(ns, min_periods=ns).min()
    return df


def slope_distribution(slope: pd.Series) -> pd.DataFrame:
    """Quantiles of |slope| and signed slope, used by --diagnose."""
    s = slope.dropna()
    qs = [0.05, 0.10, 0.25, 0.50, 0.75, 0.90, 0.95]
    return pd.DataFrame({
        "pente": s.quantile(qs),
        "|pente|": s.abs().quantile(qs),
    })
