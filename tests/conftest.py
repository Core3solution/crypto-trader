from datetime import datetime, timedelta, timezone
from pathlib import Path

import pandas as pd
import pytest

from trader_core.limits import load_limits

ROOT = Path(__file__).resolve().parents[1]
T0 = datetime(2026, 1, 1, tzinfo=timezone.utc)


@pytest.fixture
def limits():
    return load_limits(ROOT / "config" / "limits.json")


def make_bars(rows, start=T0, step=timedelta(hours=1), quote_volume=1e9):
    """rows: lista de (open, high, low, close[, volume])."""
    recs = []
    for i, r in enumerate(rows):
        o, h, l, c = r[:4]
        v = r[4] if len(r) > 4 else 100.0
        recs.append({"ts": start + i * step, "open": o, "high": h, "low": l, "close": c,
                     "volume": v, "quote_volume": quote_volume})
    df = pd.DataFrame(recs)
    df["ts"] = pd.to_datetime(df["ts"], utc=True)
    return df
