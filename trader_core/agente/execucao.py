"""Execução na Binance Spot Demo: propor, executar e acompanhar.

Quem chama informa só o símbolo; preço, quantidade, stop e alvo são sempre recalculados aqui.
O trade é gravado como "enviando" ANTES da ordem, e a corretora é a fonte da verdade para
reconciliar: ids previsíveis (`diario.id_cliente`, com `-s` na saída e `-p` na OCO) permitem
conferir o que já aconteceu antes de repetir qualquer ordem. Saídas não passam pela trava nem pelo
risk gate.
"""
from __future__ import annotations

import dataclasses
import sqlite3
from datetime import datetime, timedelta
from decimal import Decimal
from pathlib import Path

import pandas as pd

from .. import data
from ..broker import ErroCorretora
from ..limits import Limits
from . import diario, ficha, mercado, selecao, trava, varredura
from .tipos import (TAXA_ESTIMADA, Avaliacao, Corretora, Cotacao, EntradaEstrategia, Execucao,
                    Protecao, ResultadoExecucao, Sinal)

Frames = dict[str, dict[str, pd.DataFrame]]

_ESPERA_ENVIO = timedelta(minutes=10)
_MAX_VENDAS = 5              # ordens de saída por trade (vendas parciais)
_RODE = "rode `acompanhar`"


# ---- propor ------------------------------------------------------------------------------

def propor(simbolo: str, *, limits: Limits, con: sqlite3.Connection,
           corretora_ou_cotacao: Corretora | Cotacao, entradas: list[EntradaEstrategia],
           frames: Frames, agora: datetime,
           outras_cotacoes: dict[str, Cotacao] | None = None) -> Avaliacao:
    """Avalia o sinal atual do símbolo nos 4 critérios. Nunca envia ordem.

    O patrimônio usa o preço atual das outras posições abertas. Com corretora, elas são cotadas
    aqui, e uma falha impede a avaliação. Com cotação pronta, vêm em `outras_cotacoes`; a que
    faltar conta pelo preço de entrada.
    """
    simbolo = mercado.validar_simbolo(simbolo)
    do_simbolo = [e for e in entradas if simbolo in e.simbolos]
    sinais = varredura.varrer([dataclasses.replace(e, simbolos=(simbolo,)) for e in do_simbolo],
                              frames, agora)
    cotacao = (corretora_ou_cotacao if isinstance(corretora_ou_cotacao, Cotacao)
               else corretora_ou_cotacao.cotar(simbolo))
    if cotacao.simbolo != simbolo:
        raise ValueError("a cotação é de outro símbolo")

    if not sinais:
        motivos = ["sem sinal no último candle fechado"]
        if not do_simbolo:
            motivos.append("nenhuma estratégia do registro cobre este símbolo")
        elif any(_desatualizado(e, simbolo, frames, agora) for e in do_simbolo):
            motivos.append("dados desatualizados")
        return Avaliacao(ficha=ficha.montar(simbolo, cotacao, None, None, limits),
                         estrategia_id=do_simbolo[0].id if do_simbolo else "",
                         eliminada_no_criterio=1, motivos=tuple(motivos), veredito=None)

    cotacoes = dict(outras_cotacoes or {})
    if not isinstance(corretora_ou_cotacao, Cotacao):
        cotacoes = {s: corretora_ou_cotacao.cotar(s)
                    for s in diario.simbolos_abertos(con) if s != simbolo}
    cotacoes[simbolo] = cotacao
    estado = diario.estado_da_conta(con, agora, {s: c.ultimo for s, c in cotacoes.items()})
    if all(c.fonte == "demo" for c in cotacoes.values()):  # o pico só sobe com preço da demo
        diario.atualizar_pico(con, estado.equity)
    # a melhor vem primeiro; o risk gate só aprova uma por símbolo
    return selecao.selecionar(sinais, {simbolo: cotacao}, entradas, limits, estado, con, agora)[0]


def _desatualizado(entrada: EntradaEstrategia, simbolo: str, frames: Frames,
                   agora: datetime) -> bool:
    """O símbolo (ou o BTC, quando define o regime) não tem o último candle fechado."""
    esperado = (mercado.piso(agora, entrada.intervalo)
                - timedelta(milliseconds=data.interval_ms(entrada.intervalo)))
    precisa = {simbolo} if entrada.composicao == "simples" else {simbolo, "BTCUSDT"}
    por_simbolo = frames.get(entrada.intervalo, {})
    return any(df is None or df.empty or df["ts"].iloc[-1] != esperado
               for df in map(por_simbolo.get, precisa))


