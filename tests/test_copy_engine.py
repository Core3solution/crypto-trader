import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from trader_core.copytrade.checks import Market, TokenSafety
from trader_core.copytrade.engine import CopyBook
from trader_core.copytrade.swaps import Swap
from trader_core.limits import load_limits

ROOT = Path(__file__).resolve().parents[1]
NOW = datetime(2026, 12, 17, 18, 0, tzinfo=timezone.utc)
SAFE = TokenSafety(True, True, 10.0)
SOL_USD = 150.0
CAPITAL = 91.0  # ~R$ 500


@pytest.fixture
def limits():
    return load_limits(ROOT / "config" / "limits.json")


@pytest.fixture
def cfg():
    return json.loads((ROOT / "config" / "copy_trade.json").read_text(encoding="utf-8"))


@pytest.fixture
def book(limits, cfg):
    return CopyBook(limits, cfg, CAPITAL)


def market(price_usd=0.015, liq=300_000, age_h=100, mint="M"):
    return Market(mint=mint, pair="P", dex="raydium", symbol="MEME", price_usd=price_usd,
                  price_native=price_usd / SOL_USD, quote_is_sol=True, liquidity_usd=liq,
                  liquidity_base=1e6, volume_24h_usd=2e6, created=NOW - timedelta(hours=age_h))


def buy(sol=1.0, tokens=10_000, ago=30, mint="M", leader="L"):
    return Swap(leader, f"b{mint}{leader}", NOW - timedelta(seconds=ago), mint, "buy", tokens, "SOL", sol)


def sell(mint="M", leader="L"):
    return Swap(leader, f"s{mint}{leader}", NOW, mint, "sell", 10_000, "SOL", 1.2)


def test_good_signal_opens_shadow_and_gate(book):
    # líder pagou 1 SOL / 10k tokens = 0.015 USD; nosso preço igual
    ev = book.on_swap(buy(), market(), SAFE, NOW, SOL_USD)
    assert {p.book for p in book.open()} == {"sombra", "gate"}, ev
    gate = book.open("gate")[0]
    assert gate.stop == pytest.approx(0.015 * 0.93)
    assert 5.0 <= gate.qty * gate.fill_price <= CAPITAL * 0.10 + 1e-9  # mínimo de ordem e teto meme
    assert gate.latency_s == 30


def test_risky_token_only_in_shadow_with_reasons(book):
    book.on_swap(buy(), market(liq=20_000, age_h=1), SAFE, NOW, SOL_USD)
    assert not book.open("gate")
    shadow = book.open("sombra")[0]
    assert any("liquidez" in r for r in shadow.reasons)


def test_price_ran_away_blocks_gate(book):
    book.on_swap(buy(), market(price_usd=0.015 * 1.3), SAFE, NOW, SOL_USD)
    assert not book.open("gate")
    assert any("subiu" in r for r in book.open("sombra")[0].reasons)


def test_stale_or_small_signal_ignored(book):
    book.on_swap(buy(ago=3600), market(), SAFE, NOW, SOL_USD)
    book.on_swap(buy(sol=0.1, mint="X"), market(mint="X"), SAFE, NOW, SOL_USD)
    assert not book.positions and len(book.ignored) == 2


def test_leader_sell_closes_both_books_with_costs(book):
    book.on_swap(buy(), market(), SAFE, NOW, SOL_USD)
    book.on_swap(sell(), market(price_usd=0.03), SAFE, NOW + timedelta(hours=1), SOL_USD)
    assert not book.open()
    for p in book.closed():
        assert p.exit_reason == "líder vendeu"
        assert p.ret_pct == pytest.approx((0.03 * 0.99 / (0.015 * 1.01) - 1) * 100)


def test_stop_fills_at_seen_price_and_only_gate_has_stop(book):
    book.on_swap(buy(), market(), SAFE, NOW, SOL_USD)
    ev = book.mark({"M": 0.010}, NOW + timedelta(minutes=5))
    gate = book.closed("gate")[0]
    assert gate.exit_reason == "stop" and gate.exit_market == 0.010  # gap: pior que o stop
    assert len(book.open("sombra")) == 1 and ev


def test_one_meme_at_a_time_and_daily_limits_via_risk_gate(book):
    book.on_swap(buy(), market(), SAFE, NOW, SOL_USD)
    book.on_swap(buy(mint="N", leader="L2"), market(mint="N"), SAFE, NOW, SOL_USD)
    assert len(book.open("gate")) == 1
    assert any("meme coin aberta" in r for r in book.open("sombra")[-1].reasons)


def test_time_stop_and_roundtrip_persistence(book, limits, cfg):
    book.on_swap(buy(), market(), SAFE, NOW, SOL_USD)
    book.mark({"M": 0.016}, NOW + timedelta(hours=1))
    book.mark({}, NOW + timedelta(hours=80))
    assert all(p.exit_reason == "tempo máximo" for p in book.closed())
    assert book.closed("sombra")[0].exit_market == pytest.approx(0.016)
    again = CopyBook.from_dict(limits, cfg, json.loads(json.dumps(book.to_dict())))
    assert len(again.closed()) == 2
    assert again.account_state(NOW + timedelta(hours=80)).equity == pytest.approx(
        book.account_state(NOW + timedelta(hours=80)).equity)
