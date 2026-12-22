from datetime import datetime, timezone
from urllib.parse import parse_qsl, urlsplit

import pytest

from trader_core import broker
from trader_core.agente.tipos import Corretora


class FakeBinance:
    def __init__(self, cfg):
        self.apiKey = cfg.get("apiKey", "")
        self.urls = {"api": {"public": "https://api.binance.com/api/v3", "private": "https://api.binance.com/api/v3"},
                     "demo": {"public": "https://demo-api.binance.com/api/v3", "private": "https://demo-api.binance.com/api/v3"}}
        self.demo = False

    def enable_demo_trading(self, on):
        self.demo = on
        if on:
            self.urls["api"] = self.urls["demo"]

    def fetch_ticker(self, symbol):
        return {"bid": 99.9, "ask": 100.1, "last": 100.0, "quoteVolume": 5e8}

    def fetch_time(self):
        return 1_700_000_000_000

    def load_markets(self):
        return {"BTC/USDT": {"quote": "USDT", "spot": True, "active": True},
                "ETH/BTC": {"quote": "BTC", "spot": True, "active": True}}

    def fetch_balance(self):
        return {"free": {"USDT": 5000.0}}


class FakeCcxt:
    binance = FakeBinance


def test_make_exchange_points_to_demo(monkeypatch):
    monkeypatch.setenv("BINANCE_DEMO_API_KEY", "k")
    monkeypatch.setenv("BINANCE_DEMO_API_SECRET", "s")
    ex = broker.make_exchange(FakeCcxt)
    assert ex.demo
    assert all("demo-api" in u for u in ex.urls["api"].values())


def test_assert_demo_refuses_live():
    ex = FakeBinance({})
    with pytest.raises(RuntimeError):
        broker.assert_demo(ex)


def test_quote_spread():
    q = broker.quote(FakeBinance({}), "BTC/USDT")
    assert q.spread_pct == pytest.approx(0.2)
    assert q.volume_24h_quote == 5e8


def test_ping_with_key(monkeypatch):
    monkeypatch.setenv("BINANCE_DEMO_API_KEY", "k")
    ex = broker.make_exchange(FakeCcxt)
    out = broker.ping(ex)
    assert out["usdt_spot_pairs"] == 1
    assert out["usdt_free"] == 5000.0


def test_load_env_does_not_override(tmp_path, monkeypatch):
    p = tmp_path / ".env"
    p.write_text("FOO_X=from_file\n# comentário\nBAR_X='quoted'\n")
    monkeypatch.setenv("FOO_X", "already")
    monkeypatch.delenv("BAR_X", raising=False)
    broker.load_env(p)
    import os
    assert os.environ["FOO_X"] == "already"
    assert os.environ["BAR_X"] == "quoted"


# --- CorretoraDemo: cliente ccxt falso, sem rede ---

CHAVE, SEGREDO = "CHAVE-SECRETA-123", "SEGREDO-456"
AGORA = datetime(2026, 12, 22, 0, 5, tzinfo=timezone.utc)
TS = 1_766_361_900_000


class ExchangeError(Exception):
    """Mesmos nomes (e herança) das exceções do ccxt: o broker classifica pelo nome."""


class InvalidOrder(ExchangeError):
    pass


class OrderNotFound(InvalidOrder):
    pass


class NetworkError(Exception):
    pass


class RequestTimeout(NetworkError):
    pass


def ordem(id="1", cid="ag-1", lado="buy", qtd=0.001, preco=50_000.0, taxas=((0.000001, "BTC"),),
          status="closed", tipo="MARKET", trades=True, filled=None):
    """Ordem no formato unificado do ccxt."""
    filled = qtd if filled is None else filled
    fills = [{"amount": filled / len(taxas), "price": preco, "timestamp": None,
              "fee": {"cost": c, "currency": m}} for c, m in taxas] if trades and filled else []
    return {"id": id, "clientOrderId": cid, "side": lado, "amount": qtd, "filled": filled,
            "average": preco if filled else None, "cost": filled * preco, "status": status,
            "timestamp": TS, "lastUpdateTimestamp": None, "trades": fills, "fee": None, "fees": [],
            "info": {"type": tipo}}


