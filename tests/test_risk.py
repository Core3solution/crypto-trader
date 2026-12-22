from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from trader_core.limits import load_limits
from trader_core.risk import AccountState, OrderProposal, check_order, size_position

ROOT = Path(__file__).resolve().parents[1]
NOW = datetime(2026, 12, 17, 15, 0, tzinfo=timezone.utc)
CAPITAL = 100.0  # USDT equivalente aos R$ 500 (valor redondo para os testes)


@pytest.fixture
def limits():
    return load_limits(ROOT / "config" / "limits.json")


def fresh_state(**kw):
    base = dict(start_equity=CAPITAL, equity=CAPITAL, peak_equity=CAPITAL, cash=CAPITAL)
    base.update(kw)
    return AccountState(**base)


def proposal(**kw):
    base = dict(symbol="BTC/USDT", kind="major", entry=100.0, stop=97.0, target=106.0,
                qty=None, spread_pct=0.02, volume_24h_usd=1e9, now=NOW)
    base.update(kw)
    return OrderProposal(**base)


def test_limits_load_capital(limits):
    assert limits.capital_brl == 500
    assert limits.risk_per_trade_pct["major"] == 1.0


def test_size_respects_risk_per_trade(limits):
    # 1% de 100 = 1 USDT de risco; stop 3% abaixo -> ~33 USDT, mas o teto de posição é 30%
    s = size_position(limits, fresh_state(), entry=100.0, stop=97.0, kind="major")
    assert s.notional == pytest.approx(30.0)
    assert s.decided_by == "max_position_pct"


def test_size_wide_stop_decided_by_risk(limits):
    s = size_position(limits, fresh_state(), entry=100.0, stop=90.0, kind="major")
    # risco 1 USDT incluindo taxas+slippage por unidade
    assert s.decided_by == "risk_per_trade_pct"
    assert s.max_loss <= 1.0 + 1e-9


def test_meme_is_smaller(limits):
    s = size_position(limits, fresh_state(), entry=1.0, stop=0.8, kind="meme")
    assert s.max_loss <= 0.5 + 1e-9
    assert s.notional <= 10.0 + 1e-9


def test_good_order_passes(limits):
    v = check_order(limits, fresh_state(), proposal())
    assert v.passed, v.reasons


def test_stop_above_entry_blocked(limits):
    v = check_order(limits, fresh_state(), proposal(stop=101.0))
    assert not v.passed and any("stop" in r for r in v.reasons)


def test_low_reward_risk_after_fees_blocked(limits):
    v = check_order(limits, fresh_state(), proposal(target=104.4))
    assert not v.passed and any("R:R" in r for r in v.reasons)


def test_daily_loss_limit_blocks(limits):
    v = check_order(limits, fresh_state(pnl_today=-3.0), proposal())
    assert not v.passed and any("diário" in r for r in v.reasons)


def test_weekly_loss_limit_blocks(limits):
    v = check_order(limits, fresh_state(pnl_week=-6.0), proposal())
    assert not v.passed and any("semanal" in r for r in v.reasons)


def test_drawdown_kill_switch(limits):
    st = fresh_state(equity=84.0, peak_equity=100.0, cash=84.0)
    v = check_order(limits, st, proposal())
    assert not v.passed and any("drawdown" in r for r in v.reasons)


def test_consecutive_losses_pause(limits):
    st = fresh_state(consecutive_losses=3, last_loss_at=NOW - timedelta(hours=2))
    assert not check_order(limits, st, proposal()).passed
    st = fresh_state(consecutive_losses=3, last_loss_at=NOW - timedelta(hours=13))
    assert check_order(limits, st, proposal()).passed


def test_max_open_and_meme_positions(limits):
    st = fresh_state(open_positions=[("ETH/USDT", "major", 10.0)] * 3, cash=70.0)
    assert not check_order(limits, st, proposal()).passed
    st = fresh_state(open_positions=[("PEPE/USDT", "meme", 5.0)], cash=95.0)
    v = check_order(limits, st, proposal(symbol="BONK/USDT", kind="meme", entry=1.0, stop=0.95, target=1.2))
    assert not v.passed and any("meme" in r for r in v.reasons)


