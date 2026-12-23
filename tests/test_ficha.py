"""Testes da ficha de um ativo (`agente/ficha.py`). Função pura: sem rede, sem disco."""
from datetime import timedelta

import pytest

from trader_core import risk
from trader_core.agente import ficha
from trader_core.agente.tipos import Sinal

from .fakes import AGORA, cotacao


def sinal(stop=95.0, alvo=110.0, *, simbolo="BTCUSDT", tipo="major", lado="long",
          executavel=True, motivo=""):
    return Sinal(estrategia_id="rompimento_diario_regime_btc", simbolo=simbolo, lado=lado,
                 tipo=tipo, candle_ts=AGORA - timedelta(hours=1),
                 valido_ate=AGORA + timedelta(hours=1), fechamento=100.0, stop=stop,
                 alvo=alvo, max_barras=10, nota="teste", executavel=executavel,
                 motivo_nao_executavel=motivo)


def test_rr_liquido_igual_ao_de_risk(limits, entrada_aprovada):
    c = cotacao("BTCUSDT", 100.0)
    f = ficha.montar("BTCUSDT", c, sinal(), entrada_aprovada, limits)
    risco = risk.risk_per_unit(limits, c.ask, 95.0, "major")
    ganho = risk.reward_per_unit(limits, c.ask, 110.0, "major")
    assert f.risco_unit == pytest.approx(risco)
    assert f.ganho_unit == pytest.approx(ganho)
    assert f.rr_liquido == pytest.approx(ganho / risco)


def test_rr_none_quando_risco_nao_positivo(limits, entrada_aprovada, monkeypatch):
    # Com preços positivos o risco real nunca é <= 0; forçamos o caso para cobrir o ramo.
    monkeypatch.setattr(risk, "risk_per_unit", lambda *a, **k: 0.0)
    c = cotacao("BTCUSDT", 100.0)
    f = ficha.montar("BTCUSDT", c, sinal(), entrada_aprovada, limits)
    assert f.rr_liquido is None
    assert f.ev_r is None


def test_entrada_e_ask(limits):
    c = cotacao("BTCUSDT", 100.0, bid=99.9, ask=100.1)
    f = ficha.montar("BTCUSDT", c, None, None, limits)
    assert f.entrada == 100.1
    assert f.simbolo == "BTCUSDT"
    assert f.tipo == "major"
    assert f.cotacao is c


def test_sem_sinal_so_preco_spread_e_volume(limits):
    c = cotacao("BTCUSDT", 100.0)
    f = ficha.montar("BTCUSDT", c, None, None, limits)
    assert f.sinal is None
    assert f.stop is None and f.alvo is None
    assert f.risco_unit is None and f.ganho_unit is None and f.rr_liquido is None
    assert f.p_acerto is None and f.ev_r is None
    assert f.avisos == ()


def test_sem_sinal_avisa_spread_e_volume(limits):
    c = cotacao("BTCUSDT", 100.0, bid=100.0, ask=100.5, volume_24h_usd=1e6)
    f = ficha.montar("BTCUSDT", c, None, None, limits)
    assert len(f.avisos) == 2
    assert any("spread" in a for a in f.avisos)
    assert any("volume" in a for a in f.avisos)


def test_ev_r_usa_p_e_rr(limits, entrada_aprovada):
    c = cotacao("BTCUSDT", 100.0)
    f = ficha.montar("BTCUSDT", c, sinal(), entrada_aprovada, limits)
    assert f.p_acerto == 0.5
    assert f.ev_r == pytest.approx(0.5 * f.rr_liquido - 0.5)


def test_ev_r_none_sem_p(limits, entrada_em_papel):
    c = cotacao("BTCUSDT", 100.0)
    f = ficha.montar("BTCUSDT", c, sinal(), entrada_em_papel, limits)
    assert f.p_acerto is None
    assert f.ev_r is None
    assert f.rr_liquido is not None


def test_ev_r_none_sem_entrada_registrada(limits):
    c = cotacao("BTCUSDT", 100.0)
    f = ficha.montar("BTCUSDT", c, sinal(), None, limits)
    assert f.p_acerto is None and f.ev_r is None


def test_sem_estimativa_de_acerto_so_com_sinal(limits, entrada_em_papel):
    c = cotacao("BTCUSDT", 100.0)
    com = ficha.montar("BTCUSDT", c, sinal(), entrada_em_papel, limits)
    sem = ficha.montar("BTCUSDT", c, None, entrada_em_papel, limits)
    assert any("sem estimativa de acerto" in a for a in com.avisos)
    assert not any("sem estimativa de acerto" in a for a in sem.avisos)


