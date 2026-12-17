from datetime import timedelta

import pytest

from trader_core.backtest import Backtester, Signal
from trader_core.metrics import summarize
from tests.conftest import make_bars


class FireAt:
    """Estratégia de teste: dispara na barra i com stop/alvo fixos."""
    name = "teste"

    def __init__(self, at, stop, target, max_bars=None, side="long"):
        self.at, self.stop, self.target, self.max_bars, self.side = set(at), stop, target, max_bars, side

    def prepare(self, df):
        return df

    def signal(self, df, i):
        if i in self.at:
            return Signal(stop=self.stop, target=self.target, max_bars=self.max_bars, side=self.side)
        return None


def run(limits, rows, strat, kind="major", **kw):
    bt = Backtester(limits, capital_usdt=100.0, **kw)
    return bt.run({"BTCUSDT": make_bars(rows)}, strat, kinds={"BTCUSDT": kind})


FLAT = (100, 100.5, 99.5, 100)


def test_entry_at_next_bar_open_not_signal_close(limits):
    rows = [FLAT, (101, 102, 100.5, 101.5), (101.5, 200, 101, 150)]
    res = run(limits, rows, FireAt([0], stop=95, target=115))
    t = res.trades[0]
    assert t.entry_time == res_ts(rows, 1)
    assert t.entry_price == pytest.approx(101 * (1 + 0.0005))  # abertura + slippage
    assert t.exit_reason == "alvo"
    assert t.exit_price == pytest.approx(115 * (1 - 0.0005))


def res_ts(rows, i):
    return make_bars(rows)["ts"].iloc[i]


def test_stop_and_target_same_bar_assumes_stop(limits):
    rows = [FLAT, FLAT, (100, 120, 90, 100)]
    res = run(limits, rows, FireAt([0], stop=95, target=110))
    assert res.trades[0].exit_reason == "stop"
    assert res.trades[0].pnl < 0


def test_gap_below_stop_fills_at_open(limits):
    rows = [FLAT, FLAT, (90, 91, 85, 88)]
    res = run(limits, rows, FireAt([0], stop=95, target=110))
    t = res.trades[0]
    assert t.exit_reason == "stop (gap)"
    assert t.exit_price == pytest.approx(90 * (1 - 0.0005))
    assert t.r_multiple < -1  # gap faz perder mais que 1R


def test_fees_reduce_pnl(limits):
    rows = [FLAT, FLAT, (100, 111, 99.9, 110)]
    res = run(limits, rows, FireAt([0], stop=95, target=110))
    t = res.trades[0]
    gross = t.qty * (t.exit_price - t.entry_price)
    assert t.fees == pytest.approx(0.001 * t.qty * (t.entry_price + t.exit_price))
    assert t.pnl == pytest.approx(gross - t.fees)


def test_every_entry_goes_through_risk_gate(limits):
    # R:R de 1.0 é bloqueado pelo risk gate
    res = run(limits, [FLAT] * 4, FireAt([0], stop=95, target=105))
    assert res.trades == []
    assert any("R:R" in r for r in res.blocked)


def test_position_sized_by_risk_gate(limits):
    res = run(limits, [FLAT, FLAT, (100, 111, 99.9, 110)], FireAt([0], stop=95, target=110))
    assert res.trades[0].qty * res.trades[0].entry_price <= 30.0 + 1e-6  # teto 30% de 100


def test_time_exit_at_close(limits):
    rows = [FLAT, FLAT, FLAT, (100, 100.5, 99.5, 100.2)]
    res = run(limits, rows, FireAt([0], stop=95, target=110, max_bars=2))
    t = res.trades[0]
    assert t.exit_reason == "tempo"
    assert t.bars_held == 2


def test_open_position_closed_at_end_of_data(limits):
    res = run(limits, [FLAT] * 3, FireAt([0], stop=95, target=110))
    assert res.trades[0].exit_reason == "fim dos dados"


def test_no_second_entry_same_symbol_while_open(limits):
    res = run(limits, [FLAT] * 6, FireAt([0, 1, 2], stop=95, target=110))
    assert len(res.trades) == 1


def test_daily_trade_limit(limits):
    # alvo bate logo na barra de entrada; sinal a cada barra; máx. 5 trades/dia
    rows = [(100, 111, 99.9, 100)] * 20
    res = run(limits, rows, FireAt(range(0, 20), stop=95, target=110))
    assert len(res.trades) == 5
    assert any("trades do dia" in r for r in res.blocked)


def test_consecutive_losses_pause(limits):
    # perde na barra de entrada toda vez (stop), sinal toda barra
    rows = [(100, 100.5, 90, 100)] * 10
    res = run(limits, rows, FireAt(range(0, 10), stop=95, target=110))
    assert len(res.trades) == 3
    assert any("perdas seguidas" in r for r in res.blocked)


def test_mfe_mae_recorded(limits):
    rows = [FLAT, (100, 104, 97, 101), (101, 111, 100, 110)]
    t = run(limits, rows, FireAt([0], stop=95, target=110)).trades[0]
    assert t.mae_r < 0 < t.mfe_r


