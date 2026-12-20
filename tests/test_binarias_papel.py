import math

import numpy as np
import pytest

from trader_core import binarias_papel as bp

MIN = 60_000


def _times(n, start=0):
    return np.arange(n, dtype=np.int64) * MIN + start


def test_rsi_extremos():
    subindo = np.linspace(100, 200, 60)
    descendo = np.linspace(200, 100, 60)
    assert bp.rsi_wilder(subindo)[-1] > 95
    assert bp.rsi_wilder(descendo)[-1] < 5


def test_rsi_e_causal():
    c = np.cumsum(np.random.default_rng(1).normal(0, 1, 300)) + 1000
    r1 = bp.rsi_wilder(c)
    c2 = c.copy()
    c2[200:] += 50
    r2 = bp.rsi_wilder(c2)
    np.testing.assert_allclose(r1[:200], r2[:200])


def _serie_com_queda(n=160, queda_em=100):
    c = np.full(n, 100.0)
    c[:queda_em] += np.tile([0.01, -0.01], queda_em // 2)
    c[queda_em:queda_em + 5] = [99, 98, 97, 96, 95]
    c[queda_em + 5:] = 95.0
    return c


def test_aposta_em_alta_depois_de_queda_forte():
    c = _serie_com_queda()
    t = _times(len(c))
    apostas = bp.encontrar_apostas(t, c, inicio_ms=0)
    assert apostas, "esperava ao menos uma aposta"
    a = apostas[0]
    assert a.direcao == 1
    i = int(a.sinal_ms // MIN)
    assert a.entrada_ms == t[i + bp.ATRASO_MIN]
    assert a.vencimento_ms == t[i + bp.ATRASO_MIN + bp.VENCIMENTO_MIN]
    assert a.preco_entrada == c[i + 1]
    assert a.preco_saida == c[i + 16]


def test_ignora_aquecimento_do_rsi():
    c = np.r_[np.linspace(100, 90, 10), np.full(200, 90.0) + np.tile([0.01, -0.01], 100)]
    apostas = bp.encontrar_apostas(_times(len(c)), c, inicio_ms=0)
    assert all(a.sinal_ms >= bp.AQUECIMENTO_CANDLES * MIN for a in apostas)


def test_resultado_ganho_perda_empate():
    assert bp.resultado(1, 100, 101) == "ganho"
    assert bp.resultado(1, 100, 99) == "perda"
    assert bp.resultado(-1, 100, 99) == "ganho"
    assert bp.resultado(-1, 100, 100) == "empate"


def test_apostas_nao_se_sobrepoem():
    rng = np.random.default_rng(7)
    c = np.cumsum(rng.normal(0, 3, 5000)) + 3000
    t = _times(len(c))
    apostas = bp.encontrar_apostas(t, c, inicio_ms=0)
    assert len(apostas) > 5
    for a, b in zip(apostas, apostas[1:]):
        assert b.entrada_ms >= a.vencimento_ms


def test_ignora_sinais_antes_do_inicio_e_sem_vencimento():
    rng = np.random.default_rng(3)
    c = np.cumsum(rng.normal(0, 3, 3000)) + 3000
    t = _times(len(c))
    inicio = t[1500]
    apostas = bp.encontrar_apostas(t, c, inicio_ms=inicio)
    assert all(a.sinal_ms >= inicio for a in apostas)
    assert all(a.vencimento_ms <= t[-1] for a in apostas)


def test_pula_buraco_nos_candles():
    c = _serie_com_queda()
    t = _times(len(c))
    t[110:] += 10 * MIN  # buraco de 10 min dentro da janela da aposta
    apostas = bp.encontrar_apostas(t, c, inicio_ms=0)
    assert apostas, "depois do buraco ainda ha sinais validos"
    for a in apostas:
        assert a.vencimento_ms - a.sinal_ms == 16 * MIN
        assert not (a.sinal_ms < t[110] <= a.vencimento_ms)


def test_resumo_pnl_e_empate():
    A = bp.Aposta
    apostas = [A(0, 1, 0, 0, 1.0, 2.0, "ganho"), A(0, 1, 0, 0, 1.0, 0.5, "perda"),
               A(0, 1, 0, 0, 1.0, 1.0, "empate")]
    r = bp.resumir(apostas)
    assert (r["ganhos"], r["perdas"], r["empates"]) == (1, 1, 1)
    assert r["acerto"] == pytest.approx(0.5)
    assert r["pnl_brl"] == pytest.approx(bp.STAKE_BRL * bp.PAYOUT - bp.STAKE_BRL)
    assert r["empate_minimo"] == pytest.approx(1 / 1.8)


def test_wilson():
    lo, hi = bp.wilson(58, 100)
    assert lo < 0.58 < hi
    assert hi - lo == pytest.approx(2 * 1.96 * math.sqrt(0.58 * 0.42 / 100), rel=0.1)
    assert bp.wilson(0, 0) == (0.0, 1.0)


def test_parametros_congelados():
    assert (bp.SIMBOLO, bp.RSI_N, bp.RSI_BAIXO, bp.RSI_ALTO) == ("ETHUSDT", 14, 20, 80)
    assert (bp.VENCIMENTO_MIN, bp.ATRASO_MIN, bp.PAYOUT) == (15, 1, 0.80)
