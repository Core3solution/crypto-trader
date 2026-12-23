"""Conector da Binance Spot Demo via ccxt.

Linha de comando: só leitura (hora do servidor, saldo, mercados, preço/spread/volume).
`CorretoraDemo` envia ordens SOMENTE para a demo; quem chama passa antes pelo risk gate.

Uso:
    python -m trader_core.broker ping
    python -m trader_core.broker quote BTC/USDT
"""
from __future__ import annotations

import math
import os
import re
import sys
from dataclasses import dataclass
from datetime import datetime, timezone
from decimal import ROUND_CEILING, ROUND_FLOOR, Decimal
from pathlib import Path
from typing import Callable
from urllib.parse import urlsplit

from .agente.tipos import TAXA_ESTIMADA, Cotacao, Execucao, Protecao

ROOT = Path(__file__).resolve().parents[1]
DEMO_HOST = "demo-api.binance.com"
# Qualquer um destes atributos do ccxt desviaria a chave e a ordem para outro endereço.
_PROXIES = tuple(nome + sufixo for nomes, sufixos in (
    (("proxy", "proxies"), ("",)),
    (("proxyUrl", "httpProxy", "httpsProxy", "socksProxy"), ("", "Callback")),
    (("proxy_url", "http_proxy", "https_proxy", "socks_proxy"), ("", "_callback")),
) for nome in nomes for sufixo in sufixos)


def load_env(path: Path = ROOT / ".env") -> None:
    """Lê KEY=VALUE do .env sem sobrescrever variáveis já definidas."""
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


def make_exchange(ccxt_module=None):
    """Cria o cliente ccxt já apontado para a Binance Demo. Recusa qualquer outro host."""
    if ccxt_module is None:
        import ccxt as ccxt_module  # import tardio: testes não precisam da rede
    load_env()
    key = os.environ.get("BINANCE_DEMO_API_KEY", "").strip()
    secret = os.environ.get("BINANCE_DEMO_API_SECRET", "").strip()
    ex = ccxt_module.binance({
        "apiKey": key,
        "secret": secret,
        "enableRateLimit": True,
        "options": {"defaultType": "spot", "fetchMarkets": {"types": ["spot"]},
                    "adjustForTimeDifference": True},
    })
    ex.enable_demo_trading(True)
    restringir_a_demo(ex)
    assert_demo(ex)
    return ex


def restringir_a_demo(ex) -> None:
    """Tira do cliente os endereços que não são do mercado à vista e proíbe redirecionamento."""
    ex.urls["api"] = {k: v for k, v in ex.urls["api"].items() if k in ("public", "private")}
    sessao = getattr(ex, "session", None)
    if sessao is not None:
        sessao.max_redirects = 0


def _url_da_demo(url) -> bool:
    if not isinstance(url, str):
        return False
    try:
        partes = urlsplit(url)
    except ValueError:
        return False
    return partes.scheme == "https" and partes.netloc == DEMO_HOST


def assert_demo(ex) -> None:
    """Recusa o cliente se qualquer endereço não for exatamente o da demo, ou se houver proxy."""
    api = ex.urls.get("api")
    if (not isinstance(api, dict) or not api or not all(map(_url_da_demo, api.values()))
            or any(getattr(ex, nome, None) for nome in _PROXIES)):
        raise RuntimeError("cliente não está apontado para a Binance Demo; abortando")


@dataclass
class Quote:
    symbol: str
    bid: float
    ask: float
    last: float
    spread_pct: float
    volume_24h_quote: float


def quote(ex, symbol: str) -> Quote:
    t = ex.fetch_ticker(symbol)
    bid, ask = float(t["bid"]), float(t["ask"])
    mid = (bid + ask) / 2
    return Quote(
        symbol=symbol,
        bid=bid,
        ask=ask,
        last=float(t["last"]),
        spread_pct=(ask - bid) / mid * 100 if mid else float("inf"),
        volume_24h_quote=float(t.get("quoteVolume") or 0),
    )


