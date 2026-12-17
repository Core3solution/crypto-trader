import pandas as pd

from trader_core import paper
from trader_core.backtest import Signal
from tests.conftest import make_bars
from datetime import timedelta


class FireAt:
    name = "teste"

    def __init__(self, at):
        self.at = set(at)

    def prepare(self, df):
        return df

    def signal(self, df, i):
        return Signal(stop=90, target=200) if i in self.at else None


FLAT = (100, 100.5, 99.5, 100)


def test_forward_only_counts_trades_after_start(limits):
    bars = make_bars([FLAT] * 10, step=timedelta(days=1))
    start = bars["ts"].iloc[5]
    rep = paper.forward({"BTCUSDT": bars}, FireAt([1, 6]), limits, capital=100.0, start=start)
    assert all(t.entry_time >= start for t in rep.closed + rep.open)
    # posição ainda aberta no fim não conta como trade fechado
    assert len(rep.open) == 1 and rep.closed == []


def test_next_signals_use_last_closed_bar(limits):
    bars = make_bars([FLAT] * 10, step=timedelta(days=1))
    rep = paper.forward({"BTCUSDT": bars}, FireAt([9]), limits, capital=100.0, start=bars["ts"].iloc[5])
    assert [s for s, _ in rep.next_signals] == ["BTCUSDT"]


def test_render_mentions_progress_toward_30(limits):
    bars = make_bars([FLAT] * 10, step=timedelta(days=1))
    rep = paper.forward({"BTCUSDT": bars}, FireAt([6]), limits, capital=100.0, start=bars["ts"].iloc[5])
    md = paper.render(rep, brl_per_usdt=5.0)
    assert "0 de 30" in md and "Posições abertas" in md


def test_candidate_is_frozen():
    c = paper.CANDIDATE
    assert c["interval"] == "1d" and c["regime"] == 50 and c["strategy"] == "breakout"
    assert c["start"] == "2026-12-17"
