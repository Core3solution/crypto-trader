"""Testes do módulo `agente/mercado.py`: cotação pública e candles com checagem de frescor. Sem rede."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pandas as pd
import pytest

from trader_core import data
from trader_core.agente import mercado
from trader_core.agente.mercado import candles, cotacao_publica, piso, validar_simbolo

from .fakes import AGORA, get_json_falso

UTC = timezone.utc
URL_TICKER = "https://data-api.binance.vision/api/v3/ticker/24hr"
TICKER = {"bidPrice": "100.0", "askPrice": "100.2", "lastPrice": "100.1", "quoteVolume": "12345.6"}
# AGORA = 00:05 UTC: último candle de 1h FECHADO é o das 23:00 do dia anterior.
FECHADO_1H = datetime(2026, 12, 21, 23, 0, tzinfo=UTC)
VELHO_1H = datetime(2026, 12, 21, 20, 0, tzinfo=UTC)


@pytest.fixture
def cache(tmp_path, monkeypatch):
    """Redireciona o cache de candles para tmp_path."""
    monkeypatch.setattr(data, "CACHE_DIR", tmp_path)
    return tmp_path


def _grava_cache(pasta, ultimo_ts: datetime, intervalo: str = "1h", n: int = 3) -> None:
    passo = timedelta(milliseconds=data.interval_ms(intervalo))
    ts = [ultimo_ts - passo * k for k in reversed(range(n))]
    df = pd.DataFrame({"ts": ts, "open": 1.0, "high": 2.0, "low": 0.5, "close": 1.5,
                       "volume": 10.0, "quote_volume": 15.0}, columns=data.COLUMNS)
    df.to_csv(pasta / f"BTCUSDT_{intervalo}.csv", index=False)


# --- validar_simbolo ---

@pytest.mark.parametrize("bruto, esperado", [
    ("BTCUSDT", "BTCUSDT"),
    ("  btcusdt ", "BTCUSDT"),
    ("ETHUSDT", "ETHUSDT"),
    ("1000PEPEUSDT", "1000PEPEUSDT"),
])
def test_validar_simbolo_aceita_e_normaliza(bruto, esperado):
    assert validar_simbolo(bruto) == esperado


@pytest.mark.parametrize("ruim", ["btc/usdt; rm", "BTC/USDT", "", "USDT", "BUSDT", "BTCUSD",
                                  "BTC USDT", "BTCUSDT\n; rm"])
def test_validar_simbolo_recusa(ruim):
    with pytest.raises(ValueError, match="símbolo inválido"):
        validar_simbolo(ruim)


# --- cotacao_publica ---

def test_cotacao_publica_monta_cotacao_e_spread():
    get_json = get_json_falso({"ticker/24hr": TICKER})
    c = cotacao_publica("btcusdt", get_json, AGORA)
    assert c.simbolo == "BTCUSDT"
    assert (c.bid, c.ask, c.ultimo) == (100.0, 100.2, 100.1)
    assert c.volume_24h_usd == pytest.approx(12345.6)
    assert c.spread_pct == pytest.approx(0.2 / 100.1 * 100)
    assert c.fonte == "publica"
    assert c.em == AGORA


def test_cotacao_publica_pede_o_endpoint_com_o_simbolo():
    get_json = get_json_falso({"ticker/24hr": TICKER})
    cotacao_publica("ETHUSDT", get_json, AGORA)
    assert get_json.pedidos == [(URL_TICKER, {"symbol": "ETHUSDT"})]


def test_cotacao_publica_meio_zero_gera_spread_infinito():
    get_json = get_json_falso({"ticker/24hr": {**TICKER, "bidPrice": "0", "askPrice": "0"}})
    assert cotacao_publica("BTCUSDT", get_json, AGORA).spread_pct == float("inf")


def test_cotacao_publica_recusa_simbolo_invalido_sem_chamar_rede():
    get_json = get_json_falso({"ticker/24hr": TICKER})
    with pytest.raises(ValueError, match="símbolo inválido"):
        cotacao_publica("btc/usdt; rm", get_json, AGORA)
    assert get_json.urls == []


# --- piso ---

@pytest.mark.parametrize("agora, intervalo, esperado", [
    (datetime(2026, 12, 22, 0, 5, tzinfo=UTC), "15m", datetime(2026, 12, 22, 0, 0, tzinfo=UTC)),
    (datetime(2026, 12, 22, 0, 14, 59, tzinfo=UTC), "15m", datetime(2026, 12, 22, 0, 0, tzinfo=UTC)),
    (datetime(2026, 12, 22, 0, 15, tzinfo=UTC), "15m", datetime(2026, 12, 22, 0, 15, tzinfo=UTC)),
    (datetime(2026, 12, 22, 5, 0, tzinfo=UTC), "4h", datetime(2026, 12, 22, 4, 0, tzinfo=UTC)),
    (datetime(2026, 12, 22, 4, 0, tzinfo=UTC), "4h", datetime(2026, 12, 22, 4, 0, tzinfo=UTC)),
    (datetime(2026, 12, 22, 0, 5, tzinfo=UTC), "1d", datetime(2026, 12, 22, 0, 0, tzinfo=UTC)),
])
def test_piso_alinha_ao_inicio_do_candle(agora, intervalo, esperado):
    r = piso(agora, intervalo)
    assert r == esperado
    assert r.tzinfo is not None


# --- candles: frescor ---

def test_candles_fresco_com_ultimo_candle_fechado_esperado(cache):
    _grava_cache(cache, FECHADO_1H)
    df, fresco = candles("BTCUSDT", "1h", AGORA - timedelta(days=1), AGORA, get_json_falso({}),
                         sem_rede=True)
    assert fresco is True
    assert not df.empty


def test_candles_cache_velho_nao_e_fresco(cache):
    _grava_cache(cache, VELHO_1H)
    df, fresco = candles("BTCUSDT", "1h", AGORA - timedelta(days=1), AGORA, get_json_falso({}),
                         sem_rede=True)
    assert fresco is False
    assert not df.empty


def test_candles_candle_aberto_no_ultimo_ts_nao_e_fresco(cache):
    # O candle que ainda está aberto (piso de agora) não conta como fechado.
    _grava_cache(cache, datetime(2026, 12, 22, 0, 0, tzinfo=UTC))
    _, fresco = candles("BTCUSDT", "1h", AGORA, AGORA, get_json_falso({}), sem_rede=True)
    assert fresco is False


def test_candles_sem_cache_devolve_vazio_e_nao_fresco(cache):
    df, fresco = candles("BTCUSDT", "1h", AGORA - timedelta(days=1), AGORA, get_json_falso({}),
                         sem_rede=True)
    assert df.empty
    assert fresco is False


def test_candles_sem_rede_nao_chama_get_json(cache):
    _grava_cache(cache, FECHADO_1H)
    get_json = get_json_falso({})
    candles("BTCUSDT", "1h", AGORA - timedelta(days=1), AGORA, get_json, sem_rede=True)
    assert get_json.urls == []


def test_candles_com_rede_usa_update_e_checa_frescor_do_resultado(cache, monkeypatch):
    chamadas = []
    fresco_df = pd.DataFrame({"ts": [FECHADO_1H], "open": [1.0], "high": [1.0], "low": [1.0],
                              "close": [1.0], "volume": [1.0], "quote_volume": [1.0]},
                             columns=data.COLUMNS)

    def update_falso(simbolo, intervalo, desde, get_json=None):
        chamadas.append((simbolo, intervalo, desde, get_json))
        return fresco_df

    monkeypatch.setattr(data, "update", update_falso)
    get_json = get_json_falso({})
    desde = AGORA - timedelta(days=1)
    df, fresco = candles("BTCUSDT", "1h", desde, AGORA, get_json)
    assert chamadas == [("BTCUSDT", "1h", desde, get_json)]
    assert df is fresco_df
    assert fresco is True


def test_candles_erro_de_rede_cai_para_o_cache(cache):
    _grava_cache(cache, FECHADO_1H)
    get_json = get_json_falso({"klines": OSError("sem rede")})
    df, fresco = candles("BTCUSDT", "1h", AGORA - timedelta(days=1), AGORA, get_json)
    assert not df.empty
    assert fresco is True


def test_candles_erro_de_rede_com_cache_velho_devolve_nao_fresco(cache):
    _grava_cache(cache, VELHO_1H)
    get_json = get_json_falso({"klines": TimeoutError("demorou")})
    _, fresco = candles("BTCUSDT", "1h", AGORA - timedelta(days=1), AGORA, get_json)
    assert fresco is False


def test_candles_recusa_simbolo_invalido(cache):
    get_json = get_json_falso({})
    with pytest.raises(ValueError, match="símbolo inválido"):
        candles("btc/usdt; rm", "1h", AGORA - timedelta(days=1), AGORA, get_json)
    assert get_json.urls == []
