"""Seleção de oportunidades: os 4 critérios eliminatórios, em ordem.

1. evidência da estratégia, sinal executável e dentro da validade;
2. valor esperado positivo;
3. sem posição aberta no símbolo e sinal ainda não operado;
4. risk gate, contra uma cópia do estado que acumula as propostas já aceitas.

Não toca rede nem envia ordem. A única gravação é a das avaliações no diário.
"""
from __future__ import annotations

import copy
import dataclasses
import sqlite3
from datetime import datetime

from .. import risk
from ..limits import Limits
from . import diario, ficha, prudencia, registro
from .tipos import Avaliacao, Cotacao, EntradaEstrategia, Ficha, Sinal


def selecionar(sinais: list[Sinal], cotacoes: dict[str, Cotacao],
               entradas: list[EntradaEstrategia], limits: Limits, estado: risk.AccountState,
               con: sqlite3.Connection, agora: datetime, maximo: int = 3) -> list[Avaliacao]:
    """Avalia todos os sinais, grava cada avaliação no diário e devolve a lista completa.

    Aprovadas primeiro, em ordem de viabilidade; depois as eliminadas, por critério e símbolo.
    `estado` não é alterado. No máximo `maximo` aprovadas por rodada.
    """
    por_id = {e.id: e for e in entradas}
    eliminadas: list[Avaliacao] = []
    candidatas: list[tuple[Ficha, str]] = []

    for sinal in sinais:
        entrada = por_id.get(sinal.estrategia_id)
        cotacao = cotacoes.get(sinal.simbolo)
        if cotacao is None:
            f = _ficha_sem_cotacao(sinal, entrada, limits, agora)
            criterio, motivos = 1, ("sem cotação",)
        else:
            f = ficha.montar(sinal.simbolo, cotacao, sinal, entrada, limits)
            criterio, motivos = _criterios_1_a_3(sinal, entrada, f, estado, con, agora)
        if criterio is None:
            candidatas.append((f, sinal.estrategia_id))
        else:
            eliminadas.append(Avaliacao(f, sinal.estrategia_id, criterio, motivos, None))

    candidatas.sort(key=lambda c: (-c[0].ev_r, -c[0].rr_liquido, -c[0].cotacao.volume_24h_usd,
                                   c[0].simbolo, c[1]))

    aprovadas: list[Avaliacao] = []
    simulado = copy.deepcopy(estado)
    for f, estrategia_id in candidatas:
        if len(aprovadas) >= maximo:
            motivo = f"limite de {maximo} propostas por rodada"
            eliminadas.append(Avaliacao(f, estrategia_id, 4, (motivo,), None))
            continue
        veredito = risk.check_order(limits, simulado, risk.OrderProposal(
            symbol=f.simbolo, kind=f.tipo, entry=f.entrada, stop=f.stop, target=f.alvo, qty=None,
            spread_pct=f.cotacao.spread_pct, volume_24h_usd=f.cotacao.volume_24h_usd,
            now=agora, side="long", slippage_pct=prudencia.slippage_pct(f.simbolo)))
        if not veredito.passed:
            eliminadas.append(Avaliacao(f, estrategia_id, 4, tuple(veredito.reasons), veredito))
            continue
        aprovadas.append(Avaliacao(f, estrategia_id, None, (), veredito))
        _acumular(simulado, f, veredito.sizing.notional, limits)

    eliminadas.sort(key=lambda a: (a.eliminada_no_criterio, a.ficha.simbolo, a.estrategia_id))
    avaliacoes = aprovadas + eliminadas
    for av in avaliacoes:
        diario.registrar_avaliacao(con, av, agora)
    return avaliacoes


def _criterios_1_a_3(sinal: Sinal, entrada: EntradaEstrategia | None, f: Ficha,
                     estado: risk.AccountState, con: sqlite3.Connection,
                     agora: datetime) -> tuple[int | None, tuple[str, ...]]:
    """(número do 1º critério que reprovou, motivos) ou (None, ()) se passou nos três."""
    motivos: list[str] = []
    if entrada is None:
        motivos.append("estratégia fora do registro")
    else:
        ok, motivo = registro.tem_evidencia(entrada)
        if not ok:
            motivos.append(motivo)
    if not sinal.executavel or sinal.lado != "long":
        motivos.append(sinal.motivo_nao_executavel or "sinal não executável: só compra")
    if agora > sinal.valido_ate:
        motivos.append("sinal vencido")
    if sinal.atr is not None and f.entrada - sinal.stop < prudencia.STOP_MINIMO_ATR * sinal.atr:
        motivos.append("preço atual deixou o stop a menos de 1,5 ATR")
    if motivos:
        return 1, tuple(motivos)

    if f.ev_r is None:
        return 2, ("sem estimativa de acerto",)
    if not f.ev_r > 0:
        return 2, (f"valor esperado de {f.ev_r:.2f}R não é positivo",)

    if any(simbolo == sinal.simbolo for simbolo, _, _ in estado.open_positions):
        return 3, ("já existe posição aberta neste ativo",)
    if diario.ja_operado(con, sinal.estrategia_id, sinal.simbolo, sinal.candle_ts):
        return 3, ("este sinal já foi operado",)
    return None, ()


def _ficha_sem_cotacao(sinal: Sinal, entrada: EntradaEstrategia | None, limits: Limits,
                       agora: datetime) -> Ficha:
    """Ficha sem preço: cotação zerada, fonte "indisponivel" e nenhum número calculado."""
    vazia = Cotacao(simbolo=sinal.simbolo, bid=0.0, ask=0.0, ultimo=0.0, spread_pct=0.0,
                    volume_24h_usd=0.0, fonte="indisponivel", em=agora)
    base = ficha.montar(sinal.simbolo, vazia, None, entrada, limits)
    return dataclasses.replace(base, sinal=sinal, stop=sinal.stop, alvo=sinal.alvo,
                               avisos=("sem cotação",))


def _acumular(estado: risk.AccountState, f: Ficha, notional: float, limits: Limits) -> None:
    """Conta a proposta aceita como já comprada, para as próximas caberem junto com ela."""
    estado.cash -= notional * (1 + limits.fees["taker_pct"] / 100)
    estado.open_positions.append((f.simbolo, f.tipo, notional))
    estado.trades_today += 1