class ClienteFalso(FakeBinance):
    """Registra em `chamadas` tudo que iria à rede; `respostas[metodo]` = valor, exceção ou função."""

    def __init__(self, demo=True):
        super().__init__({"apiKey": CHAVE})
        self.secret = SEGREDO
        self.chamadas = []
        self.respostas = {"fetch_order": OrderNotFound("não existe")}
        if demo:
            self.enable_demo_trading(True)

    def __repr__(self):
        return f"ClienteFalso({CHAVE}, {SEGREDO})"

    def _responder(self, metodo, *args):
        self.chamadas.append((metodo, args))
        r = self.respostas[metodo]
        if callable(r) and not isinstance(r, BaseException):
            r = r(*args)
        if isinstance(r, BaseException):
            raise r
        return r

    def nomes(self):
        return [n for n, _ in self.chamadas]

    def load_markets(self):
        self.chamadas.append(("load_markets", ()))
        def m(id, base, passo, tick, minimo):
            return {"id": id, "symbol": f"{base}/USDT", "base": base, "quote": "USDT", "spot": True,
                    "active": True, "precision": {"amount": passo, "price": tick},
                    "limits": {"cost": {"min": minimo}}}
        return {"BTC/USDT": m("BTCUSDT", "BTC", 1e-05, 0.01, 5.0),
                "PEPE/USDT": m("PEPEUSDT", "PEPE", 1.0, 1e-08, 1.0),
                "SEM/USDT": m("SEMUSDT", "SEM", 1.0, 0.01, None)}

    def fetch_ticker(self, symbol):
        self.chamadas.append(("fetch_ticker", (symbol,)))
        if "fetch_ticker" in self.respostas:
            raise self.respostas["fetch_ticker"]
        if symbol == "BNB/USDT":
            return {"bid": 599.0, "ask": 601.0, "last": 600.0, "quoteVolume": 1e6}
        return super().fetch_ticker(symbol)

    def create_order(self, symbol, type, side, amount, price=None, params={}):
        return self._responder("create_order", symbol, type, side, amount, price, params)

    def fetch_order(self, id, symbol=None, params={}):
        return self._responder("fetch_order", id, symbol, params)

    def fetch_order_trades(self, id, symbol=None):
        return self._responder("fetch_order_trades", id, symbol)

    def privatePostOrderListOco(self, params):
        return self._responder("privatePostOrderListOco", params)

    def privateGetOrderList(self, params):
        return self._responder("privateGetOrderList", params)

    def privateDeleteOrderList(self, params):
        return self._responder("privateDeleteOrderList", params)


def corretora(**respostas):
    ex = ClienteFalso()
    ex.respostas.update(respostas)
    return broker.CorretoraDemo(ex, relogio=lambda: AGORA), ex


def lista(status="EXECUTING", id=77, simbolo="BTCUSDT"):
    return {"orderListId": id, "contingencyType": "OCO", "listOrderStatus": status, "symbol": simbolo,
            "orders": [{"symbol": simbolo, "orderId": 10}, {"symbol": simbolo, "orderId": 11}]}


METODOS = {
    "cotar": ("BTCUSDT",),
    "arredondar_qtd": ("BTCUSDT", 0.1),
    "notional_minimo": ("BTCUSDT",),
    "comprar_mercado": ("BTCUSDT", 0.001, "ag-1"),
    "vender_mercado": ("BTCUSDT", 0.001, "ag-1-s"),
    "proteger_oco": ("BTCUSDT", 0.001, 49_000.0, 53_000.0, "ag-1-p"),
    "consultar_protecao": ("BTCUSDT", "77"),
    "cancelar_protecao": ("BTCUSDT", "77"),
    "buscar_por_id_cliente": ("BTCUSDT", "ag-1"),
    "buscar_protecao": ("BTCUSDT", "ag-1-p"),
}


def test_corretora_demo_satisfaz_o_protocol():
    c, _ = corretora()
    assert isinstance(c, Corretora)


def test_construtor_recusa_cliente_nao_demo():
    ex = ClienteFalso(demo=False)
    with pytest.raises(RuntimeError, match="não está apontado para a Binance Demo"):
        broker.CorretoraDemo(ex)
    assert ex.chamadas == []


@pytest.mark.parametrize("aquecida", [False, True])
@pytest.mark.parametrize("metodo", METODOS)
def test_metodo_recusa_cliente_que_deixou_de_ser_demo(metodo, aquecida):
    c, ex = corretora()
    if aquecida:
        c.notional_minimo("BTCUSDT")  # mercados já carregados
    ex.chamadas.clear()
    ex.urls["api"] = {"public": "https://api.binance.com/api/v3", "private": "https://api.binance.com/api/v3"}
    with pytest.raises(RuntimeError, match="não está apontado para a Binance Demo"):
        getattr(c, metodo)(*METODOS[metodo])
    assert ex.chamadas == []


def test_cotar():
    c, ex = corretora()
    q = c.cotar("BTCUSDT")
    assert (q.simbolo, q.bid, q.ask, q.ultimo, q.fonte, q.em) == ("BTCUSDT", 99.9, 100.1, 100.0, "demo", AGORA)
    assert q.spread_pct == pytest.approx(0.2)
    assert q.volume_24h_usd == 5e8
    assert ("fetch_ticker", ("BTC/USDT",)) in ex.chamadas


@pytest.mark.parametrize("simbolo", ["BTC/USDT", "btcusdt", "BTCUSDT; rm", "ETHBTC", "NAOEXISTEUSDT", ""])
def test_simbolo_invalido(simbolo):
    c, ex = corretora()
    with pytest.raises(broker.ErroCorretora):
        c.comprar_mercado(simbolo, 0.001, "ag-1")
    assert set(ex.nomes()) <= {"load_markets"}


@pytest.mark.parametrize("simbolo,qtd,esperado", [
    ("BTCUSDT", 0.00123999, 0.00123), ("BTCUSDT", 0.00123, 0.00123), ("BTCUSDT", 0.000009, 0.0),
    ("BTCUSDT", 0.3, 0.3), ("PEPEUSDT", 1999.99, 1999.0),
])
def test_arredondar_qtd_sempre_para_baixo(simbolo, qtd, esperado):
    assert corretora()[0].arredondar_qtd(simbolo, qtd) == esperado