class ErroCorretora(RuntimeError):
    """Falha da corretora, só com o tipo e uma frase em português (nunca a exceção crua do ccxt).

    `incerto=True`: a ordem pode ter chegado à corretora. Quem chama deve reconciliar
    (`buscar_por_id_cliente` ou `consultar_protecao`) antes de tentar de novo.
    """

    def __init__(self, tipo: str, frase: str, incerto: bool = False):
        super().__init__(f"{frase} ({tipo})")
        self.tipo = tipo
        self.incerto = incerto


_FRASES = {  # nome da exceção do ccxt -> frase; vale a classe mais específica
    "OrderNotFound": "ordem não encontrada na corretora",
    "InsufficientFunds": "saldo insuficiente na conta demo",
    "InvalidOrder": "ordem recusada pela corretora",
    "OperationRejected": "operação recusada pela corretora",
    "BadSymbol": "símbolo não aceito pela corretora",
    "BadRequest": "pedido recusado pela corretora",
    "PermissionDenied": "a chave não tem permissão para esta operação",
    "AuthenticationError": "chave de API recusada; confira o .env",
    "RequestTimeout": "a corretora não respondeu a tempo",
    "DDoSProtection": "limite de requisições atingido",
    "NetworkError": "falha de comunicação com a corretora",
    "ExchangeError": "a corretora recusou a operação",
}
_TAXA_PRESUMIDA = Decimal("0.001")  # 0,1%, a taxa cheia do mercado à vista
_FINAIS = {"closed", "canceled", "expired", "rejected"}
_ID_CLIENTE = re.compile(r"[A-Za-z0-9_.:/-]{1,36}")


def _traduzir(e: Exception, envio: bool) -> ErroCorretora:
    """Converte qualquer exceção em `ErroCorretora` usando só os nomes das classes.

    No ccxt, `ExchangeError` é recusa explícita da corretora; o resto (rede, timeout,
    resposta ilegível) não diz se a ordem foi aceita.
    """
    if isinstance(e, ErroCorretora):
        return e
    nomes = [c.__name__ for c in type(e).__mro__]
    frase = next((_FRASES[n] for n in nomes if n in _FRASES), "falha inesperada ao falar com a corretora")
    return ErroCorretora(nomes[0], frase, incerto=envio and "ExchangeError" not in nomes)


def _ao_passo(valor: float, passo: float, arredondamento: str) -> Decimal:
    """Leva `valor` a um múltiplo de `passo` (stepSize ou tickSize)."""
    p = Decimal(str(passo))
    return (Decimal(str(valor)) / p).to_integral_value(rounding=arredondamento) * p


def _texto(d: Decimal) -> str:
    """Decimal sem notação científica nem zeros à direita, como a API espera."""
    s = format(d, "f")
    return s.rstrip("0").rstrip(".") if "." in s else s


