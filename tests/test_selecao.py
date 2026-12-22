import copy
import dataclasses
import json
from datetime import timedelta

import pytest

from trader_core import risk
from trader_core.agente import diario, selecao
from trader_core.agente.tipos import Sinal

from .fakes import AGORA, cotacao

CANDLE = AGORA.replace(hour=0, minute=0) - timedelta(days=1)
ID = "rompimento_diario_regime_btc"


def sinal(simbolo="BTCUSDT", *, estrategia_id=ID, stop=95.0, alvo=115.0, lado="long",
          executavel=True, motivo="", valido_ate=None):
    return Sinal(estrategia_id=estrategia_id, simbolo=simbolo, lado=lado, tipo="major",
                 candle_ts=CANDLE, valido_ate=valido_ate or CANDLE + timedelta(days=2),
                 fechamento=100.0, stop=stop, alvo=alvo, max_barras=10, nota="",
                 executavel=executavel, motivo_nao_executavel=motivo)


def cotacoes_de(*sinais, **volumes):
    return {s.simbolo: cotacao(s.simbolo, 100.0, volume_24h_usd=volumes.get(s.simbolo, 5e8))
            for s in sinais}


def conta(cash=100.0, abertas=()):
    return risk.AccountState(start_equity=100.0, equity=100.0, peak_equity=100.0, cash=cash,
                             open_positions=list(abertas))


@pytest.fixture
def rodar(con, limits, entrada_aprovada):
    def _rodar(sinais, *, cotacoes=None, entradas=None, estado=None, **kw):
        return selecao.selecionar(
            sinais, cotacoes_de(*sinais) if cotacoes is None else cotacoes,
            entradas or [entrada_aprovada], limits, estado or conta(), con, AGORA, **kw)
    return _rodar


def propostas(con):
    return con.execute("SELECT * FROM propostas ORDER BY id").fetchall()


def aprovadas(avs):
    return [a.ficha.simbolo for a in avs if a.eliminada_no_criterio is None]


def test_sem_sinais_devolve_vazio(rodar, con):
    assert rodar([]) == []
    assert propostas(con) == []


def test_aprovada_nos_quatro_criterios(rodar):
    [av] = rodar([sinal()])
    assert av.eliminada_no_criterio is None
    assert av.motivos == ()
    assert av.estrategia_id == ID
    assert av.veredito.passed and av.veredito.sizing.notional > 0
    assert av.ficha.ev_r > 0


def test_em_papel_nao_aprova_nada_e_cita_0_de_30(rodar, entrada_em_papel):
    avs = rodar([sinal("BTCUSDT"), sinal("ETHUSDT")], entradas=[entrada_em_papel])
    assert aprovadas(avs) == []
    assert [a.eliminada_no_criterio for a in avs] == [1, 1]
    assert all("0 de 30" in " ".join(a.motivos) for a in avs)
    assert all(a.veredito is None for a in avs)


def test_estrategia_fora_do_registro_cai_no_criterio_1(rodar):
    [av] = rodar([sinal(estrategia_id="outra")])
    assert av.eliminada_no_criterio == 1
    assert "registro" in av.motivos[0]


def test_nao_executavel_cai_no_criterio_1(rodar):
    [av] = rodar([sinal(executavel=False, motivo="conta à vista não vende a descoberto")])
    assert av.eliminada_no_criterio == 1
    assert av.motivos == ("conta à vista não vende a descoberto",)


def test_short_nunca_chega_ao_risk_gate(rodar, monkeypatch):
    monkeypatch.setattr(risk, "check_order", lambda *a: pytest.fail("short no risk gate"))
    # mesmo um short marcado por engano como executável
    [av] = rodar([sinal(lado="short", stop=105.0, alvo=85.0)])
    assert av.eliminada_no_criterio == 1


def test_sinal_vencido(rodar):
    [av] = rodar([sinal(valido_ate=AGORA - timedelta(seconds=1))])
    assert av.eliminada_no_criterio == 1
    assert av.motivos == ("sinal vencido",)


