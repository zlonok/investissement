import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from weinstein.config import Config  # noqa: E402


@pytest.fixture
def cfg() -> Config:
    return Config()


def weekly_frame(close, volume=None, start="2015-01-02") -> pd.DataFrame:
    """Synthetic weekly OHLCV frame (W-FRI index) from a close path."""
    close = np.asarray(close, dtype=float)
    idx = pd.date_range(start, periods=len(close), freq="W-FRI")
    prev = np.concatenate([[close[0]], close[:-1]])
    vol = np.full(len(close), 1e6) if volume is None else np.asarray(volume, dtype=float)
    return pd.DataFrame({
        "Open": prev,
        "High": np.maximum(prev, close) * 1.01,
        "Low": np.minimum(prev, close) * 0.99,
        "Close": close,
        "Volume": vol,
    }, index=idx)


def four_stage_path():
    """Close path: base (80w) -> advance (70w) -> top (50w) -> decline (70w) -> base (60w)."""
    t = np.arange(330)
    wiggle = 1 + 0.01 * np.sin(2 * np.pi * t / 8)
    level = np.empty(330)
    level[:80] = 100.0
    level[80:150] = 100.0 * 1.015 ** np.arange(1, 71)
    top = level[149]
    level[150:200] = top
    level[200:270] = top * 0.985 ** np.arange(1, 71)
    level[270:] = level[269]
    return level * wiggle
