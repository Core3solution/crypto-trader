import numpy as np
import pytest

from trader_core import maquina_tempo as mt

MIN = 60_000
DIA = 1440 * MIN
T0 = 1_700_006_400_000  # 2023-11-15 00:00 UTC (múltiplo de um dia)


def serie(dias, ret=0.0):
    """Candles de 1 min com retorno log constante `ret` por minuto."""
    n = dias * 1440
    t = T0 + np.arange(n, dtype=np.int64) * MIN
    c = 100.0 * np.exp(ret * np.arange(n))
    return t, c


# ---------------------------------------------------------------- matriz de retornos

def test_matriz_tem_um_dia_por_linha_e_1440_minutos():
    t, c = serie(3, 0.001)
    m, dia0 = mt.matriz_retornos(t, c)
    assert m.shape == (3, 1440)
    assert dia0 == T0 // DIA
    assert np.isnan(m[0, 0])  # primeiro candle não tem anterior
    assert np.allclose(m[0, 1:], 0.001) and np.allclose(m[1:], 0.001)


def test_matriz_marca_buraco_como_nan():
    t, c = serie(2, 0.001)
    t, c = np.delete(t, 100), np.delete(c, 100)
    m, _ = mt.matriz_retornos(t, c)
    assert np.isnan(m[0, 100])
    assert np.isnan(m[0, 101])  # o candle depois do buraco não tem anterior de 1 min


# ---------------------------------------------------------------- simulação

def test_simulacao_com_tudo_subindo_da_call_certa_e_put_errada():
    t, c = serie(30, 0.0005)
    m, dia0 = mt.matriz_retornos(t, c)
    call = mt.simular_binaria(m, 25, minuto_entrada=600, minutos=10, direcao=1, replays=500)
    put = mt.simular_binaria(m, 25, minuto_entrada=600, minutos=10, direcao=-1, replays=500)
    assert call["p_ganho"] == 1.0 and call["p_perda"] == 0.0
    assert put["p_ganho"] == 0.0 and put["p_perda"] == 1.0


def test_simulacao_sem_movimento_e_empate():
    t, c = serie(30, 0.0)
    m, _ = mt.matriz_retornos(t, c)
    r = mt.simular_binaria(m, 25, minuto_entrada=600, minutos=10, direcao=1, replays=200)
    assert r["p_empate"] == 1.0


def test_simulacao_repete_com_a_mesma_semente():
    rng = np.random.default_rng(1)
    m = rng.normal(0, 1e-3, size=(40, 1440))
    a = mt.simular_binaria(m, 39, 700, 12, 1, replays=2000, seed=19)
    b = mt.simular_binaria(m, 39, 700, 12, 1, replays=2000, seed=19)
    c = mt.simular_binaria(m, 39, 700, 12, 1, replays=2000, seed=7)
    assert a == b
    assert a != c


def test_simulacao_usa_so_dias_antes_do_dia_da_aposta():
    """Linha do próprio dia (e futuras) não entra no pool: do dia 30 em diante sobe, antes cai."""
    m = np.full((40, 1440), 1e-3)
    m[5:30] = -1e-3
    r = mt.simular_binaria(m, 30, 600, 10, direcao=1, dias=25, replays=300)
    assert r["p_ganho"] == 0.0
    assert r["dias_pool"] == 25


def test_simulacao_atravessa_meia_noite():
    m = np.zeros((30, 1440))
    m[:, :20] = 1e-3  # só os primeiros minutos do dia se movem
    r = mt.simular_binaria(m, 29, minuto_entrada=1435, minutos=15, direcao=1, janela=0, replays=100)
    assert r["p_ganho"] == 1.0


def test_simulacao_recusa_pool_pequeno():
    m = np.zeros((5, 1440))
    with pytest.raises(mt.MTErro):
        mt.simular_binaria(m, 4, 600, 10, 1)


def test_margem_conta_movimento_pequeno_como_perda():
    t, c = serie(30, 0.00001)  # 0,1 bp por minuto: 10 min = 1 bp
    m, _ = mt.matriz_retornos(t, c)
    r = mt.simular_binaria(m, 25, 600, 10, 1, replays=100, margem_bp=2.0)
    assert r["p_ganho"] == 1.0
    assert r["p_ganho_margem"] == 0.0


# ---------------------------------------------------------------- histórico da regra

def test_historico_so_conta_apostas_ja_vencidas_na_janela():
    sinal = np.array([0, 10, 20, 30]) * DIA
    venc = sinal + 15 * MIN
    res = np.array([1, -1, 1, 1])
    dirs = np.array([1, 1, -1, 1])
    h = mt.historico_regra(sinal, venc, res, dirs, consulta_ms=np.array([30 * DIA]), dias=25)
    # janela [5, 30) dias: entram as apostas dos dias 10 e 20; a do dia 30 ainda não venceu
    assert h["n"][0] == 2 and h["ganhos"][0] == 1
    # mesma direção (CALL): só a do dia 10
    hd = mt.historico_regra(sinal, venc, res, dirs, consulta_ms=np.array([30 * DIA]), dias=25,
                            direcao_consulta=np.array([1]))
    assert hd["n"][0] == 1 and hd["ganhos"][0] == 0


def test_historico_ignora_empates():
    sinal = np.array([0, 1, 2]) * DIA
    h = mt.historico_regra(sinal, sinal + MIN, np.array([0, 1, -1]), np.ones(3),
                           consulta_ms=np.array([5 * DIA]), dias=10)
    assert h["n"][0] == 2 and h["ganhos"][0] == 1


# ---------------------------------------------------------------- vencimento e veredito

@pytest.mark.parametrize("minuto,esperado", [(0, 15), (9, 6), (10, 5), (11, 19), (14, 16)])
def test_minutos_ate_vencimento_binaria(minuto, esperado):
    """Produto Binária: vence na próxima marca de 15 min com pelo menos 5 min de folga.
    `minuto` é o minuto do relógio em que a entrada é feita (fechamento do candle anterior)."""
    entrada_ms = T0 + minuto * MIN
    assert mt.minutos_ate_vencimento(entrada_ms) == esperado


@pytest.mark.parametrize("p,texto", [
    (0.560, "Perto do empate"),
    (0.600, "Inclina a favor"),
    (0.700, "Forte a favor"),
    (0.480, "Inclina contra"),
    (0.380, "Forte contra"),
])
def test_veredito(p, texto):
    assert mt.veredito(p, payout=0.85).startswith(texto)


def test_empate_do_payout():
    assert mt.empate(0.85) == pytest.approx(0.5405, abs=1e-4)
