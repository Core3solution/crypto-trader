"""Testes do comando `revisar`: previsto x realizado a partir do diário (T11)."""
from datetime import datetime, timedelta, timezone
import itertools

import pytest

from trader_core.agente import diario, revisao
from trader_core.agente.tipos import (
    Avaliacao, EntradaEstrategia, EvidenciaEstrategia, Execucao, Ficha, Sinal,
)

from .fakes import AGORA, cotacao

UTC = timezone.utc
_seq = itertools.count()


def entrada(id_="e1", taxa=0.5, expectativa=0.3):
    return EntradaEstrategia(
        id=id_, descricao="teste", classe="breakout", parametros={}, intervalo="1d",
        composicao="simples", regime_dias=0, simbolos=("BTCUSDT",), historico_desde="2023-01-01",
        lados_executaveis=("long",), status="aprovada",
        evidencia=EvidenciaEstrategia(
            tipo="papel", onde="x", inicio="2026-01-01", trades_fora_amostra=40,
            expectativa_r=expectativa, taxa_acerto=taxa, profit_factor=1.5,
            drawdown_max_pct=8.0, atualizado_em="2026-12-21"))


@pytest.fixture
def conta(con):
    diario.iniciar_conta(con, 500.0, 5.0, "teste", AGORA)  # capital de 100 USDT
    return con


def fechar(con, *, estrategia="e1", simbolo="BTCUSDT", pnl=1.0, quando=AGORA, motivo="alvo",
           planejada=100.0, executada=100.0, taxa=0.0):
    """Trade completo (1 unidade, risco planejado 1.0 USDT, para r = pnl) fechado em `quando`."""
    n = next(_seq)
    sinal = Sinal(estrategia_id=estrategia, simbolo=simbolo, lado="long", tipo="major",
                  candle_ts=datetime(2020, 1, 1, tzinfo=UTC) + timedelta(hours=n),
                  valido_ate=AGORA, fechamento=planejada, stop=95.0, alvo=115.0, max_barras=10,
                  nota="", executavel=True)
    tid = diario.abrir_trade(con, None, sinal, 1.0, 1.0, f"ag-t{n}", quando - timedelta(hours=1))
    diario.confirmar_entrada(con, tid, Execucao(
        id_ordem=str(n), id_cliente=f"ag-t{n}", simbolo=simbolo, lado="compra", qtd=1.0,
        qtd_liquida=1.0, preco_medio=executada, taxa_usdt=0.0,
        em=quando - timedelta(hours=1), estado="executada"), None)
    saida = executada + pnl + taxa  # pnl = (saída - entrada) - taxas
    diario.fechar_trade(con, tid, Execucao(
        id_ordem=f"s{n}", id_cliente=f"ag-t{n}-s", simbolo=simbolo, lado="venda", qtd=1.0,
        qtd_liquida=1.0, preco_medio=saida, taxa_usdt=taxa, em=quando, estado="executada"),
        motivo, None, None)
    return tid


def proposta(con, motivos, *, resultado="eliminada", criterio=1, em=AGORA, estrategia="e1"):
    """Grava uma proposta direto pelo módulo do diário, com a lista de motivos pedida."""
    ficha = Ficha(simbolo="BTCUSDT", tipo="major", cotacao=cotacao("BTCUSDT", 100.0), sinal=None,
                  entrada=100.0, stop=None, alvo=None, risco_unit=None, ganho_unit=None,
                  custo_ida_volta_pct=0.2, rr_liquido=None, p_acerto=None, ev_r=None, avisos=())
    av = Avaliacao(ficha=ficha, estrategia_id=estrategia,
                   eliminada_no_criterio=None if resultado == "aprovada" else criterio,
                   motivos=tuple(motivos), veredito=None)
    return diario.registrar_avaliacao(con, av, em)


def varios(con, n, **kw):
    for _ in range(n):
        fechar(con, **kw)


def textos(obj):
    """Todas as strings contidas no resultado, em qualquer profundidade."""
    if isinstance(obj, str):
        yield obj
    elif isinstance(obj, dict):
        for k, v in obj.items():
            yield from textos(k)
            yield from textos(v)
    elif isinstance(obj, (list, tuple)):
        for v in obj:
            yield from textos(v)


# --- diário vazio e amostra ---

def test_diario_vazio_nao_levanta_erro(conta):
    res = revisao.revisar(conta, [entrada()], None)
    assert res["trades_fechados"] == 0
    assert res["abertos"] == 0
    assert res["amostra_suficiente"] is False
    assert res["conclusao"] == "amostra insuficiente, sem conclusão"
    assert res["slippage_medio_pct"] is None
    assert res["por_estrategia"] == {}
    assert res["bloqueios"] == {}
    assert res["saidas"] == {}
    assert res["metricas"]["trades"] == 0
    assert res["metricas"]["drawdown_max_pct"] == 0.0


