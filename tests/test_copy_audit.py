from datetime import datetime, timedelta, timezone

from trader_core.copytrade.audit import audit_wallet, build_rounds
from trader_core.copytrade.swaps import Swap

T0 = datetime(2026, 9, 1, tzinfo=timezone.utc)
CRIT = {"min_closed_trades": 3, "min_profit_factor": 1.5, "min_win_rate": 0.4,
        "min_median_hold_minutes": 10, "max_top_trade_share": 0.6}


def sw(minutes, mint, side, tokens, sol, quote="SOL"):
    return Swap("W", f"s{minutes}{mint}{side}", T0 + timedelta(minutes=minutes), mint, side, tokens, quote, sol)


def test_round_with_partial_sells():
    swaps = [sw(0, "A", "buy", 100, 1.0), sw(30, "A", "sell", 50, 1.0), sw(60, "A", "sell", 50, 0.5)]
    done, still_open, unmatched = build_rounds(swaps, sol_usd=150)
    assert len(done) == 1 and not still_open and unmatched == 0
    assert done[0].pnl_sol == 0.5 and done[0].hold == timedelta(minutes=60)


def test_sell_without_buy_is_unmatched_and_open_round_kept():
    done, still_open, unmatched = build_rounds([sw(0, "B", "sell", 10, 1), sw(5, "C", "buy", 10, 1)], 150)
    assert unmatched == 1 and len(still_open) == 1 and not done


def test_usd_converted_to_sol():
    swaps = [sw(0, "A", "buy", 10, 150.0, "USD"), sw(20, "A", "sell", 10, 300.0, "USD")]
    done, _, _ = build_rounds(swaps, sol_usd=150)
    assert done[0].pnl_sol == 1.0


def test_consistent_trader_passes():
    swaps = []
    for i, (mint, out) in enumerate([("A", 1.6), ("B", 1.5), ("C", 0.8), ("D", 1.4)]):
        swaps += [sw(i * 100, mint, "buy", 10, 1.0), sw(i * 100 + 30, mint, "sell", 10, out)]
    r = audit_wallet("W", swaps, CRIT, 150)
    assert r.passed, r.reasons
    assert r.n == 4 and r.win_rate == 0.75


def test_one_lucky_trade_and_scalper_fail():
    lucky = []
    for i, (mint, out) in enumerate([("A", 20.0), ("B", 0.9), ("C", 0.9), ("D", 1.1)]):
        lucky += [sw(i * 100, mint, "buy", 10, 1.0), sw(i * 100 + 30, mint, "sell", 10, out)]
    r = audit_wallet("W", lucky, CRIT, 150)
    assert not r.passed and any("um trade só" in x for x in r.reasons)

    scalp = []
    for i, mint in enumerate("ABCD"):
        scalp += [sw(i * 100, mint, "buy", 10, 1.0), sw(i * 100 + 1, mint, "sell", 10, 1.5)]
    r = audit_wallet("W", scalp, CRIT, 150)
    assert not r.passed and any("rápido demais" in x for x in r.reasons)