def test_sinal_no_limite_da_validade_passa(rodar):
    assert aprovadas(rodar([sinal(valido_ate=AGORA)])) == ["BTCUSDT"]


def test_sem_cotacao_cai_no_criterio_1_e_vai_ao_diario(rodar, con):
    [av] = rodar([sinal()], cotacoes={})
    assert av.eliminada_no_criterio == 1
    assert av.motivos == ("sem cotação",)
    assert av.ficha.sinal.simbolo == "BTCUSDT"
    assert av.ficha.rr_liquido is None and av.ficha.ev_r is None
    assert av.ficha.avisos == ("sem cotação",)
    json.dumps([av.ficha.entrada, av.ficha.cotacao.spread_pct], allow_nan=False)
    assert propostas(con)[0]["criterio_eliminatorio"] == 1


def test_sem_taxa_de_acerto_cai_no_criterio_2(rodar, entrada_aprovada):
    evidencia = dataclasses.replace(entrada_aprovada.evidencia, taxa_acerto=None)
    entrada = dataclasses.replace(entrada_aprovada, evidencia=evidencia)
    [av] = rodar([sinal()], entradas=[entrada])
    assert av.eliminada_no_criterio == 2
    assert "sem estimativa de acerto" in av.motivos[0]


def test_ev_negativo_cai_no_criterio_2_com_o_valor(rodar):
    [av] = rodar([sinal(alvo=102.0)])
    assert av.eliminada_no_criterio == 2
    assert f"{av.ficha.ev_r:.2f}" in av.motivos[0]


def test_posicao_aberta_no_simbolo_cai_no_criterio_3(rodar):
    [av] = rodar([sinal()], estado=conta(abertas=[("BTCUSDT", "major", 10.0)]))
    assert av.eliminada_no_criterio == 3
    assert "posição" in av.motivos[0]
    assert av.veredito is None


def test_sinal_ja_operado_cai_no_criterio_3(rodar, con):
    s = sinal()
    trade = diario.abrir_trade(con, None, s, 0.1, 1.0, "ag-1", AGORA)
    diario.cancelar_trade(con, trade, "teste")
    [av] = rodar([s])
    assert av.eliminada_no_criterio == 3
    assert "já foi operado" in av.motivos[0]


def test_bloqueio_do_gate_e_criterio_4_com_veredito(rodar):
    estado = conta()
    estado.trades_today = 5
    [av] = rodar([sinal()], estado=estado)
    assert av.eliminada_no_criterio == 4
    assert av.veredito is not None and not av.veredito.passed
    assert av.motivos == tuple(av.veredito.reasons)


def test_segunda_proposta_bloqueia_quando_a_primeira_consome_a_reserva(rodar):
    primeira, segunda = rodar([sinal("BTCUSDT"), sinal("ETHUSDT")], estado=conta(cash=50.0))
    assert primeira.eliminada_no_criterio is None
    assert primeira.veredito.sizing.decided_by == "min_cash_reserve_pct"
    assert segunda.eliminada_no_criterio == 4
    assert any("reserva" in m for m in segunda.motivos)


def test_acumula_notional_taxa_posicao_e_trade_na_copia(rodar, limits, monkeypatch):
    vistos = []
    real = risk.check_order

    def espiao(lim, estado, ordem):
        vistos.append((copy.deepcopy(estado), ordem))
        return real(lim, estado, ordem)

    monkeypatch.setattr(risk, "check_order", espiao)
    avs = rodar([sinal("BTCUSDT"), sinal("ETHUSDT")])
    n = avs[0].veredito.sizing.notional
    antes, ordem = vistos[0]
    depois, _ = vistos[1]
    assert depois.cash == pytest.approx(antes.cash - n * (1 + limits.fees["taker_pct"] / 100))
    assert depois.open_positions == [("BTCUSDT", "major", n)]
    assert depois.trades_today == antes.trades_today + 1
    assert (ordem.side, ordem.qty, ordem.now) == ("long", None, AGORA)
    assert ordem.entry == avs[0].ficha.entrada
    assert ordem.volume_24h_usd == avs[0].ficha.cotacao.volume_24h_usd


