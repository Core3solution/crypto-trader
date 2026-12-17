"""Indicadores técnicos. Todos usam só a barra atual e as anteriores (sem olhar o futuro)."""
from __future__ import annotations

import pandas as pd


def true_range(df: pd.DataFrame) -> pd.Series:
    prev = df["close"].shift(1)
    return pd.concat([df["high"] - df["low"], (df["high"] - prev).abs(), (df["low"] - prev).abs()],
                     axis=1).max(axis=1)


def atr(df: pd.DataFrame, n: int = 14) -> pd.Series:
    """ATR por média simples do true range das últimas n barras (a primeira barra não tem TR completo)."""
    tr = true_range(df)
    tr.iloc[0] = float("nan")
    return tr.rolling(n).mean()


def prior_high(df: pd.DataFrame, n: int) -> pd.Series:
    """Máxima das n barras ANTERIORES (não inclui a barra atual)."""
    return df["high"].shift(1).rolling(n).max()


def sma(s: pd.Series, n: int) -> pd.Series:
    return s.rolling(n).mean()


def rsi(close: pd.Series, n: int = 14) -> pd.Series:
    """RSI de Wilder."""
    delta = close.diff()
    gain = delta.clip(lower=0).ewm(alpha=1 / n, adjust=False, min_periods=n).mean()
    loss = (-delta.clip(upper=0)).ewm(alpha=1 / n, adjust=False, min_periods=n).mean()
    rs = gain / loss
    out = 100 - 100 / (1 + rs)
    return out.where(loss != 0, 100.0).where(gain.notna())


def rolling_quote_volume(df: pd.DataFrame, bars: int) -> pd.Series:
    """Volume em USDT das últimas `bars` barras (24 barras de 1h = volume 24h)."""
    return df["quote_volume"].rolling(bars, min_periods=1).sum()


def daily_regime(btc: pd.DataFrame, n_days: int = 50) -> pd.Series:
    """Regime de mercado: True quando o último fechamento DIÁRIO completo do BTC está
    acima da média de `n_days` dias. Indexado pelo momento em que a informação fica
    disponível (00:00 UTC do dia seguinte), para usar com `.asof(ts)` sem olhar o futuro."""
    daily = btc.set_index("ts")["close"].resample("1D").last().dropna()
    up = (daily > daily.rolling(n_days).mean()).astype(bool)
    up.index = up.index + pd.Timedelta(days=1)
    return up


def prior_low(df: pd.DataFrame, n: int) -> pd.Series:
    """Mínima das n barras ANTERIORES (não inclui a barra atual)."""
    return df["low"].shift(1).rolling(n).min()
