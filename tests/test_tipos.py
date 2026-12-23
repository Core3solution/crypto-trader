import dataclasses

import pytest

from trader_core import paper
from trader_core.agente import tipos

from .fakes import AGORA, CorretoraFalsa, cotacao, get_json_falso


def falsa(**kw):
    return CorretoraFalsa(cotacoes={"BTCUSDT": cotacao("BTCUSDT", 100.0)}, **kw)


def test_corretora_falsa_satisfaz_o_protocolo():
    assert isinstance(falsa(), tipos.Corretora)
    assert not isinstance(object(), tipos.Corretora)


def test_dataclasses_sao_imutaveis():
    with pytest.raises(dataclasses.FrozenInstanceError):
        cotacao("BTCUSDT", 100.0).bid = 1.0


def test_registra_chamadas_em_ordem():
    c = falsa()
    c.cotar("BTCUSDT")
    c.comprar_mercado("BTCUSDT", 1.0, "ag-1")
    c.proteger_oco("BTCUSDT", 0.999, 90.0, 120.0, "ag-1")
    assert [n for n, _ in c.chamadas] == ["cotar", "comprar_mercado", "proteger_oco"]
    assert c.chamadas[1][1] == ("BTCUSDT", 1.0, "ag-1")


def test_arredonda_quantidade_para_baixo():
    c = falsa(passos={"BTCUSDT": 0.001})
    assert c.arredondar_qtd("BTCUSDT", 0.0019999) == 0.001
    assert c.arredondar_qtd("BTCUSDT", 0.003) == 0.003
    assert c.arredondar_qtd("BTCUSDT", 0.0009) == 0.0


def test_taxa_na_moeda_base_e_busca_por_id():
    c = falsa(taxa_pct=0.1)
    ex = c.comprar_mercado("BTCUSDT", 2.0, "ag-1")
    assert ex.qtd_liquida == pytest.approx(1.998)
    assert ex.taxa_usdt == pytest.approx(2.0 * ex.preco_medio * 0.001)
    assert c.buscar_por_id_cliente("BTCUSDT", "ag-1") == ex
    assert c.buscar_por_id_cliente("BTCUSDT", "ag-2") is None
    with pytest.raises(ValueError):
        c.comprar_mercado("BTCUSDT", 2.0, "ag-1")


def test_falha_antes_e_depois_do_efeito():
    c = falsa()
    c.falhar("comprar_mercado", TimeoutError("caiu"))
    with pytest.raises(TimeoutError):
        c.comprar_mercado("BTCUSDT", 1.0, "ag-1")
    assert c.buscar_por_id_cliente("BTCUSDT", "ag-1") is None
    c.falhar("comprar_mercado", depois=True)
    with pytest.raises(RuntimeError):
        c.comprar_mercado("BTCUSDT", 1.0, "ag-2")
    assert c.buscar_por_id_cliente("BTCUSDT", "ag-2") is not None
    c.comprar_mercado("BTCUSDT", 1.0, "ag-3")  # a falha valia uma vez


def test_estado_da_protecao_programavel():
    c = falsa()
    p = c.proteger_oco("BTCUSDT", 1.0, 90.0, 120.0, "ag-1")
    assert c.consultar_protecao("BTCUSDT", p.id_lista) == ("aberta", None)
    c.programar_protecao("alvo", p.id_lista)
    estado, ex = c.consultar_protecao("BTCUSDT", p.id_lista)
    assert (estado, ex.lado, ex.preco_medio, ex.qtd) == ("alvo", "venda", 120.0, 1.0)
    assert c.consultar_protecao("BTCUSDT", p.id_lista)[1] == ex
    p2 = c.proteger_oco("BTCUSDT", 1.0, 90.0, 120.0, "ag-2")
    c.cancelar_protecao("BTCUSDT", p2.id_lista)
    assert c.consultar_protecao("BTCUSDT", p2.id_lista) == ("cancelada", None)


def test_get_json_falso_registra_urls():
    g = get_json_falso({"ticker/24hr": {"bidPrice": "1"}, "bcdata": OSError("sem rede")})
    assert g("https://x/api/v3/ticker/24hr", {"symbol": "BTCUSDT"}) == {"bidPrice": "1"}
    with pytest.raises(OSError):
        g("https://x/bcdata.sgs.1", {})
    assert g.urls == ["https://x/api/v3/ticker/24hr?symbol=BTCUSDT", "https://x/bcdata.sgs.1"]
    with pytest.raises(AssertionError):
        g("https://x/outra", {})


def test_fixtures(limits, entrada_aprovada, entrada_em_papel):
    assert limits.capital_brl == 500 and limits.mode == "demo"
    assert entrada_aprovada.status == "aprovada"
    assert entrada_aprovada.evidencia.trades_fora_amostra == 40
    assert entrada_em_papel.status == "em_papel"
    assert entrada_em_papel.simbolos == tuple(paper.CANDIDATE["symbols"])
    assert AGORA.tzinfo is not None


def test_buscar_protecao_so_acha_oco_em_andamento():
    c = falsa()
    p = c.proteger_oco("BTCUSDT", 1.0, 90.0, 120.0, "ag-1-p")
    assert c.buscar_protecao("BTCUSDT", "ag-1-p") == p.id_lista
    assert c.buscar_protecao("BTCUSDT", "ag-2-p") is None
    c.cancelar_protecao("BTCUSDT", p.id_lista)
    assert c.buscar_protecao("BTCUSDT", "ag-1-p") is None