def test_aviso_spread_acima_do_limite(limits, entrada_aprovada):
    c = cotacao("BTCUSDT", 100.0, bid=100.0, ask=100.5)
    f = ficha.montar("BTCUSDT", c, sinal(), entrada_aprovada, limits)
    assert any("spread" in a for a in f.avisos)


def test_sem_aviso_de_spread_dentro_do_limite(limits, entrada_aprovada):
    c = cotacao("BTCUSDT", 100.0)  # spread de ~0,02%
    f = ficha.montar("BTCUSDT", c, sinal(), entrada_aprovada, limits)
    assert not any("spread" in a for a in f.avisos)


def test_aviso_volume_abaixo_do_minimo(limits, entrada_aprovada):
    c = cotacao("BTCUSDT", 100.0, volume_24h_usd=1e6)  # major exige 5 milhões
    f = ficha.montar("BTCUSDT", c, sinal(), entrada_aprovada, limits)
    assert any("volume" in a for a in f.avisos)


def test_sem_aviso_de_volume_no_minimo(limits, entrada_aprovada):
    c = cotacao("BTCUSDT", 100.0, volume_24h_usd=5_000_000)
    f = ficha.montar("BTCUSDT", c, sinal(), entrada_aprovada, limits)
    assert not any("volume" in a for a in f.avisos)


def test_aviso_sinal_nao_executavel_com_motivo(limits, entrada_aprovada):
    c = cotacao("BTCUSDT", 100.0)
    s = sinal(executavel=False, motivo="conta à vista não vende a descoberto")
    f = ficha.montar("BTCUSDT", c, s, entrada_aprovada, limits)
    assert any("não vende a descoberto" in a for a in f.avisos)


def test_sem_aviso_quando_sinal_executavel(limits, entrada_aprovada):
    c = cotacao("BTCUSDT", 100.0)
    f = ficha.montar("BTCUSDT", c, sinal(), entrada_aprovada, limits)
    assert not any("executável" in a or "descoberto" in a for a in f.avisos)


def test_aviso_preco_ja_abaixo_do_stop(limits, entrada_aprovada):
    c = cotacao("BTCUSDT", 94.0)  # ask 94,0094 <= stop 95
    f = ficha.montar("BTCUSDT", c, sinal(), entrada_aprovada, limits)
    assert any("stop" in a for a in f.avisos)


def test_aviso_preco_ja_acima_do_alvo(limits, entrada_aprovada):
    c = cotacao("BTCUSDT", 111.0)  # ask >= alvo 110
    f = ficha.montar("BTCUSDT", c, sinal(), entrada_aprovada, limits)
    assert any("alvo" in a for a in f.avisos)


def test_sem_aviso_de_preco_entre_stop_e_alvo(limits, entrada_aprovada):
    c = cotacao("BTCUSDT", 100.0)
    f = ficha.montar("BTCUSDT", c, sinal(), entrada_aprovada, limits)
    assert not any("stop" in a or "alvo" in a for a in f.avisos)


def test_custo_ida_volta_major(limits, entrada_aprovada):
    f = ficha.montar("BTCUSDT", cotacao("BTCUSDT", 100.0), None, None, limits)
    esperado = 2 * (limits.fees["taker_pct"] + limits.assumed_slippage_pct["major"])
    assert f.custo_ida_volta_pct == pytest.approx(esperado)


def test_meme_x_major_muda_custo_e_rr(limits, entrada_aprovada):
    btc = ficha.montar("BTCUSDT", cotacao("BTCUSDT", 100.0), sinal(), entrada_aprovada, limits)
    doge = ficha.montar("DOGEUSDT", cotacao("DOGEUSDT", 100.0, volume_24h_usd=5e8),
                        sinal(simbolo="DOGEUSDT", tipo="meme"), entrada_aprovada, limits)
    assert doge.tipo == "meme"
    assert doge.custo_ida_volta_pct > btc.custo_ida_volta_pct
    assert doge.custo_ida_volta_pct == pytest.approx(
        2 * (limits.fees["taker_pct"] + limits.assumed_slippage_pct["meme"]))
    assert doge.rr_liquido != pytest.approx(btc.rr_liquido)
