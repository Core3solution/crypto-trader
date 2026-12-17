"""Ciclo completo do 'vigiar' com fontes falsas (sem rede)."""
import json
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import trader_core.copytrade.__main__ as cli
from trader_core.copytrade.swaps import WSOL

W = "Leader111111111111111111111111111111111111"
MINT = "Meme1111111111111111111111111111111111111"


def buy_tx(sig, when):
    return {"blockTime": int(when.timestamp()),
            "transaction": {"signatures": [sig], "message": {"accountKeys": [{"pubkey": W}, {"pubkey": "Pool"}]}},
            "meta": {"err": None, "fee": 5000, "preBalances": [5 * 10**9, 0], "postBalances": [4 * 10**9 - 5000, 0],
                     "preTokenBalances": [], "postTokenBalances": [
                         {"mint": MINT, "owner": W, "uiTokenAmount": {"uiAmount": 10_000.0}}]}}


class FakeRPC:
    def __init__(self, now):
        self.now, self.cycle = now, 0

    def signatures(self, addr, limit=25, until=None, before=None):
        self.cycle += 1
        return [{"signature": "old", "err": None}] if self.cycle == 1 else [{"signature": "new", "err": None}]

    def transaction(self, sig):
        return buy_tx(sig, self.now - timedelta(seconds=20))

    def mint_info(self, mint):
        return {"value": {"data": {"parsed": {"info": {"mintAuthority": None, "freezeAuthority": None}}}}}

    def largest_accounts(self, mint):
        return [{"uiAmount": 1.0}] * 10

    def supply(self, mint):
        return 1000.0


def test_vigiar_two_cycles_opens_paper_positions(tmp_path, monkeypatch):
    now = datetime.now(timezone.utc)
    pair = {"chainId": "solana", "dexId": "raydium", "pairAddress": "P", "baseToken": {"address": MINT, "symbol": "M"},
            "quoteToken": {"address": WSOL}, "priceUsd": "0.015", "priceNative": "0.0001",
            "liquidity": {"usd": 500_000, "base": 1e6}, "volume": {"h24": 3e6},
            "pairCreatedAt": int((now - timedelta(days=10)).timestamp() * 1000)}
    monkeypatch.setattr(cli, "JOURNAL", tmp_path)
    monkeypatch.setattr(cli, "STATE", tmp_path / "estado.json")
    monkeypatch.setattr(cli, "AUDIT", tmp_path / "auditoria.json")
    (tmp_path / "auditoria.json").write_text(json.dumps({W: {"passed": True}}))
    monkeypatch.setattr(cli, "_rpc", lambda cfg: FakeRPC(now))
    monkeypatch.setattr(cli, "_rates", lambda cfg: (150.0, 5.5))
    monkeypatch.setattr(cli.sources, "dexscreener_pairs", lambda mints: [pair])
    monkeypatch.setattr(cli.time, "sleep", lambda s: None)
    cfg = json.loads(cli.CFG.read_text(encoding="utf-8")) | {"wallets": [{"address": W}]}

    assert cli.cmd_vigiar(cfg, SimpleNamespace(incluir_reprovadas=False, ciclos=2)) == 0
    state = json.loads((tmp_path / "estado.json").read_text())
    assert {p["book"] for p in state["positions"]} == {"sombra", "gate"}
    assert state["cursors"][W] == "new"
    assert "Posições abertas" in (tmp_path / "ULTIMO.md").read_text()
