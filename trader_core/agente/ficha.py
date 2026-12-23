"""Ficha de um ativo: preço, custos, R:R, estimativa de acerto e avisos. Função pura.

Não toca rede nem disco. Custos e R:R vêm de `risk` (não há fórmula copiada aqui).
"""
from __future__ import annotations

from .. import backtest, risk
from ..limits import Limits
from . import prudencia
from .tipos import Cotacao, EntradaEstrategia, Ficha, Sinal


def montar(simbolo: str, cotacao: Cotacao, sinal: Sinal | None,
           entrada_reg: EntradaEstrategia | None, limits: Limits) -> Ficha:
    tipo = backtest.kind_of(simbolo)
    entrada = cotacao.ask
    slip = prudencia.slippage_pct(simbolo)
    custo = 2 * (limits.fees["taker_pct"] + max(limits.assumed_slippage_pct[tipo], slip))

    stop = alvo = risco = ganho = rr = None
    if sinal is not None:
        stop, alvo = sinal.stop, sinal.alvo
        risco = risk.risk_per_unit(limits, entrada, stop, tipo, slip)
        ganho = risk.reward_per_unit(limits, entrada, alvo, tipo, slip)
        rr = ganho / risco if risco > 0 else None

    p = entrada_reg.evidencia.taxa_acerto if entrada_reg is not None else None
    ev = p * rr - (1 - p) if p is not None and rr is not None else None

    avisos: list[str] = []
    if prudencia.classe(simbolo) != "grande":
        avisos.append("fora das grandes: custo maior assumido, e com R$ 500 a ordem pode ficar "
                      f"abaixo do mínimo de {limits.min_order_usdt:g} USDT")
    if cotacao.spread_pct > limits.max_spread_pct:
        avisos.append(f"spread {cotacao.spread_pct:.2f}% acima do limite de {limits.max_spread_pct}%")
    if cotacao.volume_24h_usd < limits.min_volume_24h_usd[tipo]:
        avisos.append(f"volume 24h de US$ {cotacao.volume_24h_usd:,.0f} abaixo do mínimo "
                      f"de US$ {limits.min_volume_24h_usd[tipo]:,.0f} para {tipo}")
    if sinal is not None:
        if not sinal.executavel:
            motivo = sinal.motivo_nao_executavel or "motivo não informado"
            avisos.append(f"sinal não executável: {motivo}")
        if entrada <= stop:
            avisos.append("preço atual já está abaixo do stop")
        elif entrada >= alvo:
            avisos.append("preço atual já está acima do alvo")
        if p is None:
            avisos.append("sem estimativa de acerto para esta estratégia")

    return Ficha(simbolo=simbolo, tipo=tipo, cotacao=cotacao, sinal=sinal, entrada=entrada,
                 stop=stop, alvo=alvo, risco_unit=risco, ganho_unit=ganho,
                 custo_ida_volta_pct=custo, rr_liquido=rr, p_acerto=p, ev_r=ev,
                 avisos=tuple(avisos))