class CorretoraDemo:
    """Implementa `agente.tipos.Corretora` na Binance Spot Demo.

    `assert_demo` roda no construtor e de novo antes de cada chamada ao cliente.
    """

    def __init__(self, ex, relogio: Callable[[], datetime] = lambda: datetime.now(timezone.utc)):
        assert_demo(ex)
        self.ex = ex
        self._relogio = relogio  # só para carimbar a cotação
        self._mercados: dict | None = None

    # --- interno ---
    def _chamar(self, funcao: Callable, *args, envio: bool = False):
        """Único caminho até o cliente: confere a demo e traduz qualquer exceção."""
        assert_demo(self.ex)
        try:
            return funcao(*args)
        except Exception as e:
            erro = _traduzir(e, envio)
        # Fora do `except`: assim a exceção crua não fica nem em `__context__`.
        raise erro

    def _ler(self, funcao: Callable, *args, envio: bool = False):
        """Interpreta uma resposta. Com `envio`, a ordem já foi aceita: todo erro é incerto."""
        try:
            return funcao(*args)
        except ErroCorretora as e:
            erro = ErroCorretora(e.tipo, str(e).removesuffix(f" ({e.tipo})"), incerto=envio or e.incerto)
        except Exception:
            erro = ErroCorretora("RespostaInvalida", "resposta da corretora fora do formato esperado", envio)
        raise erro

    def _mercado(self, simbolo: str) -> dict:
        assert_demo(self.ex)
        if not re.fullmatch(r"[A-Z0-9]{2,20}USDT", simbolo):
            raise ErroCorretora("SimboloInvalido", "símbolo deve ter o formato BTCUSDT")
        if self._mercados is None:
            self._mercados = self._chamar(self.ex.load_markets)
        m = self._mercados.get(f"{simbolo.removesuffix('USDT')}/USDT")
        if not m or not m.get("spot"):
            raise ErroCorretora("SimboloInvalido", f"{simbolo} não existe no mercado à vista da demo")
        return m

    def _quantidade(self, mercado: dict, qtd: float) -> Decimal:
        if not math.isfinite(qtd) or qtd < 0:
            raise ErroCorretora("QuantidadeInvalida", "quantidade deve ser um número positivo")
        passo = self._ler(lambda: float(mercado["precision"]["amount"]))
        return _ao_passo(qtd, passo, ROUND_FLOOR)

    @staticmethod
    def _validar_id(id_cliente: str) -> None:
        if not _ID_CLIENTE.fullmatch(id_cliente):
            raise ErroCorretora("IdInvalido", "id_cliente deve ter de 1 a 36 letras, números ou . _ : / -")

    def _buscar_ordem(self, mercado: dict, id_cliente: str) -> dict | None:
        try:
            return self._chamar(self.ex.fetch_order, None, mercado["symbol"], {"clientOrderId": id_cliente})
        except ErroCorretora as e:
            if e.tipo != "OrderNotFound":
                raise
        return None

    def _taxas(self, ordem: dict, mercado: dict, qtd: Decimal) -> tuple[dict[str, Decimal], int | None]:
        """(taxas por moeda, instante do último negócio em ms).

        Vêm dos negócios da ordem. A consulta de ordem da Binance não traz taxas, então
        eles são buscados à parte. Negócios faltando = erro: a taxa nunca é presumida zero.
        """
        def soma(negocios):
            return sum((Decimal(str(n["amount"])) for n in negocios), Decimal(0))

        negocios = ordem.get("trades") or []
        if soma(negocios) != qtd:
            negocios = self._chamar(self.ex.fetch_order_trades, ordem["id"], mercado["symbol"])
            if soma(negocios) != qtd:
                raise ErroCorretora("TaxaDesconhecida", "a corretora ainda não informou todos os negócios da ordem")
        taxas: dict[str, Decimal] = {}
        for n in negocios:
            moeda = n["fee"]["currency"]
            taxas[moeda] = taxas.get(moeda, Decimal(0)) + Decimal(str(n["fee"]["cost"]))
        instantes = [n["timestamp"] for n in negocios if n.get("timestamp")]
        return taxas, max(instantes, default=None)

    def _em_usdt(self, taxas: dict[str, Decimal], mercado: dict, preco: Decimal) -> Decimal:
        total = Decimal(0)
        for moeda, valor in taxas.items():
            if moeda == mercado["base"]:
                total += valor * preco
            elif moeda == "USDT" or not valor:
                total += valor
            else:  # desconto em BNB: converte pela cotação atual, que é uma aproximação
                cotada = self._chamar(self.ex.fetch_ticker, f"{moeda}/USDT")
                total += valor * Decimal(str(cotada["last"]))
        return total

    def _execucao(self, ordem: dict, simbolo: str, mercado: dict, estimar: bool) -> Execucao:
        """Com `estimar`, taxa que não dá para ler vira 0,1% em vez de erro.

        A ordem já executou: sem a estimativa, uma compra ficaria sem stop enquanto a corretora
        não informasse a taxa. O estado `TAXA_ESTIMADA` avisa quem chamou.
        """
        qtd = Decimal(str(ordem["filled"]))
        preco = Decimal(str(ordem["average"]))
        taxas, instante, taxa_usdt = {}, None, None
        try:
            taxas, instante = self._taxas(ordem, mercado, qtd)
        except Exception:
            if not estimar:
                raise
        else:
            try:
                taxa_usdt = self._em_usdt(taxas, mercado, preco)
            except Exception:  # só a conversão falhou: estima também
                pass
        taxa_base = taxas.get(mercado["base"], Decimal(0))
        estimada = taxa_usdt is None
        if estimada:
            assert_demo(self.ex)  # a falha engolida acima não pode ter sido a desta barreira
            taxa = max(taxa_base, qtd * _TAXA_PRESUMIDA)
            taxa_usdt = taxa * preco
            if ordem["side"] == "buy":  # na venda, a taxa sai do USDT recebido
                taxa_base = taxa
        instante = instante or ordem.get("lastUpdateTimestamp") or ordem["timestamp"]
        return Execucao(
            id_ordem=str(ordem["id"]), id_cliente=str(ordem["clientOrderId"]), simbolo=simbolo,
            lado={"buy": "compra", "sell": "venda"}[ordem["side"]],
            qtd=float(qtd), qtd_liquida=float(qtd - taxa_base),
            preco_medio=float(preco), taxa_usdt=float(taxa_usdt),
            em=datetime.fromtimestamp(instante / 1000, timezone.utc),
            estado=TAXA_ESTIMADA if estimada else "executada")

    def _executada(self, ordem: dict, simbolo: str, mercado: dict,
                   estimar: bool = True) -> Execucao | None:
        """Execução de uma ordem encerrada; None se encerrou sem negociar nada."""
        if ordem["status"] not in _FINAIS:
            raise ErroCorretora("OrdemEmAndamento", "a ordem ainda não terminou na corretora", incerto=True)
        return self._execucao(ordem, simbolo, mercado, estimar) if float(ordem["filled"]) > 0 else None

    def _ordem_mercado(self, simbolo: str, lado: str, qtd: float, id_cliente: str) -> Execucao:
        assert_demo(self.ex)
        self._validar_id(id_cliente)
        mercado = self._mercado(simbolo)
        quantidade = self._quantidade(mercado, qtd)
        if not quantidade:
            raise ErroCorretora("QuantidadeInvalida", "quantidade menor que o passo mínimo do par")
        # A Binance só recusa clientOrderId repetido enquanto a ordem anterior está aberta;
        # uma ordem a mercado já executada não impediria a segunda. Por isso a consulta antes.
        if self._buscar_ordem(mercado, id_cliente) is not None:
            raise ErroCorretora("IdRepetido", "já existe ordem com este id_cliente; nada foi enviado")
        ordem = self._chamar(self.ex.create_order, mercado["symbol"], "market", lado, float(quantidade),
                             None, {"clientOrderId": id_cliente}, envio=True)
        # aqui a taxa que falta ainda é erro incerto: quem chama consulta de novo pelo id
        execucao = self._ler(self._executada, ordem, simbolo, mercado, False, envio=True)
        if execucao is None:
            raise ErroCorretora("OrdemNaoExecutada", "a corretora encerrou a ordem sem executar nada")
        return execucao

    def _lista(self, simbolo: str, parametros: dict) -> dict:
        """Consulta uma order list (GET /api/v3/orderList) e confere o símbolo."""
        lista = self._chamar(self.ex.privateGetOrderList, parametros)
        if self._ler(lambda: lista["symbol"]) != simbolo:
            raise ErroCorretora("ProtecaoInvalida", "a proteção consultada é de outro símbolo")
        return lista

    # --- Protocol Corretora ---
    def cotar(self, simbolo: str) -> Cotacao:
        mercado = self._mercado(simbolo)
        q = self._chamar(quote, self.ex, mercado["symbol"])
        return Cotacao(simbolo=simbolo, bid=q.bid, ask=q.ask, ultimo=q.last, spread_pct=q.spread_pct,
                       volume_24h_usd=q.volume_24h_quote, fonte="demo", em=self._relogio())

    def arredondar_qtd(self, simbolo: str, qtd: float) -> float:
        """Arredonda para baixo no passo do par; devolve 0.0 se não chega a um passo."""
        return float(self._quantidade(self._mercado(simbolo), qtd))

    def notional_minimo(self, simbolo: str) -> float:
        mercado = self._mercado(simbolo)
        return self._ler(lambda: float(mercado["limits"]["cost"]["min"]))

    def comprar_mercado(self, simbolo: str, qtd: float, id_cliente: str) -> Execucao:
        return self._ordem_mercado(simbolo, "buy", qtd, id_cliente)

    def vender_mercado(self, simbolo: str, qtd: float, id_cliente: str) -> Execucao:
        return self._ordem_mercado(simbolo, "sell", qtd, id_cliente)

    def proteger_oco(self, simbolo: str, qtd: float, stop: float, alvo: float, id_cliente: str) -> Protecao:
        """Venda OCO: limite no alvo (LIMIT_MAKER) e stop a mercado no stop (STOP_LOSS).

        O ccxt não tem método unificado de OCO para spot; usa a chamada implícita
        `privatePostOrderListOco` (POST /api/v3/orderList/oco). O stop é a mercado para sair
        mesmo com salto de preço. Stop arredonda para cima e alvo para baixo: o risco nunca
        aumenta por arredondamento. `id_cliente` vira listClientOrderId (até 31 caracteres).
        """
        assert_demo(self.ex)
        self._validar_id(f"{id_cliente}-alvo")
        self._validar_id(id_cliente)
        mercado = self._mercado(simbolo)
        quantidade = self._quantidade(mercado, qtd)
        if not (math.isfinite(stop) and math.isfinite(alvo) and 0 < stop < alvo):
            raise ErroCorretora("PrecoInvalido", "é preciso 0 < stop < alvo")
        tick = self._ler(lambda: float(mercado["precision"]["price"]))
        p_stop, p_alvo = _ao_passo(stop, tick, ROUND_CEILING), _ao_passo(alvo, tick, ROUND_FLOOR)
        if not quantidade or p_stop >= p_alvo:
            raise ErroCorretora("OrdemInvalida", "quantidade ou distância entre stop e alvo menor que o passo do par")
        parametros = {
            "symbol": mercado["id"], "side": "SELL", "quantity": _texto(quantidade),
            "listClientOrderId": id_cliente,
            "aboveType": "LIMIT_MAKER", "abovePrice": _texto(p_alvo), "aboveClientOrderId": f"{id_cliente}-alvo",
            "belowType": "STOP_LOSS", "belowStopPrice": _texto(p_stop), "belowClientOrderId": f"{id_cliente}-stop",
        }
        try:
            lista = self._chamar(self.ex.privatePostOrderListOco, parametros, envio=True)
        except ErroCorretora as e:
            if not e.incerto:
                raise
            # Pode ter sido criada: sem conferir, quem chama venderia um saldo já bloqueado.
            lista = self._recuperar_lista(simbolo, id_cliente)
            if lista is None:
                raise
        id_lista = self._ler(lambda: str(lista["orderListId"]), envio=True)
        return Protecao(id_lista=id_lista, qtd=float(quantidade), stop=float(p_stop), alvo=float(p_alvo))

    def _recuperar_lista(self, simbolo: str, id_cliente: str) -> dict | None:
        try:
            lista = self._lista(simbolo, {"origClientOrderId": id_cliente})
        except ErroCorretora:
            return None
        return lista if lista.get("listOrderStatus") == "EXECUTING" else None

    def buscar_protecao(self, simbolo: str, id_cliente: str) -> str | None:
        """id_lista da OCO em andamento com este listClientOrderId.

        None também quando a consulta falha: não prova que a OCO não existe. Antes de vender,
        confira as pernas com `buscar_por_id_cliente`.
        """
        self._validar_id(id_cliente)
        self._mercado(simbolo)
        lista = self._recuperar_lista(simbolo, id_cliente)
        return None if lista is None else self._ler(lambda: str(lista["orderListId"]))

    def consultar_protecao(self, simbolo: str, id_lista: str) -> tuple[str, Execucao | None]:
        """("aberta"|"stop"|"alvo"|"cancelada", execução da venda).

        "cancelada" traz execução quando uma perna vendeu só parte da quantidade antes de
        encerrar: o restante continua na conta, sem proteção.
        """
        mercado = self._mercado(simbolo)
        lista = self._lista(simbolo, {"orderListId": id_lista})
        if lista.get("listOrderStatus") == "EXECUTING":
            return "aberta", None
        if lista.get("listOrderStatus") not in ("ALL_DONE", "REJECT"):
            raise ErroCorretora("RespostaInvalida", "estado da proteção desconhecido")
        for id_ordem in self._ler(lambda: [str(o["orderId"]) for o in lista["orders"]]):
            ordem = self._chamar(self.ex.fetch_order, id_ordem, mercado["symbol"], {})
            execucao = self._ler(self._executada, ordem, simbolo, mercado)
            if execucao is not None:
                if ordem["status"] != "closed":
                    return "cancelada", execucao
                tipo = self._ler(lambda: ordem["info"]["type"])
                return ("alvo" if tipo == "LIMIT_MAKER" else "stop"), execucao
        return "cancelada", None

    def cancelar_protecao(self, simbolo: str, id_lista: str) -> None:
        """Cancela as duas pernas. Lista já encerrada dá erro: consulte o estado antes de vender."""
        assert_demo(self.ex)
        mercado = self._mercado(simbolo)
        self._chamar(self.ex.privateDeleteOrderList,
                     {"symbol": mercado["id"], "orderListId": id_lista}, envio=True)

    def buscar_por_id_cliente(self, simbolo: str, id_cliente: str) -> Execucao | None:
        """Execução da ordem com este id; None se não existe ou se encerrou sem executar nada."""
        mercado = self._mercado(simbolo)
        self._validar_id(id_cliente)
        ordem = self._buscar_ordem(mercado, id_cliente)
        return None if ordem is None else self._ler(self._executada, ordem, simbolo, mercado)


