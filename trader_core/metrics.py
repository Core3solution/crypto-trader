"""Métricas do backtest, sempre líquidas de taxas e slippage (docs/RISCO_E_MONITORAMENTO.md §2)."""
from __future__ import annotations

from collections import Counter
from typing import Iterable, Sequence


def max_drawdown_pct(equity: Iterable[float]) -> float:
    peak, worst = float("-inf"), 0.0
    for e in equity:
        peak = max(peak, e)
        if peak > 0:
            worst = max(worst, (peak - e) / peak * 100)
    return worst


def trade_stats(trades: Sequence) -> dict:
    n = len(trades)
    if n == 0:
        return {"trades": 0}
    wins = [t for t in trades if t.pnl > 0]
    losses = [t for t in trades if t.pnl <= 0]
    gross_win = sum(t.pnl for t in wins)
    gross_loss = -sum(t.pnl for t in losses)
    avg_win = gross_win / len(wins) if wins else 0.0
    avg_loss = gross_loss / len(losses) if losses else 0.0
    fees = sum(t.fees for t in trades)
    gross_before_fees = sum(t.pnl + t.fees for t in trades if t.pnl + t.fees > 0)
    return {
        "trades": n,
        "win_rate": len(wins) / n,
        "expectancy_r": sum(t.r_multiple for t in trades) / n,
        "profit_factor": gross_win / gross_loss if gross_loss else float("inf"),
        "payoff": avg_win / avg_loss if avg_loss else float("inf"),
        "net_pnl": gross_win - gross_loss,
        "fees": fees,
        "fees_pct_of_gross_profit": fees / gross_before_fees * 100 if gross_before_fees else float("inf"),
    }


def summarize(result) -> dict:
    out = trade_stats(result.trades)
    curve = list(result.equity_curve.values)
    final = curve[-1] if curve else result.start_equity
    out.update({
        "signals": result.signals,
        "start_equity": result.start_equity,
        "final_equity": final,
        "return_pct": (final / result.start_equity - 1) * 100,
        "max_drawdown_pct": max_drawdown_pct([result.start_equity] + curve),
        "avg_bars_held": (sum(t.bars_held for t in result.trades) / len(result.trades)) if result.trades else 0,
        "exit_reasons": dict(Counter(t.exit_reason for t in result.trades)),
        "blocked": dict(result.blocked.most_common()),
    })
    if result.trades:
        out["avg_mfe_r"] = sum(t.mfe_r for t in result.trades) / len(result.trades)
        out["avg_mae_r"] = sum(t.mae_r for t in result.trades) / len(result.trades)
    return out
