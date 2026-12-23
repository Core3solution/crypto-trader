"""Risk gate: dimensiona a posição e decide PASS/BLOCK para cada ordem.

Portado do método do trader-risk / trader-budget (day-trader-skill), adaptado
para cripto spot 24/7, com taxas e slippage no cálculo do risco e do R:R.
Código determinístico: o Claude propõe, este módulo decide.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from datetime import datetime, timedelta

from .limits import Limits


@dataclass
class AccountState:
    start_equity: float          # capital inicial em USDT (R$ 500 convertidos)
    equity: float                # patrimônio atual
    peak_equity: float           # maior patrimônio já atingido
    cash: float                  # USDT livre
    open_positions: list[tuple[str, str, float]] = field(default_factory=list)  # (símbolo, tipo, notional)
    trades_today: int = 0
    pnl_today: float = 0.0
    pnl_week: float = 0.0
    consecutive_losses: int = 0
    last_loss_at: datetime | None = None


@dataclass
class OrderProposal:
    symbol: str
    kind: str                    # "major" ou "meme"
    entry: float
    stop: float
    target: float
    qty: float | None
    spread_pct: float
    volume_24h_usd: float
    now: datetime
    side: str = "long"           # "short" só passa se limits.allow_short (hoje: só em backtest)
    slippage_pct: float = 0.0    # piso por ativo: só aumenta o custo, nunca reduz o dos limites


@dataclass
class Sizing:
    qty: float
    notional: float
    max_loss: float
    decided_by: str


@dataclass
class Verdict:
    passed: bool
    reasons: list[str]
    sizing: Sizing | None = None


def _costs(limits: Limits, kind: str, min_slippage_pct: float = 0.0) -> tuple[float, float]:
    fee = limits.fees["taker_pct"] / 100
    slip = max(limits.assumed_slippage_pct[kind], min_slippage_pct) / 100
    return fee, slip


def risk_per_unit(limits: Limits, entry: float, stop: float, kind: str,
                    min_slippage_pct: float = 0.0) -> float:
    """Perda por unidade se o stop for atingido (vale para compra e venda: usa a distância)."""
    fee, slip = _costs(limits, kind, min_slippage_pct)
    return abs(entry - stop) + (entry + stop) * (fee + slip)


def reward_per_unit(limits: Limits, entry: float, target: float, kind: str,
                    min_slippage_pct: float = 0.0) -> float:
    fee, slip = _costs(limits, kind, min_slippage_pct)
    return abs(target - entry) - (entry + target) * (fee + slip)


def size_position(limits: Limits, state: AccountState, entry: float, stop: float, kind: str,
                  min_slippage_pct: float = 0.0) -> Sizing:
    unit_risk = risk_per_unit(limits, entry, stop, kind, min_slippage_pct)
    budget = state.equity * limits.risk_per_trade_pct[kind] / 100
    caps = {
        "risk_per_trade_pct": budget / unit_risk * entry,
        "max_position_pct": state.equity * limits.max_position_pct[kind] / 100,
        "min_cash_reserve_pct": max(0.0, state.cash - state.equity * limits.min_cash_reserve_pct / 100),
    }
    decided_by = min(caps, key=caps.get)
    notional = caps[decided_by]
    qty = notional / entry
    return Sizing(qty=qty, notional=notional, max_loss=qty * unit_risk, decided_by=decided_by)


def _invalid_numbers(state: AccountState, order: OrderProposal) -> bool:
    """NaN passa por qualquer comparação de limite; por isso é barrado antes de todas."""
    numbers = (order.entry, order.stop, order.target, order.spread_pct, order.volume_24h_usd,
               state.start_equity, state.equity, state.peak_equity, state.cash,
               state.pnl_today, state.pnl_week, order.slippage_pct)
    return (not all(math.isfinite(n) for n in numbers)
            or min(order.entry, order.stop, order.target, state.equity) <= 0
            or order.spread_pct < 0 or order.slippage_pct < 0)


def check_order(limits: Limits, state: AccountState, order: OrderProposal) -> Verdict:
    if _invalid_numbers(state, order):
        return Verdict(False, ["número inválido na ordem ou no estado da conta"])
    reasons: list[str] = []
    eq0 = state.start_equity

    if order.kind not in ("major", "meme"):
        reasons.append(f"tipo desconhecido: {order.kind}")
        return Verdict(False, reasons)
    if order.side == "short":
        if not limits.allow_short:
            reasons.append("short proibido pelos limites (allow_short = false)")
        if order.stop <= order.entry:
            reasons.append("no short o stop precisa ficar acima da entrada")
        if order.target >= order.entry:
            reasons.append("no short o alvo precisa ficar abaixo da entrada")
    elif order.side != "long":
        reasons.append(f"lado desconhecido: {order.side}")
    else:
        if order.stop >= order.entry:
            reasons.append("stop precisa ficar abaixo da entrada")
        if order.target <= order.entry:
            reasons.append("alvo precisa ficar acima da entrada")
    if reasons:
        return Verdict(False, reasons)

    slip = order.slippage_pct
    rr = reward_per_unit(limits, order.entry, order.target, order.kind, slip) / risk_per_unit(
        limits, order.entry, order.stop, order.kind, slip)
    if rr < limits.min_reward_risk:
        reasons.append(f"R:R depois de taxas {rr:.2f} abaixo do mínimo {limits.min_reward_risk}")

    if state.pnl_today <= -eq0 * limits.daily_loss_limit_pct / 100:
        reasons.append("limite de perda diário atingido: sem novas entradas hoje")
    if state.pnl_week <= -eq0 * limits.weekly_loss_limit_pct / 100:
        reasons.append("limite de perda semanal atingido: pausa até a revisão")
    dd = (state.peak_equity - state.equity) / state.peak_equity * 100 if state.peak_equity else 0
    if dd >= limits.max_drawdown_pct:
        reasons.append(f"drawdown {dd:.1f}% no limite de {limits.max_drawdown_pct}%: sistema parado")
    if state.consecutive_losses >= limits.max_consecutive_losses and state.last_loss_at is not None:
        until = state.last_loss_at + timedelta(hours=limits.pause_after_consecutive_losses_hours)
        if order.now < until:
            reasons.append(f"{state.consecutive_losses} perdas seguidas: pausa até {until:%d/%m %H:%M} UTC")
    if state.trades_today >= limits.max_trades_per_day:
        reasons.append("número máximo de trades do dia atingido")
    if len(state.open_positions) >= limits.max_open_positions:
        reasons.append("número máximo de posições abertas")
    if order.kind == "meme":
        memes = sum(1 for _, k, _ in state.open_positions if k == "meme")
        if memes >= limits.max_open_meme_positions:
            reasons.append("já existe uma meme coin aberta")
    if any(sym == order.symbol for sym, _, _ in state.open_positions):
        reasons.append("já existe posição neste ativo")

    if order.spread_pct > limits.max_spread_pct:
        reasons.append(f"spread {order.spread_pct}% acima de {limits.max_spread_pct}%")
    if order.volume_24h_usd < limits.min_volume_24h_usd[order.kind]:
        reasons.append("volume 24h abaixo do mínimo de liquidez")

    available = state.cash - state.equity * limits.min_cash_reserve_pct / 100
    sizing = size_position(limits, state, order.entry, order.stop, order.kind, slip)
    if available < limits.min_order_usdt:
        reasons.append("reserva de caixa insuficiente para nova posição")
    elif sizing.notional < limits.min_order_usdt:
        reasons.append(f"ordem de {sizing.notional:.2f} USDT abaixo do mínimo da corretora "
                       f"({limits.min_order_usdt}); stop largo demais para o capital")

    return Verdict(not reasons, reasons, sizing)