# ---- executar ----------------------------------------------------------------------------

def executar_demo(simbolo: str, *, confirmado: bool, limits: Limits, con: sqlite3.Connection,
                  corretora: Corretora, entradas: list[EntradaEstrategia], frames: Frames,
                  agora: datetime, caminho_trava: Path) -> ResultadoExecucao:
    """Compra na demo com proteção OCO, se todas as barreiras passarem.

    `enviado=True` quer dizer que a compra foi, ou pode ter sido, aceita pela corretora;
    `motivos` traz qualquer problema, inclusive quando é preciso rodar `acompanhar`.
    """
    notas: list[str] = []
    seguro: str | None = None   # só vai ao diário depois de validado

    def recusar(*motivos: str, avaliacao: Avaliacao | None = None) -> ResultadoExecucao:
        _evento(con, "RECUSA", {"simbolo": seguro, "motivos": motivos}, agora, notas)
        return ResultadoExecucao(False, (*motivos, *notas), avaliacao, None, None, None)

    # 1 a 3: confirmação, trava e modo
    if confirmado is not True:
        return recusar("falta a confirmação explícita da ordem demo")
    pausa = _pausa(caminho_trava)
    if pausa:
        return recusar(pausa)
    if limits.mode != "demo" or limits.allow_short or limits.allow_leverage or limits.allow_futures:
        return recusar("os limites não são de demo só com compra à vista")

    # 4 a 6: pendências, os 4 critérios e a quantidade
    try:
        seguro = mercado.validar_simbolo(simbolo)
    except Exception:
        return recusar("símbolo inválido: use o formato BTCUSDT")
    avaliacao = None
    try:
        if diario.trades(con, "enviando"):
            return recusar(f"há uma ordem sem confirmação no diário: {_RODE} antes")
        avaliacao = propor(seguro, limits=limits, con=con, corretora_ou_cotacao=corretora,
                           entradas=entradas, frames=frames, agora=agora)
        motivos = _reprovacao(avaliacao, agora)
        if motivos:
            return recusar(*motivos, avaliacao=avaliacao)
        f, sinal, sizing = avaliacao.ficha, avaliacao.ficha.sinal, avaliacao.veredito.sizing
        qtd = corretora.arredondar_qtd(seguro, sizing.qty)
        if not 0 < qtd <= sizing.qty:
            return recusar("quantidade arredondada inválida para o tamanho aprovado",
                           avaliacao=avaliacao)
        # pelo stop também: senão a corretora aceitaria a compra e recusaria a proteção
        minimo = corretora.notional_minimo(seguro)
        if not (qtd * f.entrada >= max(limits.min_order_usdt, minimo) and qtd * sinal.stop >= minimo):
            return recusar("ordem abaixo do valor mínimo da corretora", avaliacao=avaliacao)
        proposta_id = _id_da_proposta(con, sinal)
        id_cliente = diario.id_cliente(con, proposta_id)
        pausa = _pausa(caminho_trava)  # antes de gravar: a pausa não gasta o sinal
        if pausa:
            return recusar(pausa, avaliacao=avaliacao)
    except Exception as e:
        return recusar(f"não consegui avaliar a ordem: {_frase(e)}", avaliacao=avaliacao)

    # 7: grava antes de enviar
    try:
        trade_id = diario.abrir_trade(con, proposta_id, sinal, qtd, qtd * f.risco_unit,
                                      id_cliente, agora)
    except sqlite3.IntegrityError:
        return recusar("este sinal já foi operado", avaliacao=avaliacao)
    except Exception as e:
        return recusar(f"não consegui gravar o trade no diário: {_frase(e)}", avaliacao=avaliacao)

    def resultado(enviado: bool, entrada: Execucao | None = None,
                  protecao: Protecao | None = None) -> ResultadoExecucao:
        return ResultadoExecucao(enviado, tuple(notas), avaliacao, trade_id, entrada, protecao)

    pausa = _pausa(caminho_trava)  # última barreira antes da ordem
    if pausa:
        try:
            diario.cancelar_trade(con, trade_id, "pausado antes do envio")
        except Exception as e:  # fica "enviando": o `acompanhar` cancela depois
            notas.append(f"não consegui cancelar o trade no diário: {_frase(e)}")
        return recusar(pausa, avaliacao=avaliacao)

    # 8 a 10: compra, proteção e confirmação
    _evento(con, "ENVIO", {"trade_id": trade_id, "simbolo": seguro, "qtd": qtd,
                           "id_cliente": id_cliente}, agora, notas)
    entrada = None
    try:
        entrada, enviado = _comprar(con, corretora, trade_id, seguro, qtd, id_cliente, agora, notas)
        if entrada is None:
            return resultado(enviado)
        protecao = _proteger(con, corretora, _trade(con, trade_id), entrada, frames, agora, notas)
        return resultado(True, entrada, protecao)
    except Exception as e:
        _evento(con, "FALHA_EXECUCAO", {"trade_id": trade_id, "erro": _frase(e)}, agora, notas)
        notas.append(f"{seguro}: falha depois de gravar o trade, {_RODE}: {_frase(e)}")
        return resultado(True, entrada)


