"""Travas conservadoras tiradas do estudo de padrões por mercado (23/12/2026).

Fonte: research/base_agente/PADROES_POR_MERCADO.md (branch claude/project-thread-kebcjj).
Tudo aqui só APERTA o agente: aumenta o custo assumido ou bloqueia um sinal. Não muda
`config/limits.json` nem os parâmetros da estratégia em papel.

As listas são uma foto do volume de 30 dias em 23/12/2026. Moeda fora delas é tratada
como pequena, a classe mais cara.
"""
from __future__ import annotations

import pandas as pd

from .. import indicators
from ..backtest import kind_of

GRANDES = frozenset({"BTCUSDT", "ETHUSDT", "SOLUSDT", "XRPUSDT", "BNBUSDT"})
MEDIAS = frozenset({"ADAUSDT", "AVAXUSDT", "LINKUSDT", "LTCUSDT", "TRXUSDT"})
_SLIPPAGE_PCT = {"grande": 0.05, "media": 0.15, "pequena": 0.50, "meme": 0.50}
STOP_MINIMO_ATR = 1.5
_ATR_N = 14
_REGIME_DIAS = 50
_DIAS_MINIMOS = 31          # recém-listada: dias 2 a 30
_JANELA_RETORNO = (60, 30)  # desvio dos retornos: 60 candles, mínimo de 30


def classe(simbolo: str) -> str:
    if kind_of(simbolo) == "meme":
        return "meme"
    if simbolo in GRANDES:
        return "grande"
    return "media" if simbolo in MEDIAS else "pequena"


def slippage_pct(simbolo: str) -> float:
    """Slippage mínimo assumido por lado. O gate usa o maior entre este e o dos limites."""
    return _SLIPPAGE_PCT[classe(simbolo)]


def atr(df: pd.DataFrame) -> float | None:
    if len(df) <= _ATR_N:
        return None
    valor = indicators.atr(df, _ATR_N).iloc[-1]
    return float(valor) if pd.notna(valor) and valor > 0 else None


def bloqueio(simbolo: str, stop: float, df: pd.DataFrame, btc: pd.DataFrame | None) -> str | None:
    """Motivo para não comprar no último candle de `df`, ou None. Na dúvida, bloqueia."""
    if len(df) < _DIAS_MINIMOS:
        return "moeda com menos de 30 dias de histórico (recém-listada)"
    faixa = atr(df)
    if faixa is None:
        return "sem ATR para conferir a distância do stop"
    if df["close"].iloc[-1] - stop < STOP_MINIMO_ATR * faixa:
        return "stop a menos de 1,5 ATR: o ruído normal do preço o atingiria"
    if classe(simbolo) == "grande":
        return None

    if not _btc_em_alta(btc, df["ts"].iloc[-1]):
        return "fora das grandes, só há compra com o Bitcoin acima da média de 50 dias"

    retornos = df["close"].pct_change()
    ultimo = retornos.iloc[-1]
    janela, minimo = _JANELA_RETORNO
    desvio = retornos.shift(1).rolling(janela, min_periods=minimo).std().iloc[-1]
    if pd.notna(desvio) and ultimo < -2 * desvio:
        return "queda forte no último candle: fora das grandes não costuma voltar"
    media_volume = df["volume"].shift(1).rolling(20).mean().iloc[-1]
    if ultimo < 0 and pd.notna(media_volume) and df["volume"].iloc[-1] >= 3 * media_volume:
        return "pico de volume em candle de queda"
    return None


def _btc_em_alta(btc: pd.DataFrame | None, ts) -> bool:
    if btc is None or btc.empty:
        return False
    valor = indicators.daily_regime(btc, _REGIME_DIAS).asof(ts)
    return bool(pd.notna(valor) and valor)