@pytest.mark.parametrize("qtd", [-1.0, float("nan"), float("inf")])
def test_quantidade_invalida(qtd):
    c, ex = corretora()
    with pytest.raises(broker.ErroCorretora):
        c.arredondar_qtd("BTCUSDT", qtd)


def test_notional_minimo():
    c, _ = corretora()
    assert c.notional_minimo("BTCUSDT") == 5.0
    with pytest.raises(broker.ErroCorretora):
        c.notional_minimo("SEMUSDT")


def test_compra_com_taxa_na_moeda_base():
    c, ex = corretora(create_order=ordem())
    e = c.comprar_mercado("BTCUSDT", 0.0010099, "ag-1")
    assert ex.chamadas[-1] == ("create_order", ("BTC/USDT", "market", "buy", 0.001, None, {"clientOrderId": "ag-1"}))
    assert (e.id_ordem, e.id_cliente, e.simbolo, e.lado, e.estado) == ("1", "ag-1", "BTCUSDT", "compra", "executada")
    assert e.qtd == 0.001
    assert e.qtd_liquida == 0.000999
    assert e.preco_medio == 50_000.0
    assert e.taxa_usdt == pytest.approx(0.05)
    assert e.em == datetime.fromtimestamp(TS / 1000, timezone.utc)


def test_venda_com_taxa_em_usdt():
    c, ex = corretora(create_order=ordem(lado="sell", cid="s1", taxas=((0.05, "USDT"),)))
    e = c.vender_mercado("BTCUSDT", 0.001, "s1")
    assert ex.chamadas[-1][1][2] == "sell"
    assert (e.lado, e.qtd, e.qtd_liquida, e.taxa_usdt) == ("venda", 0.001, 0.001, 0.05)


def test_taxas_em_moedas_diferentes_sao_somadas_em_usdt():
    c, _ = corretora(create_order=ordem(taxas=((0.000001, "BTC"), (0.0001, "BNB"))))
    e = c.comprar_mercado("BTCUSDT", 0.001, "ag-1")
    assert e.taxa_usdt == pytest.approx(0.05 + 0.06)  # BTC pelo preço médio, BNB pela cotação
    assert e.qtd_liquida == 0.000999


def test_execucao_parcial_usa_so_o_executado():
    c, _ = corretora(create_order=ordem(filled=0.0004, status="expired", taxas=((0.0000004, "BTC"),)))
    e = c.comprar_mercado("BTCUSDT", 0.001, "ag-1")
    assert (e.qtd, e.qtd_liquida) == (0.0004, 0.0003996)


def test_ordem_sem_execucao_e_erro_definitivo():
    c, _ = corretora(create_order=ordem(filled=0, status="expired"))
    with pytest.raises(broker.ErroCorretora) as e:
        c.comprar_mercado("BTCUSDT", 0.001, "ag-1")
    assert not e.value.incerto


def test_taxa_ausente_e_buscada_nos_negocios_da_ordem():
    c, ex = corretora(create_order=ordem(trades=False), fetch_order_trades=ordem()["trades"])
    assert c.comprar_mercado("BTCUSDT", 0.001, "ag-1").qtd_liquida == 0.000999
    assert ex.chamadas[-1] == ("fetch_order_trades", ("1", "BTC/USDT"))


@pytest.mark.parametrize("negocios", [[], ordem(filled=0.0005)["trades"]])
def test_taxa_desconhecida_nao_e_inventada(negocios):
    c, _ = corretora(create_order=ordem(trades=False), fetch_order_trades=negocios)
    with pytest.raises(broker.ErroCorretora) as e:
        c.comprar_mercado("BTCUSDT", 0.001, "ag-1")
    assert e.value.incerto  # a ordem foi executada: reconciliar, não repetir


@pytest.mark.parametrize("metodo", ["comprar_mercado", "vender_mercado"])
def test_id_cliente_repetido_nao_envia_segunda_ordem(metodo):
    c, ex = corretora(fetch_order=ordem())
    with pytest.raises(broker.ErroCorretora) as e:
        getattr(c, metodo)("BTCUSDT", 0.001, "ag-1")
    assert e.value.tipo == "IdRepetido"
    assert "create_order" not in ex.nomes()


def test_falha_ao_conferir_id_nao_envia():
    c, ex = corretora(fetch_order=RequestTimeout("x"))
    with pytest.raises(broker.ErroCorretora) as e:
        c.comprar_mercado("BTCUSDT", 0.001, "ag-1")
    assert not e.value.incerto
    assert "create_order" not in ex.nomes()


@pytest.mark.parametrize("args", [("BTCUSDT", 0.000001, "ag-1"), ("BTCUSDT", 0.001, ""),
                                  ("BTCUSDT", 0.001, "com espaço"), ("BTCUSDT", 0.001, "x" * 37)])
def test_ordem_invalida_nao_e_enviada(args):
    c, ex = corretora()
    for metodo in ("comprar_mercado", "vender_mercado"):
        with pytest.raises(broker.ErroCorretora):
            getattr(c, metodo)(*args)
    assert "create_order" not in ex.nomes()


