from datetime import timedelta

import pandas as pd

from trader_core.backtest import Signal
from trader_core.indicators import daily_regime
from trader_core.strategies import RegimeFiltered
from tests.conftest import T0, make_bars


def hourly(closes_per_day):
    """Uma barra por hora; cada dia repete o fechamento dado."""
    rows = []
    for c in closes_per_day:
        rows += [(c, c, c, c)] * 24
    return make_bars(rows)


def test_regime_uses_only_completed_days():
    # 5 dias subindo, depois um dia despencando
    btc = hourly([100, 101, 102, 103, 104, 50])
    reg = daily_regime(btc, n_days=3)
    at = lambda day, hour: bool(reg.asof(pd.Timestamp(T0 + timedelta(days=day, hours=hour))))
    # dia 3 (índice) já tem 3 dias completos antes (0,1,2): 102 > média(100,101,102)
    assert at(3, 0)
    # durante o dia 5 (queda) ainda vale o fechamento do dia 4: alta
    assert at(5, 23)
    # sem histórico suficiente: falso
    assert not at(1, 5)


def test_regime_turns_off_after_a_down_day_closes():
    btc = hourly([100, 101, 102, 103, 104, 50, 50])
    reg = daily_regime(btc, n_days=3)
    assert not bool(reg.asof(pd.Timestamp(T0 + timedelta(days=6, hours=0))))


class Always:
    name = "always"

    def prepare(self, df):
        return df

    def signal(self, df, i):
        return Signal(stop=1.0, target=1e9)


def test_regime_filtered_blocks_signals_when_regime_off():
    btc = hourly([100, 101, 102, 103, 104, 50, 50, 50])
    reg = daily_regime(btc, n_days=3)
    s = RegimeFiltered(Always(), reg)
    df = s.prepare(btc.copy())
    on = df.index[df["ts"] == pd.Timestamp(T0 + timedelta(days=4, hours=2))][0]
    off = df.index[df["ts"] == pd.Timestamp(T0 + timedelta(days=7, hours=2))][0]
    assert s.signal(df, on) is not None
    assert s.signal(df, off) is None
    assert s.name == "always+regime"


def test_parse_params():
    from trader_core.run_backtest import parse_params
    assert parse_params(["rr=3", "lookback=55", "atr_stop=2.5"]) == {"rr": 3, "lookback": 55, "atr_stop": 2.5}


def test_cli_runs_with_regime_on_synthetic(tmp_path, monkeypatch):
    from trader_core import run_backtest
    monkeypatch.setattr(run_backtest, "REPORT_DIR", tmp_path)
    assert run_backtest.main(["--synthetic", "--symbols", "BTCUSDT,ETHUSDT", "--regime", "20"]) == 0
    md = next(tmp_path.glob("*.md")).read_text(encoding="utf-8")
    assert "média de 20 dias" in md


def test_cli_accepts_until_without_since(tmp_path, monkeypatch):
    from trader_core import run_backtest
    monkeypatch.setattr(run_backtest, "REPORT_DIR", tmp_path)
    assert run_backtest.main(["--synthetic", "--symbols", "BTCUSDT", "--until", "2099-01-01"]) == 0


def test_cli_short_and_switch_do_not_touch_limits_file(tmp_path, monkeypatch):
    from trader_core import run_backtest
    from trader_core.limits import load_limits
    monkeypatch.setattr(run_backtest, "REPORT_DIR", tmp_path)
    assert run_backtest.main(["--synthetic", "--symbols", "BTCUSDT", "--side", "short", "--regime", "20"]) == 0
    assert run_backtest.main(["--synthetic", "--symbols", "BTCUSDT", "--side", "switch", "--regime", "20",
                              "--strategy", "trend"]) == 0
    assert load_limits(run_backtest.ROOT / "config" / "limits.json").allow_short is False
