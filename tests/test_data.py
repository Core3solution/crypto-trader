import pandas as pd

from trader_core import data


def kline(open_ms, close_ms, o="1", h="2", l="0.5", c="1.5"):
    return [open_ms, o, h, l, c, "10", close_ms, "15", 3, "5", "7", "0"]


H = 3_600_000


def test_parse_klines_types_and_columns():
    df = data.parse_klines([kline(0, H - 1)])
    assert list(df.columns) == list(data.COLUMNS)
    assert df["close"].iloc[0] == 1.5
    assert df["quote_volume"].iloc[0] == 15.0
    assert str(df["ts"].dt.tz) == "UTC"


def test_fetch_paginates_and_drops_open_bar():
    calls = []
    # 3 barras fechadas e 1 ainda aberta (close_time > now)
    pages = [[kline(0, H - 1), kline(H, 2 * H - 1)], [kline(2 * H, 3 * H - 1), kline(3 * H, 4 * H - 1)], []]

    def get_json(url, params):
        calls.append(params)
        return pages[len(calls) - 1]

    df = data.fetch_klines("BTCUSDT", "1h", start_ms=0, end_ms=10 * H, get_json=get_json,
                           limit=2, now_ms=3 * H + 10, pause=0)
    assert len(df) == 3
    assert calls[1]["startTime"] == 2 * H  # segue de onde parou
    assert all(c["symbol"] == "BTCUSDT" for c in calls)


def test_only_public_market_data_host():
    assert data.BASE_URL.startswith("https://data-api.binance.vision/")


def test_cache_merge_dedups(tmp_path):
    a = data.parse_klines([kline(0, H - 1), kline(H, 2 * H - 1, c="9")])
    b = data.parse_klines([kline(H, 2 * H - 1, c="1.7"), kline(2 * H, 3 * H - 1)])
    p = tmp_path / "x.csv"
    data.save_cache(p, a)
    data.save_cache(p, b)
    out = data.load_cache(p)
    assert len(out) == 3
    assert out["close"].iloc[1] == 1.7  # dado novo prevalece
    assert out["ts"].is_monotonic_increasing


def test_interval_ms():
    assert data.interval_ms("1h") == H
    assert data.interval_ms("15m") == H // 4
    assert data.interval_ms("1d") == 24 * H