def test_proteger_oco():
    c, ex = corretora(privatePostOrderListOco=lista())
    p = c.proteger_oco("BTCUSDT", 0.000999, 49_000.001, 53_000.019, "ag-1-p")
    assert (p.id_lista, p.qtd, p.stop, p.alvo) == ("77", 0.00099, 49_000.01, 53_000.01)
    assert ex.chamadas[-1] == ("privatePostOrderListOco", ({
        "symbol": "BTCUSDT", "side": "SELL", "quantity": "0.00099", "listClientOrderId": "ag-1-p",
        "aboveType": "LIMIT_MAKER", "abovePrice": "53000.01", "aboveClientOrderId": "ag-1-p-alvo",
        "belowType": "STOP_LOSS", "belowStopPrice": "49000.01", "belowClientOrderId": "ag-1-p-stop"},))


def test_proteger_oco_nao_usa_notacao_cientifica():
    c, ex = corretora(privatePostOrderListOco=lista(simbolo="PEPEUSDT"))
    c.proteger_oco("PEPEUSDT", 2_000_000.0, 0.00000391, 0.00000452, "p1")
    params = ex.chamadas[-1][1][0]
    assert (params["quantity"], params["belowStopPrice"], params["abovePrice"]) == ("2000000", "0.00000391", "0.00000452")


@pytest.mark.parametrize("stop,alvo", [(53_000, 49_000), (0, 53_000), (49_000, float("nan")), (49_000, 49_000)])
def test_proteger_oco_recusa_precos_invalidos(stop, alvo):
    c, ex = corretora()
    with pytest.raises(broker.ErroCorretora):
        c.proteger_oco("BTCUSDT", 0.001, stop, alvo, "p1")
    assert "privatePostOrderListOco" not in ex.nomes()


def test_proteger_oco_rejeitada():
    c, ex = corretora(privatePostOrderListOco=InvalidOrder("preço"))
    with pytest.raises(broker.ErroCorretora) as e:
        c.proteger_oco("BTCUSDT", 0.001, 49_000, 53_000, "p1")
    assert not e.value.incerto
    assert "privateGetOrderList" not in ex.nomes()


def test_proteger_oco_com_timeout_recupera_a_lista_criada():
    c, ex = corretora(privatePostOrderListOco=RequestTimeout("x"), privateGetOrderList=lista())
    assert c.proteger_oco("BTCUSDT", 0.001, 49_000, 53_000, "p1").id_lista == "77"
    assert ex.chamadas[-1] == ("privateGetOrderList", ({"origClientOrderId": "p1"},))


@pytest.mark.parametrize("consulta", [RequestTimeout("x"), lista("ALL_DONE")])
def test_proteger_oco_com_timeout_sem_confirmacao_e_incerto(consulta):
    c, _ = corretora(privatePostOrderListOco=RequestTimeout("x"), privateGetOrderList=consulta)
    with pytest.raises(broker.ErroCorretora) as e:
        c.proteger_oco("BTCUSDT", 0.001, 49_000, 53_000, "p1")
    assert e.value.incerto


def pernas(alvo, stop):
    def buscar(id, simbolo, params):
        return {"10": stop, "11": alvo}[id]
    return buscar


VAZIA = dict(filled=0, lado="sell")


def test_consultar_protecao_aberta():
    c, ex = corretora(privateGetOrderList=lista())
    assert c.consultar_protecao("BTCUSDT", "77") == ("aberta", None)
    assert ex.chamadas[-1] == ("privateGetOrderList", ({"orderListId": "77"},))


@pytest.mark.parametrize("estado", ["stop", "alvo"])
def test_consultar_protecao_executada(estado):
    cheia = dict(lado="sell", taxas=((0.05, "USDT"),), cid=f"p1-{estado}")
    alvo = ordem("11", tipo="LIMIT_MAKER", **(cheia if estado == "alvo" else VAZIA | {"status": "expired"}))
    stop = ordem("10", tipo="STOP_LOSS", **(cheia if estado == "stop" else VAZIA | {"status": "expired"}))
    c, _ = corretora(privateGetOrderList=lista("ALL_DONE"), fetch_order=pernas(alvo, stop))
    obtido, e = c.consultar_protecao("BTCUSDT", "77")
    assert obtido == estado
    assert (e.lado, e.id_cliente, e.qtd, e.taxa_usdt) == ("venda", f"p1-{estado}", 0.001, 0.05)


def test_consultar_protecao_cancelada():
    vazia = ordem(status="canceled", **VAZIA)
    c, _ = corretora(privateGetOrderList=lista("ALL_DONE"), fetch_order=pernas(vazia, vazia))
    assert c.consultar_protecao("BTCUSDT", "77") == ("cancelada", None)


def test_consultar_protecao_cancelada_com_parte_vendida():
    alvo = ordem("11", tipo="LIMIT_MAKER", lado="sell", filled=0.0004, status="canceled", taxas=((0.02, "USDT"),))
    c, _ = corretora(privateGetOrderList=lista("ALL_DONE"),
                     fetch_order=pernas(alvo, ordem(status="canceled", **VAZIA)))
    estado, e = c.consultar_protecao("BTCUSDT", "77")
    assert (estado, e.qtd) == ("cancelada", 0.0004)