def _pausa(caminho_trava: Path) -> str | None:
    """Motivo da pausa; None se pode operar. Qualquer dúvida = pausado."""
    try:
        parado, porque = trava.pausado(caminho_trava)
    except Exception as e:
        return f"não consegui ler a trava, tratado como pausado ({type(e).__name__})"
    return (porque or "agente pausado") if parado else None


def _reprovacao(av: Avaliacao, agora: datetime) -> tuple[str, ...]:
    """Motivos para não comprar; vazio se a proposta vale para este instante."""
    if av.eliminada_no_criterio is not None:
        return av.motivos or ("proposta eliminada",)
    f, s = av.ficha, av.ficha.sinal
    if av.veredito is None or not av.veredito.passed or av.veredito.sizing is None or s is None:
        return ("proposta sem aprovação do risk gate",)
    motivos = []
    if f.cotacao.fonte != "demo":
        motivos.append("a cotação não é da demo")
    if s.lado != "long" or not s.executavel:
        motivos.append("sinal não executável: só compra")
    if not agora <= s.valido_ate:
        motivos.append("sinal vencido")
    if not s.stop < f.entrada < s.alvo:
        motivos.append("preço atual já passou do stop ou do alvo")
    return tuple(motivos)


def _id_da_proposta(con: sqlite3.Connection, sinal: Sinal) -> int:
    return con.execute(
        "SELECT id FROM propostas WHERE estrategia_id = ? AND simbolo = ? AND candle_ts = ? "
        "ORDER BY id DESC LIMIT 1",
        (sinal.estrategia_id, sinal.simbolo, sinal.candle_ts.isoformat())).fetchone()["id"]


def _comprar(con: sqlite3.Connection, corretora: Corretora, trade_id: int, simbolo: str, qtd: float,
             id_cliente: str, agora: datetime, notas: list[str]) -> tuple[Execucao | None, bool]:
    """(execução ou None, se a ordem pode ter chegado à corretora)."""
    try:
        return corretora.comprar_mercado(simbolo, qtd, id_cliente), True
    except Exception as e:
        erro = e
    notas.append(f"{simbolo}: a compra falhou: {_frase(erro)}")
    _evento(con, "FALHA_COMPRA", {"trade_id": trade_id, "erro": _frase(erro)}, agora, notas)
    # Id repetido é ordem antiga (diário recriado, por exemplo): não é deste trade.
    if _tipo(erro) != "IdRepetido":
        try:
            achada = corretora.buscar_por_id_cliente(simbolo, id_cliente)
        except Exception as e:
            notas.append(f"não consegui conferir a compra na corretora ({_frase(e)}): {_RODE}")
            return None, True
        if achada is not None:
            notas.append(f"{simbolo}: a compra foi encontrada na corretora")
            return achada, True
        if getattr(erro, "incerto", False):
            notas.append(f"a ordem ainda pode ter chegado à corretora: {_RODE}")
            return None, True
    diario.cancelar_trade(con, trade_id, "compra não executada")
    return None, False


# ---- proteção e saída (comuns a executar e acompanhar) -------------------------------------

