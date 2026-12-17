"""Motor de backtest barra a barra, com taxas, slippage e o risk gate real.

Regras de execução (conservadoras, para não enganar a gente mesmo):
- O sinal usa só a barra fechada i. A entrada é a mercado na ABERTURA da barra i+1.
- Toda entrada passa por `risk.check_order` com o estado da conta naquele momento;
  o tamanho da posição é o que o risk gate calcular. Ordem bloqueada não entra.
- Compra paga slippage para cima, venda paga slippage para baixo, e taxa de
  taker nos dois lados (valores de `config/limits.json`).
- Na mesma barra: abertura abaixo do stop sai na abertura (gap); se a barra
  toca stop e alvo, assume o stop (não dá para saber a ordem dentro da barra).
- Compra por padrão. Venda a descoberto (short 1x, como em futuros sem alavancagem)
  só quando os limites permitem (`allow_short`), o que hoje só acontece em backtest.
  O short paga funding (padrão 0,01% a cada 8h, contado como taxa).
"""
from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field
from typing import Protocol

import pandas as pd

from . import indicators as ind
from .limits import Limits
from .risk import AccountState, OrderProposal, check_order, risk_per_unit

MEME_BASES = {"DOGE", "SHIB", "PEPE", "BONK", "WIF", "FLOKI", "BOME", "MEME", "PENGU", "TRUMP", "NEIRO", "1000SATS"}


def kind_of(symbol: str) -> str:
    base = symbol.upper().removesuffix("USDT").removesuffix("/")
    return "meme" if base in MEME_BASES else "major"


@dataclass
class Signal:
    stop: float
    target: float
    max_bars: int | None = None
    note: str = ""
    side: str = "long"


class Strategy(Protocol):
    name: str

    def prepare(self, df: pd.DataFrame) -> pd.DataFrame: ...

    def signal(self, df: pd.DataFrame, i: int) -> Signal | None: ...


@dataclass
class Trade:
    symbol: str
    kind: str
    strategy: str
    entry_time: pd.Timestamp
    entry_price: float
    qty: float
    stop: float
    target: float
    planned_risk: float
    exit_time: pd.Timestamp | None = None
    exit_price: float | None = None
    exit_reason: str = ""
    fees: float = 0.0
    pnl: float = 0.0
    r_multiple: float = 0.0
    bars_held: int = 0
    mfe_r: float = 0.0
    mae_r: float = 0.0
    max_bars: int | None = None
    note: str = ""
    side: str = "long"
    _hi: float = 0.0
    _lo: float = float("inf")


@dataclass
class Result:
    trades: list[Trade]
    equity_curve: pd.Series
    blocked: Counter = field(default_factory=Counter)
    start_equity: float = 0.0
    signals: int = 0


