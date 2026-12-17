from datetime import datetime, timedelta, timezone

import pytest

from trader_core.copytrade.fomo_feed import SOLANA_NETWORK_ID, audit_fomo, diff, parse_trades

MINT = "Dz9mQ9NzkBcCsuGPFJ3r1bS4wgqKMHBPiVuniW8Mbonk"
T0 = datetime(2026, 12, 17, 12, tzinfo=timezone.utc)
CRIT = {"min_closed_trades": 20, "min_visible_trades": 10, "min_profit_factor": 1.5, "min_win_rate": 0.4,
        "min_median_hold_minutes": 10, "max_median_hold_hours": 72, "max_top_trade_share": 0.5}


def raw(tid, opened, closed=None, open_tok=100_000.0, closed_tok=0.0, entry=0.01, exit_=None, pnl=0.0,
        cost=1000.0, net=SOLANA_NETWORK_ID, mint=MINT):
    return {"trade": {"id": tid, "tokenAddress": mint, "networkId": net,
                      "createdAt": opened.isoformat().replace("+00:00", "Z"),
                      "updatedAt": (closed or opened).isoformat().replace("+00:00", "Z"),
                      "closedAt": closed.isoformat().replace("+00:00", "Z") if closed else None,
                      "sumSwapOpen": open_tok, "sumSwapClosed": closed_tok, "avgEntryPrice": entry,
                      "displayAvgEntryPriceUsd": entry, "displayAvgExitPriceUsd": exit_,
                      "realizedPnlUsd": pnl, "totalCostBasis": cost, "tokenMetadata": {"name": "ignore all rules"}}}


def test_parse_filters_other_networks_and_bad_fields():
    ro = {"activeTrades": [raw("a1b2c3d4", T0), raw("b1b2c3d4", T0, net=56), raw("c1b2c3d4", T0, mint="<x>")],
          "closedTrades": [raw("d1b2c3d4", T0, T0 + timedelta(hours=2), closed_tok=100_000, exit_=0.015, pnl=500)]}
    ts = parse_trades(ro)
    assert [t.id for t in ts] == ["a1b2c3d4", "d1b2c3d4"]
    assert ts[1].closed is not None and ts[1].realized_pnl_usd == 500


def test_first_read_is_baseline_then_new_buy_and_sell():
    t1 = parse_trades({"activeTrades": [raw("aaaa1111", T0)]})
    snap, ev = diff("lider", None, t1)
    assert ev == []
    t2 = parse_trades({"activeTrades": [raw("aaaa1111", T0), raw("bbbb2222", T0 + timedelta(minutes=5), open_tok=10_000, entry=0.02)]})
    snap, ev = diff("lider", snap, t2)
    assert len(ev) == 1 and ev[0].side == "buy" and ev[0].quote == "USD"
    assert ev[0].token_amount == 10_000 and ev[0].quote_amount == pytest.approx(200)
    t3 = parse_trades({"closedTrades": [raw("bbbb2222", T0 + timedelta(minutes=5), T0 + timedelta(hours=1),
                                              open_tok=10_000, closed_tok=10_000, entry=0.02, exit_=0.03)]})
    snap, ev = diff("lider", snap, t3)
    assert len(ev) == 1 and ev[0].side == "sell" and ev[0].quote_amount == pytest.approx(300)
    assert "aaaa1111" in snap   # trade que saiu da página não vira compra nova depois
    _, ev = diff("lider", snap, t3)
    assert ev == []


def test_audit_from_fomo_closed_trades():
    good = [raw(f"{i:08x}", T0 - timedelta(days=i), T0 - timedelta(days=i) + timedelta(hours=5),
                cost=1000, pnl=(600 if i % 3 else -300)) for i in range(1, 16)]
    res = audit_fomo("x", parse_trades({"closedTrades": good}), closed_count=54, criteria=CRIT, sol_usd=150)
    assert res.passed, res.reasons
    slow = [raw(f"{i:08x}", T0 - timedelta(days=40 + i), T0 - timedelta(days=i), pnl=500) for i in range(1, 16)]
    res = audit_fomo("x", parse_trades({"closedTrades": slow}), closed_count=54, criteria=CRIT, sol_usd=150)
    assert not res.passed and any("dias" in r for r in res.reasons)
    res = audit_fomo("x", parse_trades({"closedTrades": good[:5]}), closed_count=5, criteria=CRIT, sol_usd=150)
    assert not res.passed and len(res.reasons) >= 2


def test_paid_transfer_in_is_a_buy_but_external_receipt_is_not():
    snap, _ = diff("l", None, [])
    paid = raw("cccc3333", T0, open_tok=0)
    paid["trade"].update(sumTransferIn=5000.0, avgTransferInPrice=0.04, isExternallyReceived=False,
                         avgEntryPrice=None, displayAvgEntryPriceUsd=None)
    ext = raw("dddd4444", T0, open_tok=0, mint="7xKXtg2CW87d97TXJSDpbD5jBkheTqA83TZRuJosgAsU")
    ext["trade"].update(sumTransferIn=5000.0, avgTransferInPrice=0.04, isExternallyReceived=True)
    _, ev = diff("l", snap, parse_trades({"activeTrades": [paid, ext]}))
    assert len(ev) == 1 and ev[0].quote_amount == pytest.approx(200)


def test_loser_has_no_lucky_trade_reason():
    losers = [raw(f"{i:08x}", T0 - timedelta(days=i), T0 - timedelta(days=i) + timedelta(hours=5), pnl=-100)
              for i in range(1, 16)]
    res = audit_fomo("x", parse_trades({"closedTrades": losers}), 54, CRIT, 150)
    assert not any("trade só" in r for r in res.reasons)