def _proteger(con: sqlite3.Connection, corretora: Corretora, trade: sqlite3.Row, entrada: Execucao,
              frames: Frames, agora: datetime, notas: list[str]) -> Protecao | None:
    """Envia a OCO e confirma a entrada; sem OCO, vende a mercado."""
    simbolo = trade["simbolo"]
    try:
        qtd = corretora.arredondar_qtd(simbolo, entrada.qtd_liquida)
        if not qtd > 0:
            raise ErroCorretora("QuantidadeInvalida", "quantidade menor que o passo do par")
        protecao = corretora.proteger_oco(simbolo, qtd, trade["stop"], trade["alvo"],
                                          f"{trade['id_cliente']}-p")
    except Exception as e:
        notas.append(f"{simbolo}: a proteção (OCO) falhou: {_frase(e)}")
        _evento(con, "FALHA_PROTECAO", {"trade_id": trade["id"], "erro": _frase(e)}, agora, notas)
        _confirmar(con, trade, entrada, None, agora, notas)
        _sair_sem_protecao(con, corretora, _trade(con, trade["id"]), frames, agora, notas)
        return None
    # antes de confirmar: se o diário falhar a seguir, o id da OCO não se perde
    _evento(con, "COMPRA_PROTEGIDA", {"trade_id": trade["id"], "id_lista": protecao.id_lista},
            agora, notas)
    _confirmar(con, trade, entrada, protecao.id_lista, agora, notas)
    return protecao


def _confirmar(con: sqlite3.Connection, trade: sqlite3.Row, entrada: Execucao,
               id_protecao: str | None, agora: datetime, notas: list[str]) -> None:
    diario.confirmar_entrada(con, trade["id"], entrada, id_protecao)
    _avisar_taxa(con, trade, entrada, agora, notas)


def _avisar_taxa(con: sqlite3.Connection, trade: sqlite3.Row, ex: Execucao, agora: datetime,
                 notas: list[str]) -> None:
    if ex.estado == TAXA_ESTIMADA:
        _evento(con, "TAXA_ESTIMADA", {"trade_id": trade["id"], "lado": ex.lado,
                                       "taxa_usdt": ex.taxa_usdt}, agora, notas)
        notas.append(f"{trade['simbolo']}: a corretora não informou a taxa da {ex.lado}; "
                     "estimada em 0,1%")


def _sair_sem_protecao(con: sqlite3.Connection, corretora: Corretora, trade: sqlite3.Row,
                       frames: Frames, agora: datetime, notas: list[str]) -> None:
    """Resolve um trade "aberto" sem `id_protecao`: recupera a OCO viva ou vende.

    Sempre confere a corretora antes de vender, mesmo se a OCO foi recusada em definitivo: a
    recusa pode ser por já existir uma. Falha vira evento, e o trade segue aberto.
    """
    try:
        em_andamento, id_lista, pernas = _oco_na_corretora(corretora, trade)
        if id_lista is not None:
            diario.gravar_protecao(con, trade["id"], id_lista)
            _avisar_recuperada(con, trade, id_lista, agora, notas)
            return
        if em_andamento:
            _evento(con, "PROTECAO_SEM_ID", {"trade_id": trade["id"]}, agora, notas)
            notas.append(f"{trade['simbolo']}: a proteção está ativa na corretora, mas sem id no "
                         f"diário; nada foi vendido, {_RODE} de novo depois")
            return
        motivo = pernas[0][0] if pernas else "sem proteção"
        _vender_e_fechar(con, corretora, trade, [ex for _, ex in pernas], motivo, frames, agora, notas)
    except Exception as e:
        _sem_protecao(con, trade, e, agora, notas)


def _avisar_recuperada(con: sqlite3.Connection, trade: sqlite3.Row, id_lista: str, agora: datetime,
                       notas: list[str]) -> None:
    _evento(con, "PROTECAO_RECUPERADA", {"trade_id": trade["id"], "id_lista": id_lista}, agora, notas)
    notas.append(f"{trade['simbolo']}: proteção recuperada na corretora")


def _sem_protecao(con: sqlite3.Connection, trade: sqlite3.Row, erro: Exception, agora: datetime,
                  notas: list[str]) -> None:
    _evento(con, "SEM_PROTECAO", {"trade_id": trade["id"], "erro": _frase(erro)}, agora, notas)
    notas.append(f"{trade['simbolo']}: POSIÇÃO ABERTA SEM PROTEÇÃO, a venda não foi concluída "
                 f"({_frase(erro)}): {_RODE}")


