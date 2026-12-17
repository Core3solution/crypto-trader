"""Candles sintéticos (passeio aleatório com regimes) para testes e demonstração.

NÃO servem para avaliar estratégia: não têm a estrutura do mercado real.
"""
from __future__ import annotations

from datetime import datetime, timezone

import numpy as np
import pandas as pd


def synthetic_bars(n: int, seed: int = 0, start_price: float = 100.0, freq: str = "1h",
                   vol: float = 0.01) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    regime = np.repeat(rng.choice([-1, 0, 1], size=n // 200 + 1), 200)[:n]
    rets = rng.normal(regime * vol * 0.05, vol, size=n)
    close = start_price * np.exp(np.cumsum(rets))
    open_ = np.concatenate([[start_price], close[:-1]])
    spread = np.abs(rng.normal(0, vol * 0.6, size=n))
    high = np.maximum(open_, close) * (1 + spread)
    low = np.minimum(open_, close) * (1 - spread)
    volume = rng.lognormal(mean=5, sigma=0.6, size=n)
    ts = pd.date_range(datetime(2025, 1, 1, tzinfo=timezone.utc), periods=n, freq=freq)
    return pd.DataFrame({"ts": ts, "open": open_, "high": high, "low": low, "close": close,
                         "volume": volume, "quote_volume": volume * close * 1e4})
