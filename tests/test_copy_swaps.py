from datetime import timezone

import pytest

from trader_core.copytrade.swaps import USDC, WSOL, parse_swap

W = "Wa11et1111111111111111111111111111111111111"
POOL = "Poo1111111111111111111111111111111111111111"
MEME = "MemeMint11111111111111111111111111111111111"


def bal(idx, mint, owner, amount):
    return {"accountIndex": idx, "mint": mint, "owner": owner,
            "uiTokenAmount": {"uiAmount": amount}}


def tx(pre_lamports, post_lamports, pre_tok, post_tok, *, payer_is_wallet=True, fee=5000, err=None):
    keys = [W, POOL] if payer_is_wallet else ["Re1ayer11111111111111111111111111111111111", W, POOL]
    n = len(keys)
    pre_b = [10**9] * n
    post_b = [10**9] * n
    wi = keys.index(W)
    pre_b[wi], post_b[wi] = pre_lamports, post_lamports
    return {
        "blockTime": 1797500000,
        "transaction": {"signatures": ["sig1"], "message": {"accountKeys": [{"pubkey": k} for k in keys]}},
        "meta": {"err": err, "fee": fee, "preBalances": pre_b, "postBalances": post_b,
                 "preTokenBalances": pre_tok, "postTokenBalances": post_tok},
    }


def test_buy_with_native_sol():
    # gasta 2 SOL (+ taxa) e recebe 1.000.000 do token
    t = tx(5 * 10**9, 3 * 10**9 - 5000, [], [bal(2, MEME, W, 1_000_000)])
    s = parse_swap(t, W)
    assert s.side == "buy" and s.mint == MEME and s.quote == "SOL"
    assert s.quote_amount == pytest.approx(2.0)
    assert s.price == pytest.approx(2e-6)
    assert s.ts.tzinfo == timezone.utc


def test_sell_for_wsol_when_relayer_pays_fee():
    pre = [bal(3, MEME, W, 500.0), bal(4, WSOL, W, 0.0)]
    post = [bal(3, MEME, W, 0.0), bal(4, WSOL, W, 1.5)]
    t = tx(10**9, 10**9, pre, post, payer_is_wallet=False)
    s = parse_swap(t, W)
    assert s.side == "sell" and s.quote == "SOL" and s.token_amount == 500.0
    assert s.quote_amount == pytest.approx(1.5)


def test_buy_with_usdc():
    pre = [bal(3, USDC, W, 100.0)]
    post = [bal(3, USDC, W, 50.0), bal(4, MEME, W, 10.0)]
    s = parse_swap(tx(10**9, 10**9 - 5000, pre, post), W)
    assert s.side == "buy" and s.quote == "USD" and s.price == pytest.approx(5.0)


def test_plain_transfer_is_not_a_swap():
    # recebeu token sem pagar nada (airdrop/transferência)
    assert parse_swap(tx(10**9, 10**9 - 5000, [], [bal(2, MEME, W, 1.0)]), W) is None


def test_failed_tx_and_multi_token_are_ignored():
    assert parse_swap(tx(5 * 10**9, 3 * 10**9, [], [bal(2, MEME, W, 1.0)], err={"x": 1}), W) is None
    post = [bal(2, MEME, W, 1.0), bal(3, "Other111111111111111111111111111111111111111", W, 1.0)]
    assert parse_swap(tx(5 * 10**9, 3 * 10**9, [], post), W) is None


def test_other_owners_balances_do_not_count():
    # o pool recebe token, a carteira não: não é swap da carteira
    assert parse_swap(tx(5 * 10**9, 3 * 10**9, [], [bal(2, MEME, POOL, 1.0)]), W) is None