def _oco_na_corretora(corretora: Corretora, trade: sqlite3.Row
                      ) -> tuple[bool, str | None, list[tuple[str, Execucao]]]:
    """(OCO em andamento, id da lista se achou, pernas executadas).

    Serve quando a OCO pode existir sem o diário ter o id: vender aí seria vender em dobro. Não
    achar a lista não basta, porque a consulta pode ter falhado: as pernas são conferidas pelos
    ids que `CorretoraDemo` dá a elas.
    """
    id_lista = corretora.buscar_protecao(trade["simbolo"], f"{trade['id_cliente']}-p")
    if id_lista is not None:
        return True, id_lista, []
    pernas = []
    for perna in ("stop", "alvo"):
        try:
            ex = corretora.buscar_por_id_cliente(trade["simbolo"], f"{trade['id_cliente']}-p-{perna}")
        except Exception as e:
            if _tipo(e) == "OrdemEmAndamento":
                return True, None, []
            raise
        if ex is not None:
            pernas.append((perna, ex))
    return False, None, pernas


def _vender_e_fechar(con: sqlite3.Connection, corretora: Corretora, trade: sqlite3.Row,
                     ja_vendido: list[Execucao], motivo: str, frames: Frames, agora: datetime,
                     notas: list[str]) -> None:
    """Vende a mercado o que falta e fecha o trade.

    Repetir é seguro: cada venda tem id previsível e é procurada antes de ser enviada.
    """
    simbolo, vendas = trade["simbolo"], list(ja_vendido)
    for n in range(1, _MAX_VENDAS + 1):
        falta = _falta_vender(corretora, trade, vendas)
        if not falta > 0:
            break
        id_venda = f"{trade['id_cliente']}-s" + (str(n) if n > 1 else "")
        venda = corretora.buscar_por_id_cliente(simbolo, id_venda)
        if venda is None:
            if vendas and falta * corretora.cotar(simbolo).bid < corretora.notional_minimo(simbolo):
                _evento(con, "RESTO_NAO_VENDIDO", {"trade_id": trade["id"], "qtd": falta}, agora, notas)
                notas.append(f"{simbolo}: sobrou {falta} abaixo do valor mínimo de venda")
                break
            try:
                venda = corretora.vender_mercado(simbolo, falta, id_venda)
            except Exception as e:
                if _tipo(e) != "IdRepetido":
                    raise
                # a primeira consulta pode ter vindo atrasada: se executou, é esta a venda
                venda = corretora.buscar_por_id_cliente(simbolo, id_venda)
                if venda is None:
                    continue  # encerrou sem executar: usa o próximo id
        vendas.append(venda)
    else:
        if _falta_vender(corretora, trade, vendas) > 0:
            raise ErroCorretora("VendaIncompleta", "a venda não foi concluída nas tentativas permitidas")
    if not vendas:
        raise ErroCorretora("QuantidadeInvalida", "quantidade menor que o passo do par")
    _fechar(con, trade, _juntar(vendas), motivo, frames, agora, notas)


def _falta_vender(corretora: Corretora, trade: sqlite3.Row, vendas: list[Execucao]) -> float:
    falta = Decimal(str(trade["qtd_liquida"])) - sum(Decimal(str(v.qtd)) for v in vendas)
    return corretora.arredondar_qtd(trade["simbolo"], float(falta)) if falta > 0 else 0.0


def _juntar(vendas: list[Execucao]) -> Execucao:
    """Várias vendas viram uma: soma de quantidades e taxas, preço médio ponderado."""
    if len(vendas) == 1:
        return vendas[0]
    qtd = sum(v.qtd for v in vendas)
    return dataclasses.replace(
        vendas[-1], qtd=qtd, qtd_liquida=sum(v.qtd_liquida for v in vendas),
        preco_medio=sum(v.qtd * v.preco_medio for v in vendas) / qtd,
        taxa_usdt=sum(v.taxa_usdt for v in vendas), em=max(v.em for v in vendas),
        estado=next((v.estado for v in vendas if v.estado == TAXA_ESTIMADA), vendas[-1].estado))


