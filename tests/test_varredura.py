import dataclasses
from datetime import timedelta

import pandas as pd
import pytest

from trader_core.agente.tipos import Sinal
from trader_core.agente.varredura import varrer

from .conftest import make_bars
from .fakes import AGORA

DIA = timedelta(days=1)
ULTIMO = AGORA.replace(hour=0, minute=0) - DIA   # último candle diário fechado
N = 260


def serie(direcao=1, *, n=N, fim=ULTIMO, rompe=True, base=300.0):
    """Tendência de alta (+1) ou de baixa (-1); se `rompe`, o último candle rompe com volume."""
    linhas = []
    for i in range(n):
        c = base + direcao * 0.5 * i
        v = 100.0
        if rompe and i == n - 1:
            c, v = c + direcao * 5, 400.0
        linhas.append((c, c + 1, c - 1, c, v))
    return make_bars(linhas, start=fim - (n - 1) * DIA, step=DIA)


def frames(**por_simbolo):
    return {"1d": por_simbolo}


@pytest.fixture
def entrada(entrada_aprovada):
    return dataclasses.replace(entrada_aprovada, simbolos=("BTCUSDT", "ETHUSDT", "DOGEUSDT"))


def test_compra_no_ultimo_candle_fechado(entrada):
    eth = serie(1)
    sinais = varrer([entrada], frames(BTCUSDT=serie(1, rompe=False), ETHUSDT=eth), AGORA)

    assert len(sinais) == 1
    s = sinais[0]
    assert isinstance(s, Sinal)
    assert (s.estrategia_id, s.simbolo, s.lado, s.tipo) == (entrada.id, "ETHUSDT", "long", "major")
    assert s.candle_ts == ULTIMO
    assert s.valido_ate == ULTIMO + 2 * DIA
    assert s.fechamento == eth["close"].iloc[-1]
    assert s.stop < s.fechamento < s.alvo
    assert s.max_barras == 48
    assert s.nota.startswith("rompeu")
    assert s.executavel is True
    assert s.motivo_nao_executavel == ""


def test_short_vira_nao_executavel(entrada):
    sinais = varrer([entrada], frames(BTCUSDT=serie(-1, rompe=False), DOGEUSDT=serie(-1)), AGORA)

    assert [(s.simbolo, s.lado, s.tipo) for s in sinais] == [("DOGEUSDT", "short", "meme")]
    s = sinais[0]
    assert s.alvo < s.fechamento < s.stop
    assert s.executavel is False
    assert s.motivo_nao_executavel == "conta à vista não vende a descoberto"


def test_rompimento_em_candle_anterior_nao_gera_sinal(entrada):
    eth = serie(1)  # rompe no último candle...
    normal = eth.iloc[[-1]].assign(ts=ULTIMO + DIA, volume=100.0)
    eth = pd.concat([eth, normal], ignore_index=True)  # ...que deixa de ser o último
    f = frames(BTCUSDT=serie(1, rompe=False, fim=ULTIMO + DIA), ETHUSDT=eth)

    assert varrer([entrada], f, AGORA + DIA) == []


@pytest.mark.parametrize("fim", [ULTIMO - DIA, ULTIMO + DIA])
def test_candle_velho_ou_ainda_aberto_nao_gera_sinal(entrada, fim):
    f = frames(BTCUSDT=serie(1, rompe=False), ETHUSDT=serie(1, fim=fim))
    assert varrer([entrada], f, AGORA) == []


@pytest.mark.parametrize("btc", [None, serie(1).iloc[0:0], serie(1, fim=ULTIMO - DIA)],
                         ids=["ausente", "vazio", "velho"])
def test_btc_sem_frescor_cala_a_entrada_com_regime(entrada, btc):
    por_simbolo = {"ETHUSDT": serie(1)}
    if btc is not None:
        por_simbolo["BTCUSDT"] = btc
    assert varrer([entrada], {"1d": por_simbolo}, AGORA) == []


def test_composicao_simples_nao_depende_do_btc(entrada):
    simples = dataclasses.replace(entrada, composicao="simples", regime_dias=0)
    sinais = varrer([simples], frames(ETHUSDT=serie(1)), AGORA)
    assert [s.simbolo for s in sinais] == ["ETHUSDT"]


def test_frame_vazio_ou_ausente_e_ignorado(entrada):
    f = frames(BTCUSDT=serie(1), ETHUSDT=serie(1).iloc[0:0])  # DOGEUSDT ausente
    assert [s.simbolo for s in varrer([entrada], f, AGORA)] == ["BTCUSDT"]


def test_intervalo_sem_frames_e_ignorado(entrada):
    assert varrer([entrada], {}, AGORA) == []


def test_aposentada_e_ignorada(entrada):
    aposentada = dataclasses.replace(entrada, status="aposentada")
    assert varrer([aposentada], frames(BTCUSDT=serie(1)), AGORA) == []


def test_ordem_por_estrategia_e_simbolo(entrada):
    b = dataclasses.replace(entrada, id="b")
    a = dataclasses.replace(entrada, id="a", simbolos=("ETHUSDT", "BTCUSDT"))
    f = frames(BTCUSDT=serie(1), ETHUSDT=serie(1))
    assert [(s.estrategia_id, s.simbolo) for s in varrer([b, a], f, AGORA)] == [
        ("a", "BTCUSDT"), ("a", "ETHUSDT"), ("b", "BTCUSDT"), ("b", "ETHUSDT")]


def test_candles_futuros_nao_mudam_o_sinal(entrada):
    btc, eth = serie(1, rompe=False), serie(1)
    original = varrer([entrada], frames(BTCUSDT=btc, ETHUSDT=eth), AGORA)

    def com_futuro(df):  # 60 candles depois, em queda forte (viraria o regime)
        futuro = make_bars([(1.0, 2.0, 0.5, 1.0)] * 60, start=ULTIMO + DIA, step=DIA)
        return pd.concat([df, futuro], ignore_index=True)

    cortado = varrer([entrada], frames(BTCUSDT=com_futuro(btc).iloc[:N],
                                       ETHUSDT=com_futuro(eth).iloc[:N]), AGORA)
    assert original and cortado == original


def test_nao_altera_os_frames_recebidos(entrada):
    f = frames(BTCUSDT=serie(1, rompe=False), ETHUSDT=serie(1))
    antes = {s: df.copy() for s, df in f["1d"].items()}
    varrer([entrada], f, AGORA)
    for simbolo, df in f["1d"].items():
        assert df.equals(antes[simbolo])


def test_indice_qualquer_no_frame(entrada):
    eth = serie(1)
    eth.index = eth.index + 1000
    sinais = varrer([entrada], frames(BTCUSDT=serie(1, rompe=False), ETHUSDT=eth), AGORA)
    assert [s.simbolo for s in sinais] == ["ETHUSDT"]