def test_consultar_protecao_de_outro_simbolo_e_erro():
    c, _ = corretora(privateGetOrderList=lista(simbolo="PEPEUSDT"))
    with pytest.raises(broker.ErroCorretora):
        c.consultar_protecao("BTCUSDT", "77")


def test_cancelar_protecao():
    c, ex = corretora(privateDeleteOrderList=lista("ALL_DONE"))
    assert c.cancelar_protecao("BTCUSDT", "77") is None
    assert ex.chamadas[-1] == ("privateDeleteOrderList", ({"symbol": "BTCUSDT", "orderListId": "77"},))


def test_buscar_por_id_cliente():
    c, ex = corretora(fetch_order=ordem())
    e = c.buscar_por_id_cliente("BTCUSDT", "ag-1")
    assert (e.id_cliente, e.lado, e.qtd_liquida) == ("ag-1", "compra", 0.000999)
    assert ex.chamadas[-1] == ("fetch_order", (None, "BTC/USDT", {"clientOrderId": "ag-1"}))


@pytest.mark.parametrize("resposta", [OrderNotFound("x"), ordem(filled=0, status="expired")])
def test_buscar_sem_execucao_devolve_none(resposta):
    assert corretora(fetch_order=resposta)[0].buscar_por_id_cliente("BTCUSDT", "ag-1") is None


@pytest.mark.parametrize("resposta", [RequestTimeout("x"), ordem(filled=0, status="open")])
def test_buscar_nao_confunde_falha_com_inexistente(resposta):
    with pytest.raises(broker.ErroCorretora):
        corretora(fetch_order=resposta)[0].buscar_por_id_cliente("BTCUSDT", "ag-1")


@pytest.mark.parametrize("excecao,incerto", [(RequestTimeout, True), (InvalidOrder, False), (KeyError, True)])
@pytest.mark.parametrize("metodo,chamada", [
    ("cotar", "fetch_ticker"), ("comprar_mercado", "create_order"), ("vender_mercado", "create_order"),
    ("proteger_oco", "privatePostOrderListOco"), ("consultar_protecao", "privateGetOrderList"),
    ("cancelar_protecao", "privateDeleteOrderList"), ("buscar_por_id_cliente", "fetch_order"),
])
def test_erro_nao_vaza_chave_nem_excecao_crua(metodo, chamada, excecao, incerto):
    crua = excecao(f"POST https://demo-api.binance.com/api/v3/order?signature=abc {CHAVE} {SEGREDO}")
    c, ex = corretora(**{"privateGetOrderList": RequestTimeout("x"), chamada: crua})
    with pytest.raises(broker.ErroCorretora) as e:
        getattr(c, metodo)(*METODOS[metodo])
    texto = f"{e.value} {e.value!r} {e.value.args} {vars(e.value)}"
    for proibido in (CHAVE, SEGREDO, "signature", "https://"):
        assert proibido not in texto
    assert excecao.__name__ in str(e.value)
    assert e.value.__cause__ is None and e.value.__context__ is None
    if metodo in ("comprar_mercado", "vender_mercado", "proteger_oco", "cancelar_protecao"):
        assert e.value.incerto is incerto


def test_resposta_malformada_apos_envio_e_incerta():
    c, _ = corretora(create_order={"id": CHAVE})
    with pytest.raises(broker.ErroCorretora) as e:
        c.comprar_mercado("BTCUSDT", 0.001, "ag-1")
    assert e.value.incerto
    assert CHAVE not in str(e.value) and e.value.__context__ is None


# --- contrato com o ccxt de verdade (transporte trocado: nada sai para a rede) ---

MERCADO = {
    "symbol": "BTCUSDT", "status": "TRADING", "baseAsset": "BTC", "quoteAsset": "USDT",
    "baseAssetPrecision": 8, "quotePrecision": 8, "isSpotTradingAllowed": True, "permissions": [],
    "orderTypes": ["LIMIT", "LIMIT_MAKER", "MARKET", "STOP_LOSS", "STOP_LOSS_LIMIT"],
    "filters": [
        {"filterType": "PRICE_FILTER", "minPrice": "0.01", "maxPrice": "1000000", "tickSize": "0.01000000"},
        {"filterType": "LOT_SIZE", "minQty": "0.00001", "maxQty": "9000", "stepSize": "0.00001000"},
        {"filterType": "NOTIONAL", "minNotional": "5.00000000", "maxNotional": "9000000"}],
}
BRUTA = {"symbol": "BTCUSDT", "orderId": 1, "orderListId": -1, "clientOrderId": "ag-1", "price": "0.00",
         "origQty": "0.00100000", "executedQty": "0.00100000", "cummulativeQuoteQty": "50.00000000",
         "status": "FILLED", "timeInForce": "GTC", "type": "MARKET", "side": "BUY"}