def _fechar(con: sqlite3.Connection, trade: sqlite3.Row, saida: Execucao, motivo: str,
            frames: Frames, agora: datetime, notas: list[str]) -> None:
    try:
        mfe, mae = _excursoes(trade, saida, frames)
    except Exception as e:  # estatística não pode impedir o registro da saída
        mfe = mae = None
        notas.append(f"{trade['simbolo']}: MFE/MAE não calculados ({type(e).__name__})")
    diario.fechar_trade(con, trade["id"], saida, motivo, mfe, mae)
    _avisar_taxa(con, trade, saida, agora, notas)
    pnl = _trade(con, trade["id"])["pnl"]
    _evento(con, "SAIDA", {"trade_id": trade["id"], "motivo": motivo, "pnl": pnl}, agora, notas)
    notas.append(f"{trade['simbolo']}: fechado por {motivo}, resultado de {pnl:.2f} USDT")


# ---- acompanhar --------------------------------------------------------------------------

def acompanhar(*, con: sqlite3.Connection, corretora: Corretora, frames: Frames,
               agora: datetime) -> list[str]:
    """Reconcilia o diário com a corretora e fecha posições. Devolve frases do que fez.

    Só cuida de saídas: não consulta a trava nem o risk gate.
    """
    notas: list[str] = []
    abertos = diario.trades(con, "aberto")  # antes: os confirmados agora já saem protegidos
    for trade in diario.trades(con, "enviando"):
        _isolar(_reconciliar_envio, con, corretora, trade, frames, agora, notas)
    for trade in abertos:
        _isolar(_acompanhar_aberto, con, corretora, trade, frames, agora, notas)
    if notas:
        _atualizar_pico(con, corretora, agora, notas)
    return notas


def _isolar(passo, con, corretora, trade, frames, agora, notas) -> None:
    """Um trade com erro não impede os outros."""
    try:
        passo(con, corretora, trade, frames, agora, notas)
    except Exception as e:
        _evento(con, "FALHA_ACOMPANHAR", {"trade_id": trade["id"], "erro": _frase(e)}, agora, notas)
        notas.append(f"{trade['simbolo']}: não consegui acompanhar o trade {trade['id']}: {_frase(e)}")


def _reconciliar_envio(con, corretora, trade, frames, agora, notas) -> None:
    simbolo = trade["simbolo"]
    entrada = corretora.buscar_por_id_cliente(simbolo, trade["id_cliente"])
    if entrada is None:
        if agora - datetime.fromisoformat(trade["aberto_em"]) > _ESPERA_ENVIO:
            diario.cancelar_trade(con, trade["id"], "ordem não encontrada na corretora")
            _evento(con, "CANCELADO", {"trade_id": trade["id"]}, agora, notas)
            notas.append(f"{simbolo}: a ordem não existe na corretora, trade cancelado")
        else:
            notas.append(f"{simbolo}: ordem ainda sem confirmação, aguardando")
        return
    notas.append(f"{simbolo}: compra encontrada na corretora")
    em_andamento, id_lista, pernas = _oco_na_corretora(corretora, trade)
    if id_lista is not None:  # caiu entre a OCO e a gravação no diário
        _confirmar(con, trade, entrada, id_lista, agora, notas)
        _avisar_recuperada(con, trade, id_lista, agora, notas)
    elif em_andamento or pernas:
        _confirmar(con, trade, entrada, None, agora, notas)
        _sair_sem_protecao(con, corretora, _trade(con, trade["id"]), frames, agora, notas)
    elif _proteger(con, corretora, trade, entrada, frames, agora, notas) is not None:
        notas.append(f"{simbolo}: posição protegida por stop e alvo")


def _acompanhar_aberto(con, corretora, trade, frames, agora, notas) -> None:
    simbolo, id_lista = trade["simbolo"], trade["id_protecao"]
    if id_lista is None:
        # Não tenta outra OCO: recupera a que estiver viva na corretora ou vende.
        _sair_sem_protecao(con, corretora, trade, frames, agora, notas)
        return

    venceu = _barras(trade, frames) >= (trade["max_barras"] or float("inf"))
    estado, saida = corretora.consultar_protecao(simbolo, id_lista)
    if estado == "aberta":
        if not venceu:
            sem_candles = trade["max_barras"] and _candles_do_trade(trade, frames) is None
            notas.append(f"{simbolo}: posição aberta e protegida" + (
                "; não consegui avaliar a saída por tempo (sem candles)" if sem_candles else ""))
            return
        erro = None
        try:
            corretora.cancelar_protecao(simbolo, id_lista)
        except Exception as e:
            erro = e
        # o stop ou o alvo podem ter executado neste meio-tempo: confere antes de vender
        estado, saida = corretora.consultar_protecao(simbolo, id_lista)
        if estado == "aberta":
            raise erro or ErroCorretora("ProtecaoAberta", "a proteção ainda não foi cancelada")

    if estado in ("stop", "alvo") and saida is not None:
        _fechar(con, trade, saida, estado, frames, agora, notas)
    elif estado == "cancelada":
        try:
            _vender_e_fechar(con, corretora, trade, [saida] if saida is not None else [],
                             "tempo" if venceu else "proteção cancelada", frames, agora, notas)
        except Exception as e:
            _sem_protecao(con, trade, e, agora, notas)
    else:
        raise ErroCorretora("RespostaInvalida", "estado da proteção desconhecido")