def test_cash_reserve(limits):
    st = fresh_state(cash=42.0, open_positions=[("ETH/USDT", "major", 25.0), ("SOL/USDT", "major", 30.0)])
    v = check_order(limits, st, proposal())
    assert not v.passed and any("reserva" in r for r in v.reasons)


def test_liquidity_and_spread(limits):
    assert not check_order(limits, fresh_state(), proposal(spread_pct=0.5)).passed
    assert not check_order(limits, fresh_state(), proposal(volume_24h_usd=1e6)).passed


def test_trades_per_day(limits):
    assert not check_order(limits, fresh_state(trades_today=5), proposal()).passed


def test_below_exchange_minimum(limits):
    # meme com stop muito largo gera ordem menor que 5 USDT
    v = check_order(limits, fresh_state(), proposal(symbol="WIF/USDT", kind="meme", entry=1.0, stop=0.5, target=2.0))
    assert not v.passed and any("mínimo" in r for r in v.reasons)


def test_short_blocked_by_default_limits(limits):
    assert limits.allow_short is False
    v = check_order(limits, fresh_state(), proposal(side="short", entry=100.0, stop=103.0, target=94.0))
    assert not v.passed and any("short" in r for r in v.reasons)


def test_short_passes_only_when_limits_allow_it(limits):
    from dataclasses import replace
    lim = replace(limits, allow_short=True)
    v = check_order(lim, fresh_state(), proposal(side="short", entry=100.0, stop=103.0, target=94.0))
    assert v.passed, v.reasons
    # mesma distância do lado comprado: mesmo tamanho
    long_v = check_order(lim, fresh_state(), proposal(entry=100.0, stop=97.0, target=106.0))
    assert v.sizing.notional == pytest.approx(long_v.sizing.notional)


def test_short_requires_stop_above_and_target_below(limits):
    from dataclasses import replace
    lim = replace(limits, allow_short=True)
    v = check_order(lim, fresh_state(), proposal(side="short", entry=100.0, stop=97.0, target=106.0))
    assert not v.passed


NAN, INF = float("nan"), float("inf")
INVALIDO = ["número inválido na ordem ou no estado da conta"]


@pytest.mark.parametrize("campo", ["entry", "stop", "target", "spread_pct", "volume_24h_usd"])
@pytest.mark.parametrize("valor", [NAN, INF, -INF])
def test_numero_nao_finito_na_ordem_bloqueia(limits, campo, valor):
    v = check_order(limits, fresh_state(), proposal(**{campo: valor}))
    assert (v.passed, v.reasons, v.sizing) == (False, INVALIDO, None)


@pytest.mark.parametrize("campo", ["start_equity", "equity", "peak_equity", "cash", "pnl_today",
                                   "pnl_week"])
@pytest.mark.parametrize("valor", [NAN, INF, -INF])
def test_numero_nao_finito_no_estado_bloqueia(limits, campo, valor):
    v = check_order(limits, fresh_state(**{campo: valor}), proposal())
    assert (v.passed, v.reasons, v.sizing) == (False, INVALIDO, None)


@pytest.mark.parametrize("ordem", [{"entry": 0.0}, {"entry": -1.0}, {"stop": 0.0}, {"stop": -5.0},
                                   {"target": 0.0}, {"target": -1.0}, {"spread_pct": -0.01}])
def test_preco_ou_spread_impossivel_bloqueia(limits, ordem):
    v = check_order(limits, fresh_state(), proposal(**ordem))
    assert (v.passed, v.reasons) == (False, INVALIDO)


@pytest.mark.parametrize("equity", [0.0, -1.0])
def test_patrimonio_nao_positivo_bloqueia(limits, equity):
    v = check_order(limits, fresh_state(equity=equity), proposal())
    assert (v.passed, v.reasons) == (False, INVALIDO)
