"""Varredura: sinais de cada estratégia no último candle FECHADO. Sem rede e sem gravação."""
from __future__ import annotations

from datetime import datetime, timedelta

import pandas as pd

from .. import data
from ..backtest import kind_of
from . import mercado, prudencia, registro
from .tipos import EntradaEstrategia, Sinal

_BTC = "BTCUSDT"
_MOTIVO_SEM_SHORT = "conta à vista não vende a descoberto"


def varrer(entradas: list[EntradaEstrategia],
           frames_por_intervalo: dict[str, dict[str, pd.DataFrame]],
           agora: datetime) -> list[Sinal]:
    """Sinais do último candle fechado, ordenados por estratégia e símbolo.

    `frames_por_intervalo[intervalo][simbolo]` traz só candles fechados. Símbolo sem dados ou
    desatualizado é ignorado; BTC desatualizado cala a estratégia que depende do regime.
    Entradas aposentadas não geram sinal.
    """
    sinais: list[Sinal] = []
    for entrada in entradas:
        if entrada.status == "aposentada":
            continue
        frames = frames_por_intervalo.get(entrada.intervalo, {})
        passo = timedelta(milliseconds=data.interval_ms(entrada.intervalo))
        esperado = mercado.piso(agora, entrada.intervalo) - passo

        btc = frames.get(_BTC)
        if entrada.composicao != "simples" and not _fresco(btc, esperado):
            continue
        estrategia = registro.construir(entrada, btc)  # o regime é fixado aqui

        for simbolo in entrada.simbolos:
            df = frames.get(simbolo)
            if not _fresco(df, esperado):
                continue
            d = estrategia.prepare(df.reset_index(drop=True).copy())
            s = estrategia.signal(d, len(d) - 1)
            if s is None:
                continue
            candle_ts = d["ts"].iloc[-1].to_pydatetime()
            if s.side not in entrada.lados_executaveis:
                motivo = _MOTIVO_SEM_SHORT
            else:
                motivo = prudencia.bloqueio(simbolo, s.stop, d, btc) or ""
            atr = prudencia.atr(d)
            sinais.append(Sinal(
                estrategia_id=entrada.id, simbolo=simbolo, lado=s.side, tipo=kind_of(simbolo),
                candle_ts=candle_ts, valido_ate=candle_ts + 2 * passo,
                fechamento=float(d["close"].iloc[-1]), stop=s.stop, alvo=s.target,
                max_barras=s.max_bars, nota=s.note, executavel=not motivo,
                motivo_nao_executavel=motivo, atr=atr))
    return sorted(sinais, key=lambda s: (s.estrategia_id, s.simbolo))


def _fresco(df: pd.DataFrame | None, esperado: datetime) -> bool:
    """O último candle do frame é exatamente o último fechado esperado."""
    return df is not None and not df.empty and df["ts"].iloc[-1] == esperado