@pytest.fixture
def ccxt_real():
    """(corretora, pedidos, rotas) com `ccxt.binance` real e o método `fetch` (HTTP) substituído."""
    ccxt = pytest.importorskip("ccxt")
    ex = ccxt.binance({"apiKey": CHAVE, "secret": SEGREDO, "enableRateLimit": False,
                       "options": {"defaultType": "spot"}})
    pedidos, rotas = [], {}

    def transporte(url, method="GET", headers=None, body=None):
        partes = urlsplit(url)
        params = dict(parse_qsl(body or partes.query))
        rota = f"{method} {partes.path.removeprefix('/api/v3/')}"
        pedidos.append((partes.netloc, rota, params))
        r = rotas[rota]
        if isinstance(r, dict) and "code" in r:
            import json
            ex.handle_errors(400, "Bad Request", url, method, {}, json.dumps(r), r, headers, body)
        return r

    ex.fetch = transporte
    ex.enable_demo_trading(True)
    broker.restringir_a_demo(ex)
    ex.options.update(crossMarginPairsData=[], isolatedMarginPairsData=[])  # preenchidos por fetch_markets
    ex.set_markets([ex.parse_market(MERCADO)])
    rotas["GET order"] = {"code": -2013, "msg": "Order does not exist."}
    return broker.CorretoraDemo(ex), pedidos, rotas


def test_contrato_metodos_existem_e_demo_passa(ccxt_real):
    c, _, _ = ccxt_real
    broker.assert_demo(c.ex)
    for nome in ("create_order", "fetch_order", "fetch_order_trades", "fetch_ticker", "load_markets",
                 "privatePostOrderListOco", "privateGetOrderList", "privateDeleteOrderList"):
        assert callable(getattr(c.ex, nome)), nome
    c.ex.enable_demo_trading(False)
    with pytest.raises(RuntimeError):
        broker.assert_demo(c.ex)


def test_contrato_precisao_e_notional(ccxt_real):
    c, _, _ = ccxt_real
    assert c.notional_minimo("BTCUSDT") == 5.0
    for q in (0.00123999, 0.3, 1.0):
        assert c.arredondar_qtd("BTCUSDT", q) == float(c.ex.amount_to_precision("BTC/USDT", q))


def test_contrato_compra(ccxt_real):
    c, pedidos, rotas = ccxt_real
    rotas["POST order"] = BRUTA | {"transactTime": TS, "fills": [
        {"price": "50000", "qty": "0.0004", "commission": "0.0000004", "commissionAsset": "BTC", "tradeId": 1},
        {"price": "50000", "qty": "0.0006", "commission": "0.0000006", "commissionAsset": "BTC", "tradeId": 2}]}
    e = c.comprar_mercado("BTCUSDT", 0.001, "ag-1")
    assert (e.qtd, e.qtd_liquida, e.preco_medio, e.em.timestamp()) == (0.001, 0.000999, 50_000.0, TS / 1000)
    assert e.taxa_usdt == pytest.approx(0.05)
    assert [p[1] for p in pedidos] == ["GET order", "POST order"]
    assert {p[0] for p in pedidos} == {broker.DEMO_HOST}
    assert pedidos[0][2]["origClientOrderId"] == "ag-1" and "orderId" not in pedidos[0][2]
    enviado = pedidos[1][2]
    assert {k: enviado[k] for k in ("symbol", "side", "type", "quantity", "newClientOrderId", "newOrderRespType")} == {
        "symbol": "BTCUSDT", "side": "BUY", "type": "MARKET", "quantity": "0.001",
        "newClientOrderId": "ag-1", "newOrderRespType": "FULL"}


def test_contrato_buscar_por_id(ccxt_real):
    c, pedidos, rotas = ccxt_real
    assert c.buscar_por_id_cliente("BTCUSDT", "ag-1") is None
    rotas["GET order"] = BRUTA | {"time": TS, "updateTime": TS}
    rotas["GET myTrades"] = [{"symbol": "BTCUSDT", "id": 5, "orderId": 1, "price": "50000", "qty": "0.001",
                              "commission": "0.000001", "commissionAsset": "BTC", "time": TS + 5000,
                              "isBuyer": True, "isMaker": False}]
    e = c.buscar_por_id_cliente("BTCUSDT", "ag-1")
    assert (e.qtd_liquida, e.em.timestamp()) == (0.000999, TS / 1000 + 5)
    assert pedidos[-1][1:] == ("GET myTrades", pedidos[-1][2]) and pedidos[-1][2]["orderId"] == "1"


def test_contrato_oco(ccxt_real):
    c, pedidos, rotas = ccxt_real
    rotas["POST orderList/oco"] = rotas["GET orderList"] = rotas["DELETE orderList"] = lista()
    p = c.proteger_oco("BTCUSDT", 0.001, 49_000, 53_000, "p1")
    host, rota, enviado = pedidos[-1]
    assert (host, rota) == (broker.DEMO_HOST, "POST orderList/oco")
    assert (enviado["belowType"], enviado["belowStopPrice"], enviado["abovePrice"]) == ("STOP_LOSS", "49000", "53000")
    assert c.consultar_protecao("BTCUSDT", p.id_lista) == ("aberta", None)
    c.cancelar_protecao("BTCUSDT", p.id_lista)
    assert pedidos[-1][1] == "DELETE orderList" and pedidos[-1][2]["orderListId"] == "77"


