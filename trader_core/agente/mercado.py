"""Cotação pública e candles com checagem de frescor. Só dados públicos: sem chave, sem conta."""
from __future__ import annotations

import re
from datetime import datetime, timedelta, timezone

import pandas as pd

from trader_core import data
from trader_core.agente.tipos import Cotacao

URL_TICKER = "https://data-api.binance.vision/api/v3/ticker/24hr"
_SIMBOLO = re.compile(r"[A-Z0-9]{2,20}USDT")
_EPOCA = datetime(1970, 1, 1, tzinfo=timezone.utc)


def validar_simbolo(s: str) -> str:
    """Normaliza e aceita só símbolos do tipo BTCUSDT. Qualquer outra coisa é recusada."""
    limpo = s.strip().upper()
    if not _SIMBOLO.fullmatch(limpo):
        raise ValueError("símbolo inválido")
    return limpo


def cotacao_publica(simbolo: str, get_json: data.GetJson, agora: datetime) -> Cotacao:
    """Cotação do ticker de 24h da Binance (endpoint público)."""
    simbolo = validar_simbolo(simbolo)
    r = get_json(URL_TICKER, {"symbol": simbolo})
    bid = float(r["bidPrice"])
    ask = float(r["askPrice"])
    meio = (ask + bid) / 2
    spread_pct = (ask - bid) / meio * 100 if meio else float("inf")
    return Cotacao(
        simbolo=simbolo, bid=bid, ask=ask, ultimo=float(r["lastPrice"]),
        spread_pct=spread_pct, volume_24h_usd=float(r["quoteVolume"]),
        fonte="publica", em=agora,
    )


def piso(agora: datetime, intervalo: str) -> datetime:
    """Início do candle que contém `agora`, alinhado à época UTC."""
    if agora.tzinfo is None:
        raise ValueError("agora precisa ter fuso horário (UTC)")
    passo = timedelta(milliseconds=data.interval_ms(intervalo))
    return _EPOCA + ((agora - _EPOCA) // passo) * passo


def _fresco(df: pd.DataFrame, agora: datetime, intervalo: str) -> bool:
    """Verdadeiro só se o último candle é o último FECHADO esperado."""
    if df.empty:
        return False
    esperado = piso(agora, intervalo) - timedelta(milliseconds=data.interval_ms(intervalo))
    return pd.Timestamp(df["ts"].iloc[-1]) == esperado


def candles(simbolo: str, intervalo: str, desde: datetime, agora: datetime,
            get_json: data.GetJson, sem_rede: bool = False) -> tuple[pd.DataFrame, bool]:
    """Candles do cache (atualizados pela rede, se permitido) e o flag `fresco`.

    Em erro de rede (OSError), usa o cache local e marca o resultado conforme o cache.
    """
    simbolo = validar_simbolo(simbolo)
    caminho = data.cache_path(simbolo, intervalo)
    if sem_rede:
        df = data.load_cache(caminho)
    else:
        try:
            df = data.update(simbolo, intervalo, desde, get_json=get_json)
        except OSError:
            df = data.load_cache(caminho)
    return df, _fresco(df, agora, intervalo)