def ping(ex) -> dict:
    server_ms = ex.fetch_time()
    markets = ex.load_markets()
    usdt_pairs = sum(1 for m in markets.values() if m.get("quote") == "USDT" and m.get("spot") and m.get("active"))
    out = {"server_time_ms": server_ms, "usdt_spot_pairs": usdt_pairs}
    if ex.apiKey:
        bal = ex.fetch_balance()
        out["usdt_free"] = bal.get("free", {}).get("USDT")
    else:
        out["usdt_free"] = "sem chave no .env (só dados públicos)"
    return out


def main(argv: list[str]) -> int:
    if not argv or argv[0] not in {"ping", "quote"}:
        print(__doc__)
        return 2
    ex = make_exchange()
    if argv[0] == "ping":
        for k, v in ping(ex).items():
            print(f"{k}: {v}")
    else:
        q = quote(ex, argv[1] if len(argv) > 1 else "BTC/USDT")
        print(f"{q.symbol} bid {q.bid} ask {q.ask} spread {q.spread_pct:.3f}% vol24h {q.volume_24h_quote:,.0f} USDT")
    return 0


def principal(argv: list[str]) -> int:
    """`main` sem traceback: o texto cru do ccxt pode trazer a chave ou a URL assinada."""
    try:
        return main(argv)
    except Exception as e:
        print(f"Erro: {_traduzir(e, envio=False)}", file=sys.stderr)
    return 1


if __name__ == "__main__":
    sys.exit(principal(sys.argv[1:]))
