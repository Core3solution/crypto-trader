import pytest

from trader_core.metrics import max_drawdown_pct, trade_stats


class T:
    def __init__(self, pnl, r, fees=0.1):
        self.pnl, self.r_multiple, self.fees = pnl, r, fees


def test_trade_stats():
    s = trade_stats([T(2, 2), T(-1, -1), T(-1, -1), T(3, 3)])
    assert s["expectancy_r"] == pytest.approx(0.75)
    assert s["profit_factor"] == pytest.approx(2.5)
    assert s["payoff"] == pytest.approx(2.5)
    assert s["win_rate"] == 0.5


def test_trade_stats_empty():
    assert trade_stats([])["trades"] == 0


def test_max_drawdown():
    assert max_drawdown_pct([100, 120, 90, 130, 117]) == pytest.approx(25.0)