def _atualizar_pico(con, corretora, agora, notas) -> None:
    precos = {}
    for simbolo in {t["simbolo"] for t in diario.trades(con, "aberto")}:
        try:
            precos[simbolo] = corretora.cotar(simbolo).ultimo
        except Exception as e:  # sem preço, o diário usa o valor de entrada
            notas.append(f"{simbolo}: sem cotação para o patrimônio: {_frase(e)}")
    try:
        diario.atualizar_pico(con, diario.estado_da_conta(con, agora, precos).equity)
    except Exception as e:
        _evento(con, "FALHA_PICO", {"erro": _frase(e)}, agora, notas)
        notas.append(f"não consegui atualizar o pico do patrimônio: {_frase(e)}")


# ---- candles do trade --------------------------------------------------------------------

def _candles_do_trade(trade: sqlite3.Row, frames: Frames) -> pd.DataFrame | None:
    """Candles depois do candle do sinal; o primeiro é o da entrada, como no backtest.

    O diário não guarda o intervalo da estratégia. Havendo mais de um, usa o que tem o candle
    do sinal e o menor número de barras, para nunca antecipar a saída por tempo.
    """
    inicio = datetime.fromisoformat(trade["candle_ts"])
    dfs = [por_simbolo[trade["simbolo"]] for por_simbolo in frames.values()
           if por_simbolo.get(trade["simbolo"]) is not None]
    dfs = [df for df in dfs if not df.empty]
    dfs = [df for df in dfs if (df["ts"] == inicio).any()] or dfs
    return min((df[df["ts"] > inicio] for df in dfs), key=len, default=None)


def _barras(trade: sqlite3.Row, frames: Frames) -> int:
    df = _candles_do_trade(trade, frames)
    return 0 if df is None else len(df)


def _excursoes(trade: sqlite3.Row, saida: Execucao,
               frames: Frames) -> tuple[float | None, float | None]:
    """MFE e MAE em R entre a entrada e a saída; (None, None) sem candles."""
    df = _candles_do_trade(trade, frames)
    if df is None or not trade["risco_planejado"]:
        return None, None
    df = df[df["ts"] <= saida.em]
    if df.empty:
        return None, None
    entrada = trade["entrada_exec"]
    maior = max(entrada, saida.preco_medio, float(df["high"].max()))
    menor = min(entrada, saida.preco_medio, float(df["low"].min()))
    por_r = trade["qtd"] / trade["risco_planejado"]
    return (maior - entrada) * por_r, (menor - entrada) * por_r


# ---- apoio -------------------------------------------------------------------------------

def _trade(con: sqlite3.Connection, trade_id: int) -> sqlite3.Row:
    return next(t for t in diario.trades(con) if t["id"] == trade_id)


def _tipo(e: Exception) -> str:
    return getattr(e, "tipo", type(e).__name__)


def _frase(e: Exception) -> str:
    """Só `ErroCorretora` tem texto seguro; das demais exceções, apenas o nome do tipo."""
    return str(e) if isinstance(e, ErroCorretora) else f"falha inesperada ({type(e).__name__})"


def _evento(con: sqlite3.Connection, tipo: str, detalhe: dict, agora: datetime,
            notas: list[str]) -> None:
    """Grava no diário. Se falhar, avisa em `notas`: nunca interrompe compra, proteção ou saída."""
    try:
        diario.registrar_evento(con, tipo, detalhe, agora)
    except Exception as e:
        notas.append(f"evento {tipo} não gravado no diário ({type(e).__name__})")