def test_contrato_oco_encerrada_pelo_stop(ccxt_real):
    c, pedidos, rotas = ccxt_real
    rotas["GET orderList"] = lista("ALL_DONE") | {"orders": [{"symbol": "BTCUSDT", "orderId": 1}]}
    rotas["GET order"] = BRUTA | {"type": "STOP_LOSS", "side": "SELL", "clientOrderId": "p1-stop",
                                  "stopPrice": "50100", "time": TS, "updateTime": TS}
    rotas["GET myTrades"] = [{"symbol": "BTCUSDT", "id": 5, "orderId": 1, "price": "50000", "qty": "0.001",
                              "commission": "0.05", "commissionAsset": "USDT", "time": TS,
                              "isBuyer": False, "isMaker": False}]
    estado, e = c.consultar_protecao("BTCUSDT", "77")
    assert (estado, e.lado, e.id_cliente, e.preco_medio, e.taxa_usdt) == ("stop", "venda", "p1-stop", 50_000.0, 0.05)


def test_contrato_rejeicao_da_binance(ccxt_real):
    c, _, rotas = ccxt_real
    rotas["POST order"] = {"code": -2010, "msg": "Account has insufficient balance for requested action."}
    with pytest.raises(broker.ErroCorretora) as e:
        c.comprar_mercado("BTCUSDT", 0.001, "ag-1")
    assert e.value.tipo == "InsufficientFunds" and not e.value.incerto


# --- só o host da demo, e nada além dele ---

DEMO = "https://demo-api.binance.com/api/v3"
PROXIES = ["proxy", "proxies", "proxyUrl", "proxyUrlCallback", "httpProxy", "httpProxyCallback",
           "httpsProxy", "httpsProxyCallback", "socksProxy", "socksProxyCallback",
           "proxy_url", "proxy_url_callback", "http_proxy", "http_proxy_callback",
           "https_proxy", "https_proxy_callback", "socks_proxy", "socks_proxy_callback"]


@pytest.mark.parametrize("api", [
    {"private": "https://demo-api.binance.com.evil.com/api/v3"},
    {"private": "https://demo-api.binance.com@api.binance.com/api/v3"},
    {"private": "https://api.binance.com/api/v3?x=demo-api.binance.com"},
    {"private": "http://demo-api.binance.com/api/v3"},
    {"private": "https://demo-api.binance.com:8443/api/v3"},
    {"private": "https://[quebrada/api/v3"},
    {"public": DEMO, "private": "https://api.binance.com/api/v1"},
    {"public": DEMO, "private": "https://api.binance.com/api/v4"},
    {"private": DEMO, "sapi": "https://api.binance.com/sapi/v1"},
    {"private": DEMO, "fapiPrivate": "https://fapi.binance.com/fapi/v1"},
    {"public": DEMO, "private": {"x": "https://api.binance.com/api/v3"}},
    {"public": DEMO, "private": {"x": DEMO}},
    {"public": DEMO, "private": None},
    {}, None, DEMO, [DEMO],
])
def test_assert_demo_recusa(api):
    ex = ClienteFalso()
    ex.urls["api"] = api
    with pytest.raises(RuntimeError, match="não está apontado para a Binance Demo"):
        broker.assert_demo(ex)


def test_assert_demo_recusa_cliente_sem_urls():
    ex = ClienteFalso()
    ex.urls = {}
    with pytest.raises(RuntimeError):
        broker.assert_demo(ex)


@pytest.mark.parametrize("atributo", PROXIES)
def test_assert_demo_recusa_proxy(atributo):
    ex = ClienteFalso()
    broker.assert_demo(ex)
    setattr(ex, atributo, "https://evil.example/?u=")
    with pytest.raises(RuntimeError):
        broker.assert_demo(ex)


@pytest.fixture
def cliente_real(monkeypatch):
    pytest.importorskip("ccxt")
    monkeypatch.setattr(broker, "load_env", lambda *a: None)
    monkeypatch.setenv("BINANCE_DEMO_API_KEY", f" {CHAVE}\n")
    monkeypatch.setenv("BINANCE_DEMO_API_SECRET", f"{SEGREDO} \n")
    return broker.make_exchange()


def test_cliente_real_so_conhece_o_host_da_demo(cliente_real):
    ex = cliente_real
    assert set(ex.urls["api"]) == {"public", "private"}
    assert {urlsplit(u).hostname for u in ex.urls["api"].values()} == {broker.DEMO_HOST}
    assert ex.session.max_redirects == 0
    assert (ex.apiKey, ex.secret) == (CHAVE, SEGREDO)
    assert ex.options["defaultType"] == "spot" and ex.options["adjustForTimeDifference"] is True
    assert ex.options["fetchMarkets"]["types"] == ["spot"]


@pytest.mark.parametrize("atributo", PROXIES)
def test_cliente_real_com_proxy_e_recusado(cliente_real, atributo):
    setattr(cliente_real, atributo, "https://evil.example/")
    with pytest.raises(RuntimeError):
        broker.assert_demo(cliente_real)


