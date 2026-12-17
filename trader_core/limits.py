"""Carrega os limites de risco de config/limits.json."""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any


@dataclass(frozen=True)
class Limits:
    capital_brl: float
    mode: str
    risk_per_trade_pct: dict[str, float]
    max_position_pct: dict[str, float]
    min_cash_reserve_pct: float
    max_open_positions: int
    max_open_meme_positions: int
    max_trades_per_day: int
    daily_loss_limit_pct: float
    weekly_loss_limit_pct: float
    max_drawdown_pct: float
    max_consecutive_losses: int
    pause_after_consecutive_losses_hours: float
    min_reward_risk: float
    max_spread_pct: float
    min_volume_24h_usd: dict[str, float]
    min_order_usdt: float
    fees: dict[str, float]
    assumed_slippage_pct: dict[str, float]
    dex_meme_filters: dict[str, Any] = field(default_factory=dict)
    allow_leverage: bool = False
    allow_short: bool = False
    allow_futures: bool = False
    allow_withdrawals: bool = False


def load_limits(path: str | Path) -> Limits:
    raw = json.loads(Path(path).read_text(encoding="utf-8"))
    raw = {k: v for k, v in raw.items() if not k.startswith("_")}
    limits = Limits(**raw)
    if limits.mode != "demo" and (limits.allow_leverage or limits.allow_withdrawals):
        raise ValueError("alavancagem e saque continuam proibidos fora da demo")
    return limits