def test_com_29_trades_nao_conclui(conta):
    varios(conta, 29, pnl=1.0)
    res = revisao.revisar(conta, [entrada()], None)
    assert res["trades_fechados"] == 29
    assert res["amostra_suficiente"] is False
    assert res["conclusao"] == "amostra insuficiente, sem conclusão"


def test_com_30_trades_ganhos_dentro_dos_criterios(conta):
    varios(conta, 30, pnl=1.0)
    res = revisao.revisar(conta, [entrada()], None)
    assert res["amostra_suficiente"] is True
    assert res["conclusao"] == "dentro dos critérios"


def test_expectativa_negativa_fora_dos_criterios(conta):
    varios(conta, 10, pnl=1.0)
    varios(conta, 20, pnl=-1.0, motivo="stop")
    res = revisao.revisar(conta, [entrada()], None)
    assert res["metricas"]["expectancy_r"] < 0
    assert res["conclusao"] == "fora dos critérios"


def test_drawdown_acima_de_15_fora_dos_criterios(conta):
    # capital 100 USDT: sobe para 150 e cai para 125 -> DD de 16,7%, mesmo com PF e expectativa bons
    varios(conta, 10, pnl=5.0)
    fechar(conta, pnl=-25.0, motivo="stop")
    varios(conta, 19, pnl=1.0)
    res = revisao.revisar(conta, [entrada()], None)
    assert res["metricas"]["profit_factor"] >= 1.3
    assert res["metricas"]["expectancy_r"] > 0
    assert res["metricas"]["drawdown_max_pct"] > 15
    assert res["conclusao"] == "fora dos critérios"


def test_pf_abaixo_de_1_3_fora_dos_criterios(conta):
    # expectativa positiva e DD baixo (12%), mas PF = 16/14 ≈ 1,14
    varios(conta, 16, pnl=1.0)
    varios(conta, 14, pnl=-1.0, motivo="stop")
    res = revisao.revisar(conta, [entrada()], None)
    assert res["metricas"]["expectancy_r"] > 0
    assert res["metricas"]["profit_factor"] == pytest.approx(16 / 14)
    assert res["metricas"]["drawdown_max_pct"] < 15
    assert res["conclusao"] == "fora dos critérios"


# --- métricas, desde e abertos ---

def test_metricas_usam_trade_stats_e_drawdown(conta):
    fechar(conta, pnl=2.0, quando=AGORA + timedelta(hours=1))
    fechar(conta, pnl=-1.0, quando=AGORA + timedelta(hours=2), motivo="stop")
    res = revisao.revisar(conta, [], None)
    m = res["metricas"]
    assert m["trades"] == 2
    assert m["win_rate"] == pytest.approx(0.5)
    assert m["expectancy_r"] == pytest.approx(0.5)
    assert m["profit_factor"] == pytest.approx(2.0)
    assert m["net_pnl"] == pytest.approx(1.0)
    # curva: 100 -> 102 -> 101; pico 102; DD = 1/102
    assert m["drawdown_max_pct"] == pytest.approx(1 / 102 * 100)


def test_desde_filtra_por_fechado_em(conta):
    fechar(conta, pnl=1.0, quando=AGORA - timedelta(days=2))
    fechar(conta, pnl=1.0, quando=AGORA)
    res = revisao.revisar(conta, [], AGORA - timedelta(days=1))
    assert res["trades_fechados"] == 1
    assert revisao.revisar(conta, [], None)["trades_fechados"] == 2


def test_desde_sem_fuso_levanta_erro(conta):
    with pytest.raises(ValueError):
        revisao.revisar(conta, [], datetime(2026, 12, 1))


def test_abertos_conta_aberto_e_enviando(conta):
    fechar(conta)
    s = Sinal(estrategia_id="e1", simbolo="ETHUSDT", lado="long", tipo="major",
              candle_ts=AGORA - timedelta(days=5), valido_ate=AGORA, fechamento=50.0,
              stop=45.0, alvo=60.0, max_barras=5, nota="", executavel=True)
    diario.abrir_trade(conta, None, s, 1.0, 1.0, "ag-env", AGORA)  # enviando
    tid = diario.abrir_trade(conta, None, Sinal(**{**s.__dict__, "simbolo": "SOLUSDT"}),
                             1.0, 1.0, "ag-ab", AGORA)
    diario.confirmar_entrada(conta, tid, Execucao(
        id_ordem="1", id_cliente="ag-ab", simbolo="SOLUSDT", lado="compra", qtd=1.0,
        qtd_liquida=1.0, preco_medio=50.0, taxa_usdt=0.0, em=AGORA, estado="executada"), None)
    res = revisao.revisar(conta, [], None)
    assert res["abertos"] == 2
    assert res["trades_fechados"] == 1


