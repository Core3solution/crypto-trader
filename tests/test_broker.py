import pytest

from trader_core import broker


class FakeBinance:
    def __init__(self, cfg):
        self.apiKey = cfg.get("apiKey", "")
        self.urls = {"api": {"public": "https://api.binance.com/api/v3", "private": "https://api.binance.com/api/v3"},
                     "demo": {"public": "https://demo-api.binance.com/api/v3", "private": "https://demo-api.binance.com/api/v3"}}
        self.demo = False

    def enable_demo_trading(self, on):
        self.demo = on
        if on:
            self.urls["api"] = self.urls["demo"]

    def fetch_ticker(self, symbol):
        return {"bid": 99.9, "ask": 100.1, "last": 100.0, "quoteVolume": 5e8}

    def fetch_time(self):
        return 1_700_000_000_000

    def load_markets(self):
        return {"BTC/USDT": {"quote": "USDT", "spot": True, "active": True},
                "ETH/BTC": {"quote": "BTC", "spot": True, "active": True}}

    def fetch_balance(self):
        return {"free": {"USDT": 5000.0}}


class FakeCcxt:
    binance = FakeBinance


def test_make_exchange_points_to_demo(monkeypatch):
    monkeypatch.setenv("BINANCE_DEMO_API_KEY", "k")
    monkeypatch.setenv("BINANCE_DEMO_API_SECRET", "s")
    ex = broker.make_exchange(FakeCcxt)
    assert ex.demo
    assert all("demo-api" in u for u in ex.urls["api"].values())


def test_assert_demo_refuses_live():
    ex = FakeBinance({})
    with pytest.raises(RuntimeError):
        broker.assert_demo(ex)


def test_quote_spread():
    q = broker.quote(FakeBinance({}), "BTC/USDT")
    assert q.spread_pct == pytest.approx(0.2)
    assert q.volume_24h_quote == 5e8


def test_ping_with_key(monkeypatch):
    monkeypatch.setenv("BINANCE_DEMO_API_KEY", "k")
    ex = broker.make_exchange(FakeCcxt)
    out = broker.ping(ex)
    assert out["usdt_spot_pairs"] == 1
    assert out["usdt_free"] == 5000.0


def test_load_env_does_not_override(tmp_path, monkeypatch):
    p = tmp_path / ".env"
    p.write_text("FOO_X=from_file\n# comentário\nBAR_X='quoted'\n", encoding="utf-8")
    monkeypatch.setenv("FOO_X", "already")
    monkeypatch.delenv("BAR_X", raising=False)
    broker.load_env(p)
    import os
    assert os.environ["FOO_X"] == "already"
    assert os.environ["BAR_X"] == "quoted"
