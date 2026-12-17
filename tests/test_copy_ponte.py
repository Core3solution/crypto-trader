"""Ponte local com fontes falsas: auditoria, base, compra nova e HTTP com CORS."""
import json
import threading
import urllib.request
from datetime import datetime, timedelta, timezone
from http.server import ThreadingHTTPServer
from types import SimpleNamespace

import pytest

import trader_core.copytrade.__main__ as cli
from trader_core.copytrade import ponte as ponte_mod
from trader_core.copytrade.checks import TokenSafety
from trader_core.copytrade.swaps import WSOL
from test_copy_fomo_feed import raw

MINT = "Dz9mQ9NzkBcCsuGPFJ3r1bS4wgqKMHBPiVuniW8Mbonk"
NEW = "7xKXtg2CW87d97TXJSDpbD5jBkheTqA83TZRuJosgAsU"


@pytest.fixture
def ponte(tmp_path, monkeypatch):
    now = datetime.now(timezone.utc)
    pair = lambda mint: {"chainId": "solana", "dexId": "raydium", "pairAddress": "P",
                         "baseToken": {"address": mint, "symbol": "M"}, "quoteToken": {"address": WSOL},
                         "priceUsd": "0.02", "priceNative": "0.000133", "liquidity": {"usd": 500_000, "base": 1e6},
                         "volume": {"h24": 3e6}, "pairCreatedAt": int((now - timedelta(days=10)).timestamp() * 1000)}
    for name, val in {"JOURNAL": tmp_path, "STATE": tmp_path / "estado.json"}.items():
        monkeypatch.setattr(cli, name, val)
    monkeypatch.setattr(cli, "_rates", lambda cfg: (150.0, 5.5))
    monkeypatch.setattr(cli, "_rpc", lambda cfg: None)
    monkeypatch.setattr(cli.sources, "dexscreener_pairs", lambda mints: [pair(m) for m in mints])
    monkeypatch.setattr(cli, "enrich", lambda sw, rpc, cache: (cli.pick_market([pair(sw.mint)], sw.mint),
                                                              TokenSafety(True, True, 10.0)))
    cfg = json.loads(cli.CFG.read_text(encoding="utf-8"))
    cfg["fomo"]["traders"] = ["bom"]
    return ponte_mod.Ponte(cfg), now


def history(now):
    return [raw(f"{i:08x}", now - timedelta(days=i + 1), now - timedelta(days=i + 1) + timedelta(hours=5),
                cost=1000, pnl=(600 if i % 3 else -300)) for i in range(1, 16)]


def test_audit_baseline_then_copy_new_buy(ponte):
    p, now = ponte
    out = p.on_trades("bom", 40, {"closedTrades": history(now)})
    assert any("APROVADO" in o for o in out) and not p.book.positions
    buy = raw("ffff0001", now - timedelta(seconds=40), open_tok=15_000, entry=0.02, mint=NEW)
    out = p.on_trades("bom", 40, {"activeTrades": [buy], "closedTrades": history(now)})
    assert {pos.book for pos in p.book.open()} == {"sombra", "gate"}, out
    assert (cli.JOURNAL / "AUDITORIA_FOMO.md").exists()
    st = json.loads(cli.STATE.read_text())
    assert "bom" in st["fomo_snapshots"] and st["fomo_audits"]["bom"]["passed"]


def test_unknown_trader_and_rejected_trader_not_copied(ponte):
    p, now = ponte
    assert "não está" in p.on_trades("estranho", 40, {})[0]
    p.on_trades("bom", 3, {"closedTrades": history(now)[:3]})
    buy = raw("ffff0002", now, open_tok=15_000, entry=0.02, mint=NEW)
    p.on_trades("bom", 3, {"activeTrades": [buy]})
    assert not p.book.positions


def test_http_cors_and_trades(ponte):
    p, now = ponte
    srv = ThreadingHTTPServer(("127.0.0.1", 0), ponte_mod.make_handler(p))
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{srv.server_address[1]}"
    req = urllib.request.Request(base + "/trades", method="OPTIONS")
    with urllib.request.urlopen(req) as r:
        assert r.headers["Access-Control-Allow-Private-Network"] == "true"
    body = json.dumps({"handle": "bom", "closedCount": 40, "responseObject": {"closedTrades": history(now)}}).encode()
    req = urllib.request.Request(base + "/trades", data=body, headers={"Origin": "https://fomo.family",
                                                                    "Content-Type": "application/json"})
    with urllib.request.urlopen(req) as r:
        assert r.headers["Access-Control-Allow-Origin"] == "https://fomo.family"
        assert "APROVADO" in json.loads(r.read())["eventos"][0]
    req = urllib.request.Request(base + "/trades", data=body, headers={"Origin": "https://evil.example"})
    with pytest.raises(urllib.error.HTTPError) as e:
        urllib.request.urlopen(req)
    assert e.value.code == 403
    srv.shutdown()


def test_drop_file_processed_and_deleted(ponte, tmp_path):
    p, now = ponte
    f = tmp_path / "fomo-ponte-1.json"
    f.write_text(json.dumps({"traders": {"bom": {"closedCount": 40, "responseObject": {"closedTrades": history(now)}}},
                             "status": "achei 1 de 1"}))
    assert ponte_mod.process_drop_file(p, f) == 1
    assert not f.exists() and p.audits["bom"]["passed"]


def test_stale_alarm_depends_on_approved(ponte):
    p, now = ponte
    p.last_seen["bom"] = 1000.0
    assert not p.is_stale(1000.0 + 3600)            # ninguém aprovado: leitura diária é normal
    assert p.is_stale(1000.0 + 26 * 3600)
    p.audits["bom"] = {"passed": True}
    assert p.is_stale(1000.0 + 3600)                # com aprovado, 1 h sem dados é problema
