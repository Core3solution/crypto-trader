"""Comando `revisar`: previsto x realizado a partir do diário.

Só relata números. Nunca sugere mudar parâmetro, limite ou status: ajuste de estratégia
segue docs/RISCO_E_MONITORAMENTO.md (amostra mínima, uma mudança por vez, revisão semanal).
"""
from __future__ import annotations

import json
import sqlite3
from collections import Counter
from dataclasses import dataclass
from datetime import datetime, timezone

from .. import metrics
from ..backtest import _reason_key
from .tipos import EntradaEstrategia

AMOSTRA_MINIMA = 30
PF_MINIMO = 1.3
DD_MAXIMO = 15.0


@dataclass(frozen=True)
class _Trade:
    """Adaptador para `metrics.trade_stats`."""
    pnl: float
    fees: float
    r_multiple: float


def _ordenar(valores: Counter) -> dict:
    return dict(valores.most_common())


def _conclusao(n: int, metricas: dict, drawdown: float) -> str:
    if n < AMOSTRA_MINIMA:
        return "amostra insuficiente, sem conclusão"
    ok = (metricas["expectancy_r"] > 0 and metricas["profit_factor"] >= PF_MINIMO
          and drawdown < DD_MAXIMO)
    return "dentro dos critérios" if ok else "fora dos critérios"


def revisar(con: sqlite3.Connection, entradas: list[EntradaEstrategia],
            desde: datetime | None) -> dict:
    """Compara o previsto (registro/evidência) com o realizado (trades fechados no diário)."""
    if desde is not None and desde.tzinfo is None:
        raise ValueError("data sem fuso horário")

    fechados = []
    for t in con.execute("SELECT * FROM trades WHERE estado = 'fechado' "
                         "ORDER BY fechado_em, simbolo, id"):
        if desde is not None and datetime.fromisoformat(t["fechado_em"]) < desde:
            continue
        fechados.append(t)

    abertos = con.execute("SELECT COUNT(*) FROM trades WHERE estado IN ('aberto', 'enviando')"
                          ).fetchone()[0]

    adaptados = [_Trade(pnl=t["pnl"], fees=t["taxas"], r_multiple=t["r_multiplo"]) for t in fechados]
    metricas = metrics.trade_stats(adaptados)

    conta = con.execute("SELECT capital_usdt FROM conta WHERE id = 1").fetchone()
    capital = conta["capital_usdt"] if conta is not None else 0.0
    curva, acumulado = [], capital
    for t in fechados:
        acumulado += t["pnl"]
        curva.append(acumulado)
    drawdown = metrics.max_drawdown_pct([capital] + curva) if fechados else 0.0
    metricas["drawdown_max_pct"] = drawdown

    deslizes = [(t["entrada_exec"] - t["entrada_planejada"]) / t["entrada_planejada"] * 100
                for t in fechados
                if t["entrada_exec"] is not None and t["entrada_planejada"]]
    slippage = sum(deslizes) / len(deslizes) if deslizes else None

    previstos = {e.id: e.evidencia for e in entradas}
    por_estrategia = {}
    grupos: dict[str, list[_Trade]] = {}
    for t, a in zip(fechados, adaptados):
        grupos.setdefault(t["estrategia_id"], []).append(a)
    for estrategia_id, grupo in grupos.items():
        ev = previstos.get(estrategia_id)
        stats = metrics.trade_stats(grupo)
        por_estrategia[estrategia_id] = {
            "previsto": {"taxa_acerto": ev.taxa_acerto if ev else None,
                         "expectativa_r": ev.expectativa_r if ev else None},
            "realizado": {"trades": stats["trades"], "taxa_acerto": stats["win_rate"],
                          "expectativa_r": stats["expectancy_r"]},
        }

    bloqueios: Counter = Counter()
    consulta = "SELECT motivos_json FROM propostas WHERE resultado != 'aprovada'"
    parametros: tuple = ()
    if desde is not None:
        consulta += " AND em >= ?"
        parametros = (desde.astimezone(timezone.utc).isoformat(),)
    for linha in con.execute(consulta, parametros):
        for motivo in json.loads(linha["motivos_json"]):
            bloqueios[_reason_key(motivo)] += 1

    saidas = Counter(t["motivo_saida"] or "sem motivo" for t in fechados)

    return {
        "trades_fechados": len(fechados),
        "abertos": abertos,
        "amostra_suficiente": len(fechados) >= AMOSTRA_MINIMA,
        "conclusao": _conclusao(len(fechados), metricas, drawdown),
        "metricas": metricas,
        "slippage_medio_pct": slippage,
        "por_estrategia": por_estrategia,
        "bloqueios": _ordenar(bloqueios),
        "saidas": _ordenar(saidas),
    }
