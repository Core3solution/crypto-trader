import pandas as pd
import pytest

from trader_core import indicators as ind
from tests.conftest import make_bars


def test_atr_simple_mean_of_true_range():
    df = make_bars([(10, 11, 9, 10), (10, 12, 10, 11), (11, 11, 8, 9)])
    # TR: 2, max(2,|12-10|,|10-10|)=2, max(3,|11-11|,|8-11|)=3
    atr = ind.atr(df, 2)
    assert atr.iloc[2] == pytest.approx(2.5)
    assert pd.isna(atr.iloc[0])


def test_prior_high_excludes_current_bar():
    df = make_bars([(1, 5, 1, 2), (2, 3, 1, 2), (2, 10, 1, 9)])
    ph = ind.prior_high(df, 2)
    assert ph.iloc[2] == 5  # máxima das 2 barras ANTERIORES, sem a atual


def test_rsi_bounds():
    df = make_bars([(i, i + 1, i - 1, i) for i in range(1, 40)])
    r = ind.rsi(df["close"], 14)
    assert r.iloc[-1] == pytest.approx(100.0)


def test_rolling_quote_volume_24h_hourly():
    df = make_bars([(1, 1, 1, 1)] * 30, quote_volume=10.0)
    v = ind.rolling_quote_volume(df, bars=24)
    assert v.iloc[-1] == 240.0