def test_equity_curve_and_metrics(limits):
    rows = [FLAT, FLAT, (100, 111, 99.9, 110), FLAT, FLAT, (100, 100.5, 90, 92)]
    res = run(limits, rows, FireAt([0, 3], stop=95, target=110))
    s = summarize(res)
    assert s["trades"] == 2
    assert s["win_rate"] == pytest.approx(0.5)
    assert s["profit_factor"] > 1
    assert s["max_drawdown_pct"] > 0
    assert s["final_equity"] == pytest.approx(100 + sum(t.pnl for t in res.trades))


def test_meme_kind_uses_meme_limits(limits):
    res = run(limits, [FLAT, FLAT, (100, 111, 99.9, 110)], FireAt([0], stop=95, target=120), kind="meme",
              volume_bars=1)
    t = res.trades[0]
    assert t.qty * t.entry_price <= 10.0 + 1e-6
    assert t.entry_price == pytest.approx(100 * 1.005)


def test_window_uses_history_for_indicators_but_trades_only_inside(limits):
    rows = [FLAT] * 10
    bars = make_bars(rows)
    bt = Backtester(limits, capital_usdt=100.0)
    res = bt.run({"BTCUSDT": bars}, FireAt(range(10), stop=95, target=110),
                 kinds={"BTCUSDT": "major"}, start=bars["ts"].iloc[5])
    assert res.trades and all(t.entry_time >= bars["ts"].iloc[6] for t in res.trades)
    assert res.equity_curve.index[0] >= bars["ts"].iloc[5]


class FireAndExitAt(FireAt):
    """Entra na barra i e pede saída no fechamento da barra j (sai na abertura de j+1)."""

    def __init__(self, at, exit_at, **kw):
        super().__init__(at, **kw)
        self.exit_at = set(exit_at)

    def exit_signal(self, df, i, side="long"):
        return i in self.exit_at


def test_strategy_exit_signal_closes_at_next_open(limits):
    rows = [FLAT, FLAT, (100, 104, 99, 103), (103.5, 104, 103, 103.8), FLAT]
    res = run(limits, rows, FireAndExitAt([0], exit_at=[2], stop=90, target=200))
    t = res.trades[0]
    assert t.exit_reason == "saída da estratégia"
    assert t.exit_time == res_ts(rows, 3)
    assert t.exit_price == pytest.approx(103.5 * (1 - 0.0005))


def test_exit_signal_executes_at_open_before_the_bar_range(limits):
    rows = [FLAT, FLAT, (100, 101, 80, 85), FLAT]
    res = run(limits, rows, FireAndExitAt([0], exit_at=[1], stop=90, target=200))
    # saída pedida no fechamento da barra 1 executa na abertura da barra 2 (100), antes do stop
    assert res.trades[0].exit_reason == "saída da estratégia"


@pytest.fixture
def short_limits(limits):
    from dataclasses import replace
    return replace(limits, allow_short=True)


def test_short_profits_when_price_falls(short_limits):
    rows = [FLAT, (100, 100.5, 99, 99.5), (99.5, 99.6, 89, 90)]
    res = run(short_limits, rows, FireAt([0], stop=105, target=90, side="short"), funding_pct_per_8h=0.0)
    t = res.trades[0]
    assert t.side == "short" and t.exit_reason == "alvo"
    assert t.entry_price == pytest.approx(100 * (1 - 0.0005))  # vende pagando slippage para baixo
    assert t.exit_price == pytest.approx(90 * (1 + 0.0005))    # recompra pagando slippage para cima
    assert t.pnl == pytest.approx(t.qty * (t.entry_price - t.exit_price) - t.fees)
    assert t.pnl > 0
    assert summarize(res)["final_equity"] == pytest.approx(100 + t.pnl)


def test_short_stop_and_gap(short_limits):
    rows = [FLAT, FLAT, (100, 106, 99, 104)]
    t = run(short_limits, rows, FireAt([0], stop=105, target=90, side="short"), funding_pct_per_8h=0.0).trades[0]
    assert t.exit_reason == "stop" and t.pnl < 0
    rows = [FLAT, FLAT, (110, 111, 108, 109)]
    t = run(short_limits, rows, FireAt([0], stop=105, target=90, side="short"), funding_pct_per_8h=0.0).trades[0]
    assert t.exit_reason == "stop (gap)" and t.r_multiple < -1


def test_short_pays_funding(short_limits):
    rows = [FLAT] * 10
    a = run(short_limits, rows, FireAt([0], stop=105, target=90, side="short"), funding_pct_per_8h=0.0).trades[0]
    b = run(short_limits, rows, FireAt([0], stop=105, target=90, side="short"), funding_pct_per_8h=0.01).trades[0]
    assert b.pnl < a.pnl
    hours = (b.exit_time - b.entry_time).total_seconds() / 3600
    assert a.pnl - b.pnl == pytest.approx(b.qty * b.entry_price * 0.0001 * hours / 8, rel=1e-6)


def test_short_blocked_with_default_limits(limits):
    res = run(limits, [FLAT] * 4, FireAt([0], stop=105, target=90, side="short"))
    assert res.trades == [] and any("short" in r for r in res.blocked)
