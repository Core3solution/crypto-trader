"""Dublês de teste do agente: corretora e `get_json` falsos, sem rede."""
from __future__ import annotations

import copy
import urllib.parse
from datetime import datetime, timezone
from decimal import ROUND_FLOOR, Decimal

from trader_core.agente.tipos import Cotacao, Execucao, Protecao

AGORA = datetime(2026, 12, 22, 0, 5, tzinfo=timezone.utc)
ESTADOS_PROTECAO = ("aberta", "stop", "alvo", "cancelada")


def cotacao(simbolo: str, ultimo: float, *, bid: float | None = None, ask: float | None = None,
            volume_24h_usd: float = 5e8, fonte: str = "demo", em: datetime = AGORA) -> Cotacao:
    """Cotação pronta; sem bid/ask, usa spread de 0,02% em volta de `ultimo`."""
    bid = ultimo * 0.9999 if bid is None else bid
    ask = ultimo * 1.0001 if ask is None else ask
    return Cotacao(simbolo=simbolo, bid=bid, ask=ask, ultimo=ultimo,
                   spread_pct=(ask - bid) / ((ask + bid) / 2) * 100,
                   volume_24h_usd=volume_24h_usd, fonte=fonte, em=em)


class CorretoraFalsa:
    """Implementa o Protocol `Corretora` em memória e registra cada chamada em `chamadas`."""

    def __init__(self, cotacoes: dict[str, Cotacao] | None = None, *,
                 passos: dict[str, float] | None = None, passo_padrao: float = 0.00001,
                 notionais: dict[str, float] | None = None, notional_padrao: float = 5.0,
                 taxa_pct: float = 0.1, agora: datetime = AGORA):
        self.cotacoes = dict(cotacoes or {})
        self.passos = dict(passos or {})
        self.passo_padrao = passo_padrao
        self.notionais = dict(notionais or {})
        self.notional_padrao = notional_padrao
        self.taxa_pct = taxa_pct
        self.agora = agora
        self.chamadas: list[tuple[str, tuple]] = []
        self.ordens: dict[str, Execucao] = {}        # por id_cliente
        self.protecoes: dict[str, Protecao] = {}     # por id_lista
        self.listas: dict[str, str] = {}             # id_cliente da OCO -> id_lista
        self._estados: dict[str, tuple[str, Execucao | None]] = {}
        self._estado_padrao = "aberta"
        self._falhas: dict[str, list] = {}           # método -> [exceção, vezes, depois]
        self._seq = 0

    # --- configuração do teste ---
    def falhar(self, metodo: str, excecao: BaseException | None = None, *,
               vezes: int | None = 1, depois: bool = False) -> None:
        """`vezes=None`: falha sempre. `depois=True`: faz o efeito e só então levanta."""
        if not callable(getattr(self, metodo, None)):
            raise ValueError(f"método desconhecido: {metodo}")
        excecao = excecao or RuntimeError(f"falha injetada em {metodo}")
        self._falhas[metodo] = [excecao, vezes, depois]

    def programar_protecao(self, estado: str, id_lista: str | None = None,
                           execucao: Execucao | None = None) -> None:
        """Sem `id_lista`, vale para toda proteção sem estado próprio."""
        if estado not in ESTADOS_PROTECAO:
            raise ValueError(f"estado desconhecido: {estado}")
        if id_lista is None:
            self._estado_padrao = estado
        else:
            self._estados[id_lista] = (estado, execucao)

    # --- interno ---
    def _chamar(self, metodo: str, args: tuple, efeito):
        self.chamadas.append((metodo, args))
        falha = self._falhas.get(metodo)
        if falha is None:
            return efeito()
        excecao, vezes, depois = falha
        if vezes is not None:
            falha[1] -= 1
            if falha[1] <= 0:
                del self._falhas[metodo]
        if depois:
            efeito()
        raise excecao

    def _proximo(self) -> int:
        self._seq += 1
        return self._seq

    def _execucao(self, simbolo: str, lado: str, qtd: float, preco: float,
                  id_cliente: str) -> Execucao:
        taxa = self.taxa_pct / 100
        return Execucao(
            id_ordem=str(self._proximo()), id_cliente=id_cliente, simbolo=simbolo, lado=lado,
            qtd=qtd, qtd_liquida=qtd * (1 - taxa) if lado == "compra" else qtd,
            preco_medio=preco, taxa_usdt=qtd * preco * taxa, em=self.agora, estado="executada")

    def _ordem(self, simbolo: str, lado: str, qtd: float, id_cliente: str) -> Execucao:
        if id_cliente in self.ordens:
            raise ValueError(f"id_cliente repetido: {id_cliente}")
        c = self._cotacao(simbolo)
        ex = self._execucao(simbolo, lado, qtd, c.ask if lado == "compra" else c.bid, id_cliente)
        self.ordens[id_cliente] = ex
        return ex

    def _cotacao(self, simbolo: str) -> Cotacao:
        if simbolo not in self.cotacoes:
            raise ValueError(f"sem cotação para {simbolo}")
        return self.cotacoes[simbolo]

    # --- Protocol Corretora ---
    def cotar(self, simbolo: str) -> Cotacao:
        return self._chamar("cotar", (simbolo,), lambda: self._cotacao(simbolo))

    def arredondar_qtd(self, simbolo: str, qtd: float) -> float:
        def efeito():
            passo = Decimal(str(self.passos.get(simbolo, self.passo_padrao)))
            n = (Decimal(str(qtd)) / passo).to_integral_value(rounding=ROUND_FLOOR)
            return float(n * passo)
        return self._chamar("arredondar_qtd", (simbolo, qtd), efeito)

    def notional_minimo(self, simbolo: str) -> float:
        return self._chamar("notional_minimo", (simbolo,),
                            lambda: self.notionais.get(simbolo, self.notional_padrao))

    def comprar_mercado(self, simbolo: str, qtd: float, id_cliente: str) -> Execucao:
        return self._chamar("comprar_mercado", (simbolo, qtd, id_cliente),
                            lambda: self._ordem(simbolo, "compra", qtd, id_cliente))

    def proteger_oco(self, simbolo: str, qtd: float, stop: float, alvo: float,
                     id_cliente: str) -> Protecao:
        def efeito():
            p = Protecao(id_lista=f"lista-{self._proximo()}", qtd=qtd, stop=stop, alvo=alvo)
            self.protecoes[p.id_lista] = p
            self.listas[id_cliente] = p.id_lista
            return p
        return self._chamar("proteger_oco", (simbolo, qtd, stop, alvo, id_cliente), efeito)

    def buscar_protecao(self, simbolo: str, id_cliente: str) -> str | None:
        def efeito():
            id_lista = self.listas.get(id_cliente)
            estado = self._estados.get(id_lista, (self._estado_padrao, None))[0]
            return id_lista if estado == "aberta" else None
        return self._chamar("buscar_protecao", (simbolo, id_cliente), efeito)

    def consultar_protecao(self, simbolo: str, id_lista: str) -> tuple[str, Execucao | None]:
        def efeito():
            if id_lista not in self._estados and id_lista not in self.protecoes:
                raise ValueError(f"proteção desconhecida: {id_lista}")
            estado, ex = self._estados.get(id_lista, (self._estado_padrao, None))
            if estado in ("stop", "alvo") and ex is None:
                p = self.protecoes.get(id_lista)
                if p is None:
                    raise ValueError(f"passe a execução ao programar {id_lista}")
                preco = p.stop if estado == "stop" else p.alvo
                ex = self._execucao(simbolo, "venda", p.qtd, preco, f"{id_lista}-{estado}")
                self._estados[id_lista] = (estado, ex)
            return estado, ex if estado in ("stop", "alvo") else None
        return self._chamar("consultar_protecao", (simbolo, id_lista), efeito)

    def cancelar_protecao(self, simbolo: str, id_lista: str) -> None:
        def efeito():
            if id_lista not in self._estados and id_lista not in self.protecoes:
                raise ValueError(f"proteção desconhecida: {id_lista}")
            if self._estados.get(id_lista, (self._estado_padrao, None))[0] in ("stop", "alvo"):
                raise ValueError(f"proteção já executada: {id_lista}")
            self._estados[id_lista] = ("cancelada", None)
        return self._chamar("cancelar_protecao", (simbolo, id_lista), efeito)

    def vender_mercado(self, simbolo: str, qtd: float, id_cliente: str) -> Execucao:
        return self._chamar("vender_mercado", (simbolo, qtd, id_cliente),
                            lambda: self._ordem(simbolo, "venda", qtd, id_cliente))

    def buscar_por_id_cliente(self, simbolo: str, id_cliente: str) -> Execucao | None:
        def efeito():
            ex = self.ordens.get(id_cliente)
            return ex if ex is not None and ex.simbolo == simbolo else None
        return self._chamar("buscar_por_id_cliente", (simbolo, id_cliente), efeito)


def get_json_falso(respostas: dict):
    """Devolve um `data.GetJson` falso.

    `respostas`: {trecho_da_url: resposta}. A resposta pode ser o JSON, uma exceção (é levantada)
    ou uma função `(url, params)`. Vence o trecho mais longo contido na URL completa.
    A função devolvida tem `.urls` (URLs completas) e `.pedidos` ((url, params)).
    """
    def get_json(url: str, params: dict | None = None):
        completa = f"{url}?{urllib.parse.urlencode(params)}" if params else url
        get_json.urls.append(completa)
        get_json.pedidos.append((url, dict(params or {})))
        achados = [k for k in respostas if k in completa]
        if not achados:
            raise AssertionError(f"URL sem resposta configurada: {completa}")
        r = respostas[max(achados, key=len)]
        if isinstance(r, BaseException):
            raise r
        return r(url, params) if callable(r) else copy.deepcopy(r)

    get_json.urls = []
    get_json.pedidos = []
    return get_json