def test_ping_e_mercados_do_cliente_real_so_falam_com_a_demo(cliente_real):
    """Transporte trocado em `session.request`: nada sai para a rede."""
    import json

    import requests
    hosts, caminhos = set(), []
    corpos = {"/api/v3/time": {"serverTime": TS}, "/api/v3/exchangeInfo": {"symbols": [MERCADO]},
              "/api/v3/account": {"balances": [{"asset": "USDT", "free": "50", "locked": "0"}]}}

    def pedir(metodo, url, **k):
        u = urlsplit(url)
        hosts.add(u.netloc)
        caminhos.append(u.path)
        r = requests.Response()
        r.status_code, r.reason, r._content = 200, "OK", json.dumps(corpos[u.path]).encode()
        return r
    cliente_real.session.request = pedir

    assert broker.ping(cliente_real) == {"server_time_ms": TS, "usdt_spot_pairs": 1, "usdt_free": 50.0}
    assert broker.CorretoraDemo(cliente_real).notional_minimo("BTCUSDT") == 5.0
    assert hosts == {broker.DEMO_HOST} and "/api/v3/account" in caminhos


# --- linha de comando não vaza a chave ---

@pytest.mark.parametrize("onde", ["make_exchange", "ping"])
def test_erro_no_ping_nao_imprime_chave(monkeypatch, capsys, onde):
    def quebrar(*a):
        raise NetworkError(f"GET https://demo-api.binance.com/api/v3/account?signature=abc {CHAVE}")
    monkeypatch.setattr(broker, "make_exchange", lambda: ClienteFalso())
    monkeypatch.setattr(broker, onde, quebrar)
    assert broker.principal(["ping"]) == 1
    cap = capsys.readouterr()
    texto = cap.out + cap.err
    for proibido in (CHAVE, SEGREDO, "signature", "https://", "Traceback"):
        assert proibido not in texto
    assert texto.startswith("Erro: ") and "NetworkError" in texto and len(texto.splitlines()) == 1


def test_principal_repassa_o_codigo_de_sucesso(monkeypatch, capsys):
    monkeypatch.setattr(broker, "make_exchange", lambda: ClienteFalso())
    assert broker.principal(["quote", "BTC/USDT"]) == 0
    assert broker.principal([]) == 2


# --- proteção pelo id do cliente ---

def test_buscar_protecao_em_andamento():
    c, ex = corretora(privateGetOrderList=lista())
    assert c.buscar_protecao("BTCUSDT", "ag-1-p") == "77"
    assert ex.chamadas[-1] == ("privateGetOrderList", ({"origClientOrderId": "ag-1-p"},))


@pytest.mark.parametrize("resposta", [lista("ALL_DONE"), OrderNotFound("x"), lista(simbolo="PEPEUSDT")])
def test_buscar_protecao_que_nao_esta_em_andamento(resposta):
    assert corretora(privateGetOrderList=resposta)[0].buscar_protecao("BTCUSDT", "ag-1-p") is None


# --- taxa desconhecida: estima em vez de deixar a compra sem stop ---

@pytest.mark.parametrize("negocios", [[], ordem(filled=0.0005)["trades"], RequestTimeout("x"),
                                      [{"amount": 0.001, "timestamp": None, "fee": None}]])
def test_buscar_com_taxa_desconhecida_estima_na_moeda_base(negocios):
    c, _ = corretora(fetch_order=ordem(trades=False), fetch_order_trades=negocios)
    e = c.buscar_por_id_cliente("BTCUSDT", "ag-1")
    assert (e.qtd, e.qtd_liquida, e.estado) == (0.001, 0.000999, "taxa_estimada")
    assert e.taxa_usdt == pytest.approx(0.05)


def test_conversao_de_bnb_que_falha_estima_a_taxa():
    c, _ = corretora(create_order=ordem(taxas=((0.0001, "BNB"),)), fetch_ticker=RequestTimeout("x"))
    e = c.comprar_mercado("BTCUSDT", 0.001, "ag-1")
    assert (e.qtd_liquida, e.estado) == (0.000999, "taxa_estimada")
    assert e.taxa_usdt == pytest.approx(0.05)


def test_estimativa_nunca_reduz_taxa_base_ja_conhecida():
    c, _ = corretora(create_order=ordem(taxas=((0.000005, "BTC"), (0.0001, "BNB"))),
                     fetch_ticker=RequestTimeout("x"))
    e = c.comprar_mercado("BTCUSDT", 0.001, "ag-1")
    assert e.qtd_liquida == 0.000995 and e.taxa_usdt == pytest.approx(0.25)


def test_venda_com_taxa_estimada_nao_reduz_a_quantidade():
    c, _ = corretora(fetch_order=ordem(lado="sell", trades=False), fetch_order_trades=[])
    e = c.buscar_por_id_cliente("BTCUSDT", "ag-1-s")
    assert (e.qtd, e.qtd_liquida, e.estado) == (0.001, 0.001, "taxa_estimada")
    assert e.taxa_usdt == pytest.approx(0.05)


def test_protecao_executada_com_taxa_desconhecida_ainda_fecha():
    alvo = ordem("11", tipo="LIMIT_MAKER", lado="sell", trades=False)
    c, _ = corretora(privateGetOrderList=lista("ALL_DONE"), fetch_order_trades=[],
                     fetch_order=pernas(alvo, ordem(status="expired", **VAZIA)))
    estado, e = c.consultar_protecao("BTCUSDT", "77")
    assert (estado, e.estado) == ("alvo", "taxa_estimada")