# --- slippage ---

def test_slippage_medio_planejado_x_executado(conta):
    fechar(conta, planejada=100.0, executada=100.5)   # +0,5%
    fechar(conta, planejada=200.0, executada=199.0)   # -0,5%
    fechar(conta, planejada=100.0, executada=101.0)   # +1%
    res = revisao.revisar(conta, [], None)
    assert res["slippage_medio_pct"] == pytest.approx((0.5 - 0.5 + 1.0) / 3)


def test_slippage_none_sem_entrada_executada(conta):
    s = Sinal(estrategia_id="e1", simbolo="BTCUSDT", lado="long", tipo="major",
              candle_ts=AGORA, valido_ate=AGORA, fechamento=100.0, stop=95.0, alvo=115.0,
              max_barras=None, nota="", executavel=True)
    diario.abrir_trade(conta, None, s, 1.0, 1.0, "ag-x", AGORA)  # só enviando
    assert revisao.revisar(conta, [], None)["slippage_medio_pct"] is None


# --- previsto x realizado ---

def test_por_estrategia_previsto_x_realizado(conta):
    fechar(conta, estrategia="e1", pnl=2.0)
    fechar(conta, estrategia="e1", pnl=-1.0, motivo="stop")
    fechar(conta, estrategia="e2", pnl=-1.0, motivo="stop")
    res = revisao.revisar(conta, [entrada("e1", taxa=0.6, expectativa=0.4)], None)
    e1 = res["por_estrategia"]["e1"]
    assert e1["previsto"] == {"taxa_acerto": 0.6, "expectativa_r": 0.4}
    assert e1["realizado"]["trades"] == 2
    assert e1["realizado"]["taxa_acerto"] == pytest.approx(0.5)
    assert e1["realizado"]["expectativa_r"] == pytest.approx(0.5)
    e2 = res["por_estrategia"]["e2"]
    assert e2["previsto"] == {"taxa_acerto": None, "expectativa_r": None}  # sem entrada no registro
    assert e2["realizado"]["trades"] == 1


# --- bloqueios e saídas ---

def test_bloqueios_agrupados_e_ordenados(conta):
    proposta(conta, ["R:R 1.20 abaixo do mínimo"], resultado="bloqueada", criterio=4)
    proposta(conta, ["R:R 1.50 abaixo do mínimo"], resultado="bloqueada", criterio=4)
    proposta(conta, ["R:R 1.10 abaixo do mínimo"], resultado="bloqueada", criterio=4)
    proposta(conta, ["spread 0.9% acima do máximo", "sem evidência"], resultado="eliminada")
    proposta(conta, ["motivo raro"], resultado="eliminada")
    proposta(conta, [], resultado="aprovada", criterio=None)  # aprovada não conta
    res = revisao.revisar(conta, [], None)
    contagem = list(res["bloqueios"].items())
    assert contagem[0] == ("R:R depois de taxas abaixo do mínimo", 3)
    assert dict(contagem)["spread acima do máximo"] == 1
    assert dict(contagem)["sem evidência"] == 1
    assert dict(contagem)["motivo raro"] == 1
    assert [v for _, v in contagem] == sorted([v for _, v in contagem], reverse=True)


def test_saidas_contadas_por_motivo(conta):
    fechar(conta, motivo="alvo")
    fechar(conta, motivo="stop", pnl=-1.0)
    fechar(conta, motivo="stop", pnl=-1.0)
    fechar(conta, motivo="tempo")
    res = revisao.revisar(conta, [], None)
    assert res["saidas"] == {"stop": 2, "alvo": 1, "tempo": 1}


# --- sem sugestão de mudança ---

def test_resultado_nunca_sugere_mudar_parametro_ou_limite(conta):
    varios(conta, 30, pnl=1.0)
    varios(conta, 2, pnl=-5.0, motivo="stop")
    proposta(conta, ["drawdown máximo atingido: 20%"], resultado="bloqueada", criterio=4)
    res = revisao.revisar(conta, [entrada()], None)
    assert set(res) == {"trades_fechados", "abertos", "amostra_suficiente", "conclusao",
                        "metricas", "slippage_medio_pct", "por_estrategia", "bloqueios", "saidas"}
    for texto in textos(res):
        for proibido in ("aument", "afroux", "ajust"):
            assert proibido not in texto.lower(), texto
