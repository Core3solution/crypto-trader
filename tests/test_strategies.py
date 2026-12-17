import pandas as pd
import pytest

from trader_core.strategies import Breakout, OversoldPullback, STRATEGIES
from trader_core.synthetic import synthetic_bars
from tests.conftest import make_bars


def rising(n, vol=100.0):
    return [(100 + i, 100.5 + i, 99.5 + i, 100 + i, vol) for i in range(n)]


def test_breakout_needs_close_above_prior_high_and_volume():
    s = Breakout(lookback=5, trend=10, atr_n=3, vol_n=5, vol_x=1.5)
    rows = rising(12)
    rows.append((112, 130, 111, 125, 1000.0))  # rompe com volume 10x
    df = s.prepare(make_bars(rows))
    sig = s.signal(df, len(df) - 1)
    assert sig is not None
    close = 125
    assert sig.stop < close < sig.target
    assert (sig.target - close) == pytest.approx(s.rr * (close - sig.stop))


def test_breakout_ignores_low_volume():
    s = Breakout(lookback=5, trend=10, atr_n=3, vol_n=5, vol_x=1.5)
    rows = rising(12) + [(112, 130, 111, 125, 100.0)]
    df = s.prepare(make_bars(rows))
    assert s.signal(df, len(df) - 1) is None


def test_no_signal_during_warmup():
    s = Breakout()
    df = s.prepare(make_bars(rising(50)))
    assert all(s.signal(df, i) is None for i in range(len(df)))


def test_signal_does_not_change_when_future_bars_change():
    s = Breakout(lookback=5, trend=10, atr_n=3, vol_n=5, vol_x=1.5)
    base = rising(12) + [(112, 130, 111, 125, 1000.0)]
    a = s.prepare(make_bars(base + [(125, 126, 50, 60, 1)]))
    b = s.prepare(make_bars(base + [(125, 500, 120, 400, 1)]))
    i = len(base) - 1
    assert s.signal(a, i) == s.signal(b, i)


def test_oversold_pullback_only_in_uptrend():
    s = OversoldPullback(trend=20, rsi_n=5, rsi_max=30, atr_n=3)
    up = rising(30) + [(129, 129.5, 118, 119), (119, 119.5, 112, 113)]
    df = s.prepare(make_bars(up))
    # tendência de alta (close > SMA20) mas RSI despencou
    sig = s.signal(df, len(df) - 1)
    assert sig is not None and sig.stop < 113 < sig.target
    down = [(200 - i, 200.5 - i, 199.5 - i, 200 - i) for i in range(32)]
    df2 = s.prepare(make_bars(down))
    assert s.signal(df2, len(df2) - 1) is None


def test_registry():
    assert set(STRATEGIES) >= {"breakout", "pullback"}


def test_synthetic_is_deterministic_and_valid():
    a = synthetic_bars(500, seed=7)
    b = synthetic_bars(500, seed=7)
    pd.testing.assert_frame_equal(a, b)
    assert (a["high"] >= a[["open", "close"]].max(axis=1)).all()
    assert (a["low"] <= a[["open", "close"]].min(axis=1)).all()


def test_trend_donchian_entry_and_exit():
    from trader_core.strategies import TrendDonchian
    s = TrendDonchian(entry_n=5, exit_n=3, atr_n=3, atr_stop=2.0, trend=0)
    rows = [(100, 101, 99, 100)] * 8 + [(100, 106, 100, 105)]  # rompe a máxima de 5 barras
    df = s.prepare(make_bars(rows))
    sig = s.signal(df, len(df) - 1)
    assert sig is not None and sig.stop < 105 and sig.max_bars is None
    # depois cai abaixo da mínima das 3 barras anteriores: pede saída
    rows2 = rows + [(105, 107, 104, 106), (106, 106, 95, 96)]
    df2 = s.prepare(make_bars(rows2))
    assert not s.exit_signal(df2, len(df2) - 2)
    assert s.exit_signal(df2, len(df2) - 1)


def test_regime_filtered_forwards_exit_signal():
    from trader_core.strategies import RegimeFiltered, TrendDonchian
    reg = pd.Series(dtype=bool)
    w = RegimeFiltered(TrendDonchian(), reg)
    w2 = RegimeFiltered(Breakout(), reg)
    df = pd.DataFrame({"_exit": [True]})
    w.inner.exit_signal = lambda d, i: True
    assert w.exit_signal(df, 0) is True
    assert w2.exit_signal(df, 0) is False