class Backtester:
    def __init__(self, limits: Limits, capital_usdt: float, assumed_spread_pct: float = 0.02,
                 volume_bars: int = 24, funding_pct_per_8h: float = 0.01):
        self.funding = funding_pct_per_8h / 100
        self.limits = limits
        self.capital = capital_usdt
        self.spread = assumed_spread_pct
        self.volume_bars = volume_bars

    # custos
    def _slip(self, kind: str) -> float:
        return self.limits.assumed_slippage_pct[kind] / 100

    def _fee(self) -> float:
        return self.limits.fees["taker_pct"] / 100

    def run(self, data: dict[str, pd.DataFrame], strategy: Strategy,
            kinds: dict[str, str] | None = None, start=None, end=None) -> Result:
        """`start`/`end` limitam onde se opera; as barras anteriores servem só de histórico
        para os indicadores (permite separar dentro e fora da amostra sem perder o aquecimento)."""
        kinds = kinds or {s: kind_of(s) for s in data}
        frames = {}
        for sym, df in data.items():
            d = strategy.prepare(df.reset_index(drop=True).copy())
            d["_vol24"] = ind.rolling_quote_volume(d, self.volume_bars)
            frames[sym] = d
        # linha do tempo única: (ts, símbolo, índice da barra)
        timeline = sorted(((ts, sym, i) for sym, d in frames.items() for i, ts in enumerate(d["ts"])),
                          key=lambda x: (x[0], x[1]))

        st = AccountState(start_equity=self.capital, equity=self.capital,
                          peak_equity=self.capital, cash=self.capital)
        open_pos: dict[str, Trade] = {}
        pending: dict[str, Signal] = {}
        exit_pending: dict[str, bool] = {}
        has_exit = hasattr(strategy, "exit_signal")
        last_close: dict[str, float] = {}
        last_ts: dict[str, pd.Timestamp] = {}
        trades: list[Trade] = []
        blocked: Counter = Counter()
        signals = 0
        curve: dict[pd.Timestamp, float] = {}
        day = week = None

        start = pd.Timestamp(start) if start is not None else None
        end = pd.Timestamp(end) if end is not None else None
        for ts, sym, i in timeline:
            if (start is not None and ts < start) or (end is not None and ts >= end):
                continue
            d = frames[sym]
            bar = d.iloc[i]
            kind = kinds[sym]
            # virada de dia/semana (UTC) zera os contadores
            if ts.date() != day:
                day = ts.date()
                st.trades_today, st.pnl_today = 0, 0.0
            if ts.isocalendar()[:2] != week:
                week = ts.isocalendar()[:2]
                st.pnl_week = 0.0

            # 1) entrada pendente na abertura desta barra
            sig = pending.pop(sym, None)
            if sig is not None and sym not in open_pos:
                t = self._try_enter(st, sym, kind, strategy.name, sig, bar, blocked)
                if t is not None:
                    open_pos[sym] = t

            # 2a) saída pedida pela estratégia no fechamento anterior: executa na abertura
            t = open_pos.get(sym)
            if t is not None and exit_pending.pop(sym, False):
                t.bars_held += 1
                self._close(st, t, self._exit_px(t, float(bar["open"])), "saída da estratégia", ts)
                trades.append(open_pos.pop(sym))
                t = None
            # 2b) saída (stop/alvo/tempo) dentro desta barra
            if t is not None:
                t.bars_held += 1
                done = self._check_exit(t, bar)
                if done:
                    self._close(st, t, *done, ts)
                    trades.append(open_pos.pop(sym))

            # 2c) estratégia pode pedir saída no fechamento (executa na próxima abertura)
            if sym in open_pos and has_exit and strategy.exit_signal(d, i, side=open_pos[sym].side):
                exit_pending[sym] = True

            # 3) sinal no fechamento desta barra (executa na próxima abertura)
            nxt_ok = i + 1 < len(d) and (end is None or d["ts"].iloc[i + 1] < end)
            if sym not in open_pos and nxt_ok:
                s = strategy.signal(d, i)
                if s is not None:
                    signals += 1
                    pending[sym] = s

            last_close[sym] = float(bar["close"])
            last_ts[sym] = ts
            st.equity = st.cash + sum(self._value(p, last_close[s]) for s, p in open_pos.items())
            st.peak_equity = max(st.peak_equity, st.equity)
            curve[ts] = st.equity

        for sym, t in list(open_pos.items()):
            px = self._exit_px(t, last_close[sym])
            self._close(st, t, px, "fim dos dados", last_ts[sym])
            trades.append(t)
        if curve:
            curve[max(curve)] = st.cash
        return Result(trades=trades, equity_curve=pd.Series(curve, dtype=float), blocked=blocked,
                      start_equity=self.capital, signals=signals)

    def _try_enter(self, st, sym, kind, strat_name, sig, bar, blocked) -> Trade | None:
        entry_ref = float(bar["open"])
        short = sig.side == "short"
        if (entry_ref >= sig.stop) if short else (entry_ref <= sig.stop):
            blocked["abriu além do stop (sinal perdido)"] += 1
            return None
        if (entry_ref <= sig.target) if short else (entry_ref >= sig.target):
            blocked["abriu além do alvo (sinal perdido)"] += 1
            return None
        order = OrderProposal(symbol=sym, kind=kind, entry=entry_ref, stop=sig.stop, target=sig.target,
                              qty=None, spread_pct=self.spread, volume_24h_usd=float(bar["_vol24"]),
                              now=bar["ts"].to_pydatetime(), side=sig.side)
        v = check_order(self.limits, st, order)
        if not v.passed:
            for r in v.reasons:
                blocked[_reason_key(r)] += 1
            return None
        qty = v.sizing.qty
        fill = entry_ref * (1 - self._slip(kind)) if short else entry_ref * (1 + self._slip(kind))
        fee = qty * fill * self._fee()
        st.cash -= qty * fill + fee  # no short, o valor fica como margem (1x)
        st.trades_today += 1
        st.open_positions.append((sym, kind, qty * fill))
        planned = qty * risk_per_unit(self.limits, entry_ref, sig.stop, kind)
        return Trade(symbol=sym, kind=kind, strategy=strat_name, entry_time=bar["ts"], entry_price=fill,
                     qty=qty, stop=sig.stop, target=sig.target, planned_risk=planned, fees=fee,
                     max_bars=sig.max_bars, note=sig.note, side=sig.side, _hi=fill, _lo=fill)

    def _value(self, t: Trade, price: float) -> float:
        """Valor da posição a preço de mercado (short 1x: margem + ganho/perda)."""
        if t.side == "short":
            return t.qty * (2 * t.entry_price - price)
        return t.qty * price

    def _exit_px(self, t: Trade, price: float) -> float:
        slip = self._slip(t.kind)
        return price * (1 + slip) if t.side == "short" else price * (1 - slip)

    def _check_exit(self, t: Trade, bar) -> tuple[float, str] | None:
        o, h, l, c = (float(bar[k]) for k in ("open", "high", "low", "close"))
        t._hi, t._lo = max(t._hi, h), min(t._lo, l)
        if t.side == "short":
            if o >= t.stop:
                return self._exit_px(t, o), "stop (gap)"
            if h >= t.stop:
                return self._exit_px(t, t.stop), "stop"
            if o <= t.target:
                return self._exit_px(t, o), "alvo"
            if l <= t.target:
                return self._exit_px(t, t.target), "alvo"
            if t.max_bars is not None and t.bars_held >= t.max_bars:
                return self._exit_px(t, c), "tempo"
            return None
        slip = self._slip(t.kind)
        if o <= t.stop:
            return o * (1 - slip), "stop (gap)"
        if l <= t.stop:
            return t.stop * (1 - slip), "stop"
        if o >= t.target:
            return o * (1 - slip), "alvo"
        if h >= t.target:
            return t.target * (1 - slip), "alvo"
        if t.max_bars is not None and t.bars_held >= t.max_bars:
            return c * (1 - slip), "tempo"
        return None

    def _close(self, st: AccountState, t: Trade, price: float, reason: str, ts) -> None:
        fee = t.qty * price * self._fee()
        if t.side == "short" and self.funding:
            hours = (pd.Timestamp(ts) - pd.Timestamp(t.entry_time)).total_seconds() / 3600
            fee += t.qty * t.entry_price * self.funding * hours / 8
        t.exit_price, t.exit_reason, t.exit_time = price, reason, ts
        t.fees += fee
        sign = -1 if t.side == "short" else 1
        t.pnl = sign * t.qty * (price - t.entry_price) - t.fees
        t.r_multiple = t.pnl / t.planned_risk if t.planned_risk else 0.0
        best, worst = (t._lo, t._hi) if t.side == "short" else (t._hi, t._lo)
        t.mfe_r = sign * t.qty * (best - t.entry_price) / t.planned_risk if t.planned_risk else 0.0
        t.mae_r = sign * t.qty * (worst - t.entry_price) / t.planned_risk if t.planned_risk else 0.0
        st.cash += self._value(t, price) - fee
        st.open_positions = [p for p in st.open_positions if p[0] != t.symbol]
        st.pnl_today += t.pnl
        st.pnl_week += t.pnl
        if t.pnl < 0:
            st.consecutive_losses += 1
            st.last_loss_at = ts.to_pydatetime() if hasattr(ts, "to_pydatetime") else ts
        else:
            st.consecutive_losses = 0


def _reason_key(reason: str) -> str:
    """Agrupa motivos de bloqueio que trazem números variáveis."""
    for key in ("R:R", "perdas seguidas", "drawdown", "abaixo do mínimo da corretora", "spread"):
        if key in reason:
            return {"R:R": "R:R depois de taxas abaixo do mínimo",
                    "perdas seguidas": "pausa por perdas seguidas",
                    "drawdown": "drawdown máximo atingido: sistema parado",
                    "abaixo do mínimo da corretora": "ordem abaixo do mínimo da corretora",
                    "spread": "spread acima do máximo"}[key]
    return reason
