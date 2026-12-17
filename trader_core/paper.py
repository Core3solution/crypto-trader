"""Simulação em papel da estratégia candidata: só registra sinais e trades, não envia ordens.

Uso (uma vez por dia, depois do fechamento diário 00:00 UTC):
    python -m trader_core.paper

Baixa os candles diários mais recentes (dados públicos), roda o mesmo motor do backtest
a partir de CANDIDATE["start"] e escreve o diário em journal/paper/. A estratégia e os
parâmetros ficam congelados: mudar qualquer coisa reinicia a contagem dos 30 trades.
O short aqui é só simulado; config/limits.json continua com allow_short = false.
"""
from __future__ import annotations

import argparse
import sys
from dataclasses import dataclass, replace
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

from . import data
from .backtest import Backtester, Trade, kind_of
from .indicators import daily_regime
from .limits import Limits, load_limits
from .metrics import trade_stats
from .strategies import STRATEGIES, RegimeSwitch

ROOT = Path(__file__).resolve().parents[1]
JOURNAL = ROOT / "journal" / "paper"

CANDIDATE = {
    "symbols": ["BTCUSDT", "ETHUSDT", "SOLUSDT", "BNBUSDT", "XRPUSDT", "ADAUSDT",
                "AVAXUSDT", "LINKUSDT", "LTCUSDT", "DOTUSDT", "TRXUSDT", "BCHUSDT"],
    "interval": "1d",
    "strategy": "breakout",
    "regime": 50,
    "start": "2026-12-17",
    "history_since": "2023-01-01",
}
MIN_TRADES = 30


@dataclass
class PaperReport:
    start: pd.Timestamp
    as_of: pd.Timestamp
    closed: list[Trade]
    open: list[Trade]
    next_signals: list[tuple[str, object]]
    equity: float
    capital: float


def build_candidate(btc: pd.DataFrame):
    make = STRATEGIES[CANDIDATE["strategy"]]
    return RegimeSwitch(make(), make(side="short"), daily_regime(btc, CANDIDATE["regime"]))


def forward(frames: dict[str, pd.DataFrame], strategy, limits: Limits, capital: float,
            start: pd.Timestamp) -> PaperReport:
    res = Backtester(limits, capital_usdt=capital).run(frames, strategy, start=start)
    closed = [t for t in res.trades if t.exit_reason != "fim dos dados"]
    still_open = [t for t in res.trades if t.exit_reason == "fim dos dados"]
    open_syms = {t.symbol for t in still_open}
    nxt = []
    for sym, df in frames.items():
        if sym in open_syms or df.empty:
            continue
        d = strategy.prepare(df.reset_index(drop=True).copy())
        s = strategy.signal(d, len(d) - 1)
        if s is not None:
            nxt.append((sym, s))
    as_of = max(df["ts"].iloc[-1] for df in frames.values())
    equity = float(res.equity_curve.iloc[-1]) if len(res.equity_curve) else capital
    return PaperReport(start=start, as_of=as_of, closed=closed, open=still_open, next_signals=nxt,
                       equity=equity, capital=capital)


def render(rep: PaperReport, brl_per_usdt: float) -> str:
    n = len(rep.closed)
    lines = [f"# Simulação em papel: rompimento diário com troca por regime do BTC", "",
             f"- Início: {rep.start:%Y-%m-%d}; dados até o candle de {rep.as_of:%Y-%m-%d} (UTC)",
             f"- Trades fechados: **{n} de {MIN_TRADES}** necessários para avaliar",
             f"- Patrimônio simulado: {rep.equity:.2f} USDT (R$ {rep.equity * brl_per_usdt:,.2f}) "
             f"de {rep.capital:.2f} USDT iniciais", ""]
    if n:
        s = trade_stats(rep.closed)
        pf = "∞" if s["profit_factor"] == float("inf") else f"{s['profit_factor']:.2f}"
        lines += [f"Resultado fechado: {s['net_pnl']:.2f} USDT (R$ {s['net_pnl'] * brl_per_usdt:,.2f}), "
                  f"acerto {s['win_rate'] * 100:.0f}%, profit factor {pf}, expectativa {s['expectancy_r']:.2f} R", ""]
    lines += ["## Posições abertas", ""]
    if rep.open:
        lines += ["| Moeda | Lado | Entrada | Preço | Stop | Alvo | Resultado se fechasse agora |", "|---|---|---|---|---|---|---|"]
        for t in rep.open:
            lines.append(f"| {t.symbol} | {'compra' if t.side == 'long' else 'venda'} | {t.entry_time:%d/%m} "
                         f"{t.entry_price:.6g} | {t.exit_price:.6g} | {t.stop:.6g} | {t.target:.6g} | {t.pnl:+.2f} USDT |")
    else:
        lines.append("Nenhuma.")
    lines += ["", "## Sinais para a abertura de amanhã (passam pelo risk gate na entrada)", ""]
    if rep.next_signals:
        for sym, s in rep.next_signals:
            lines.append(f"- {sym}: {'compra' if s.side == 'long' else 'venda'}, stop {s.stop:.6g}, alvo {s.target:.6g} ({s.note})")
    else:
        lines.append("Nenhum.")
    lines += ["", "## Trades fechados", ""]
    if rep.closed:
        lines += ["| Moeda | Lado | Entrada | Saída | Motivo | Resultado | R |", "|---|---|---|---|---|---|---|"]
        for t in rep.closed:
            lines.append(f"| {t.symbol} | {'compra' if t.side == 'long' else 'venda'} | {t.entry_time:%d/%m/%y} "
                         f"| {t.exit_time:%d/%m/%y} | {t.exit_reason} | {t.pnl:+.2f} USDT | {t.r_multiple:+.2f} |")
    else:
        lines.append("Nenhum ainda.")
    lines += ["", "Nenhuma ordem é enviada: é só registro. Short simulado (limits.json segue proibindo)."]
    return "\n".join(lines) + "\n"


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(prog="python -m trader_core.paper")
    ap.add_argument("--brl-per-usdt", type=float, default=5.5)
    ap.add_argument("--no-fetch", action="store_true", help="usa só o cache local")
    ap.add_argument("--out", type=Path, default=JOURNAL)
    a = ap.parse_args(argv)
    c = CANDIDATE
    if not a.no_fetch:
        since = datetime.fromisoformat(c["history_since"]).replace(tzinfo=timezone.utc)
        for sym in c["symbols"]:
            data.update(sym, c["interval"], since)
    limits = replace(load_limits(ROOT / "config" / "limits.json"), allow_short=True)  # só em memória
    lo = pd.Timestamp("2024-01-01", tz="UTC")
    frames = {s: data.load(s, c["interval"]) for s in c["symbols"]}
    btc = frames["BTCUSDT"]
    frames = {s: d[d["ts"] >= lo].reset_index(drop=True) for s, d in frames.items()}
    capital = limits.capital_brl / a.brl_per_usdt
    rep = forward(frames, build_candidate(btc), limits, capital, pd.Timestamp(c["start"], tz="UTC"))
    md = render(rep, a.brl_per_usdt)
    a.out.mkdir(parents=True, exist_ok=True)
    (a.out / f"{rep.as_of:%Y-%m-%d}.md").write_text(md, encoding="utf-8")
    (a.out / "ULTIMO.md").write_text(md, encoding="utf-8")
    print(md)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
