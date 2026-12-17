"""Estratégias iniciais da Fase 1. Parâmetros PADRÃO, não otimizados.

Ajustes só seguindo docs/RISCO_E_MONITORAMENTO.md §3 (30 trades, uma mudança
por vez, validação fora da amostra).
"""
from __future__ import annotations

from dataclasses import dataclass

import pandas as pd

from . import indicators as ind
from .backtest import Signal


@dataclass
class Breakout:
    """Rompimento de máxima de N barras com volume, a favor da tendência.

    Port do setup `level` do trader-entry (fechamento acima do nível) com stop
    por ATR do trader-exit e alvo em múltiplo de R.
    """
    lookback: int = 20      # máxima das N barras anteriores
    trend: int = 200        # filtro: fechamento acima da média de N barras
    atr_n: int = 14
    atr_stop: float = 2.0   # stop = fechamento - K * ATR
    rr: float = 2.0         # alvo = fechamento + rr * (fechamento - stop)
    vol_n: int = 20
    vol_x: float = 1.5      # volume da barra >= X vezes a média
    max_bars: int | None = 48
    name: str = "breakout"

    def prepare(self, df: pd.DataFrame) -> pd.DataFrame:
        df["level"] = ind.prior_high(df, self.lookback)
        df["sma_trend"] = ind.sma(df["close"], self.trend)
        df["atr"] = ind.atr(df, self.atr_n)
        df["vol_avg"] = df["volume"].shift(1).rolling(self.vol_n).mean()
        return df

    def signal(self, df: pd.DataFrame, i: int) -> Signal | None:
        r = df.iloc[i]
        if pd.isna(r["level"]) or pd.isna(r["sma_trend"]) or pd.isna(r["atr"]) or pd.isna(r["vol_avg"]):
            return None
        if r["close"] <= r["level"] or r["close"] <= r["sma_trend"]:
            return None
        if r["volume"] < self.vol_x * r["vol_avg"]:
            return None
        stop = r["close"] - self.atr_stop * r["atr"]
        if stop <= 0:
            return None
        return Signal(stop=float(stop), target=float(r["close"] + self.rr * (r["close"] - stop)),
                      max_bars=self.max_bars, note=f"rompeu {r['level']:.6g}")


@dataclass
class OversoldPullback:
    """Reversão por sobrevenda (RSI baixo) dentro de tendência de alta."""
    trend: int = 200
    rsi_n: int = 14
    rsi_max: float = 30.0
    atr_n: int = 14
    atr_stop: float = 1.5
    rr: float = 2.0
    max_bars: int | None = 24
    name: str = "pullback"

    def prepare(self, df: pd.DataFrame) -> pd.DataFrame:
        df["sma_trend"] = ind.sma(df["close"], self.trend)
        df["rsi"] = ind.rsi(df["close"], self.rsi_n)
        df["atr"] = ind.atr(df, self.atr_n)
        return df

    def signal(self, df: pd.DataFrame, i: int) -> Signal | None:
        r = df.iloc[i]
        if pd.isna(r["sma_trend"]) or pd.isna(r["rsi"]) or pd.isna(r["atr"]):
            return None
        # tendência medida pela média; o pullback pode furar a média por pouco
        if r["sma_trend"] <= df["sma_trend"].iloc[max(0, i - 10)] or r["rsi"] > self.rsi_max:
            return None
        stop = r["close"] - self.atr_stop * r["atr"]
        if stop <= 0:
            return None
        return Signal(stop=float(stop), target=float(r["close"] + self.rr * (r["close"] - stop)),
                      max_bars=self.max_bars, note=f"RSI {r['rsi']:.0f}")


@dataclass
class TrendDonchian:
    """Seguidor de tendência clássico (regras das "tartarugas", sem otimização):
    compra no rompimento da máxima de `entry_n` barras, stop inicial em K x ATR,
    sem alvo fixo; sai quando o fechamento perde a mínima de `exit_n` barras."""
    entry_n: int = 20
    exit_n: int = 10
    atr_n: int = 20
    atr_stop: float = 2.0
    trend: int = 0          # 0 = sem filtro de média próprio
    rr_cap: float = 20.0    # alvo distante só para o risk gate; a saída real é a de tendência
    name: str = "trend"

    def prepare(self, df: pd.DataFrame) -> pd.DataFrame:
        df["level"] = ind.prior_high(df, self.entry_n)
        df["exit_level"] = ind.prior_low(df, self.exit_n)
        df["atr"] = ind.atr(df, self.atr_n)
        df["sma_trend"] = ind.sma(df["close"], self.trend) if self.trend else 0.0
        return df

    def signal(self, df: pd.DataFrame, i: int) -> Signal | None:
        r = df.iloc[i]
        if pd.isna(r["level"]) or pd.isna(r["atr"]) or pd.isna(r["sma_trend"]):
            return None
        if r["close"] <= r["level"] or r["close"] <= r["sma_trend"]:
            return None
        stop = r["close"] - self.atr_stop * r["atr"]
        if stop <= 0:
            return None
        return Signal(stop=float(stop), target=float(r["close"] + self.rr_cap * (r["close"] - stop)),
                      max_bars=None, note=f"rompeu {r['level']:.6g}")

    def exit_signal(self, df: pd.DataFrame, i: int) -> bool:
        lvl = df["exit_level"].iloc[i]
        return bool(pd.notna(lvl) and df["close"].iloc[i] < lvl)


@dataclass
class RegimeFiltered:
    """Só deixa passar sinais da estratégia `inner` quando o regime (ex.: BTC acima da
    média diária) está ligado. O regime vem de `indicators.daily_regime`."""
    inner: object
    regime: pd.Series

    @property
    def name(self) -> str:
        return f"{self.inner.name}+regime"

    def __repr__(self) -> str:
        return f"RegimeFiltered({self.inner!r})"

    def prepare(self, df: pd.DataFrame) -> pd.DataFrame:
        df = self.inner.prepare(df)
        reg = self.regime.rename("regime_ok").rename_axis("ts").reset_index()
        merged = pd.merge_asof(df[["ts"]], reg, on="ts", direction="backward")
        df["regime_ok"] = merged["regime_ok"].fillna(False).astype(bool).to_numpy()
        return df

    def exit_signal(self, df: pd.DataFrame, i: int) -> bool:
        f = getattr(self.inner, "exit_signal", None)
        return bool(f(df, i)) if f else False

    def signal(self, df: pd.DataFrame, i: int) -> Signal | None:
        if not df["regime_ok"].iloc[i]:
            return None
        return self.inner.signal(df, i)


STRATEGIES = {"breakout": Breakout, "pullback": OversoldPullback, "trend": TrendDonchian}