def test_dois_sinais_do_mesmo_simbolo_so_um_aprovado(rodar, entrada_aprovada):
    outra = dataclasses.replace(entrada_aprovada, id="outra")
    avs = rodar([sinal(), sinal(estrategia_id="outra")], entradas=[entrada_aprovada, outra])
    assert [a.eliminada_no_criterio for a in avs] == [None, 4]


def test_estado_original_intacto(rodar):
    estado = conta(abertas=[("BNBUSDT", "major", 10.0)])
    antes = copy.deepcopy(estado)
    assert len(aprovadas(rodar([sinal("BTCUSDT"), sinal("ETHUSDT")], estado=estado))) == 2
    assert estado == antes


def test_ordenacao_por_viabilidade(rodar, monkeypatch):
    chamadas = []
    real = risk.check_order
    monkeypatch.setattr(risk, "check_order",
                        lambda *a: chamadas.append(a[2].symbol) or real(*a))
    sinais = [sinal("ADAUSDT", alvo=112.0), sinal("BNBUSDT", alvo=120.0),
              sinal("ETHUSDT"), sinal("BTCUSDT"), sinal("SOLUSDT")]
    avs = rodar(sinais, cotacoes=cotacoes_de(*sinais, SOLUSDT=9e8), maximo=5)
    # ev_r primeiro; empate: volume; novo empate: símbolo
    assert chamadas == ["BNBUSDT", "SOLUSDT", "BTCUSDT", "ETHUSDT", "ADAUSDT"]
    assert aprovadas(avs) == ["BNBUSDT", "SOLUSDT", "BTCUSDT"]


def test_no_maximo_tres_e_o_resto_nem_passa_pelo_gate(rodar, monkeypatch):
    chamadas = []
    real = risk.check_order
    monkeypatch.setattr(risk, "check_order",
                        lambda *a: chamadas.append(a[2].symbol) or real(*a))
    avs = rodar([sinal(s) for s in ("BTCUSDT", "ETHUSDT", "SOLUSDT", "BNBUSDT")])
    assert aprovadas(avs) == ["BNBUSDT", "BTCUSDT", "ETHUSDT"]
    assert avs[-1].eliminada_no_criterio == 4
    assert avs[-1].motivos == ("limite de 3 propostas por rodada",)
    assert avs[-1].veredito is None
    assert len(chamadas) == 3


def test_maximo_configuravel(rodar):
    avs = rodar([sinal("BTCUSDT"), sinal("ETHUSDT")], maximo=1)
    assert aprovadas(avs) == ["BTCUSDT"]
    assert avs[1].motivos == ("limite de 1 propostas por rodada",)


def test_retorno_aprovadas_primeiro_e_tudo_no_diario(rodar, con):
    sinais = [sinal("ETHUSDT", executavel=False, motivo="x"), sinal("SOLUSDT", alvo=102.0),
              sinal("ADAUSDT", executavel=False, motivo="x"), sinal("BTCUSDT")]
    avs = rodar(sinais)
    assert [(a.ficha.simbolo, a.eliminada_no_criterio) for a in avs] == [
        ("BTCUSDT", None), ("ADAUSDT", 1), ("ETHUSDT", 1), ("SOLUSDT", 2)]
    linhas = propostas(con)
    assert [p["simbolo"] for p in linhas] == ["BTCUSDT", "ADAUSDT", "ETHUSDT", "SOLUSDT"]
    assert [p["resultado"] for p in linhas] == ["aprovada"] + ["eliminada"] * 3
    assert linhas[0]["notional"] == pytest.approx(avs[0].veredito.sizing.notional)
