"""Auditoria on-chain de uma carteira: o histórico real dela, não o que o ranking mostra.

Agrupa os swaps de cada token em "rodadas" (da primeira compra até a posição voltar a ~zero)
e mede o resultado líquido em SOL. Os critérios para seguir uma carteira ficam em
config/copy_trade.json ("audit"). Swaps em USD são convertidos para SOL pela cotação dada.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta
from statistics import median

from .swaps import Swap

CLOSED_FRACTION = 0.05   # posição abaixo de 5% do máximo = rodada encerrada


@dataclass
class Round:
    mint: str
    opened: datetime
    closed: datetime | None = None
    cost_sol: float = 0.0
    proceeds_sol: float = 0.0
    held: float = 0.0
    peak: float = 0.0

    @property
    def pnl_sol(self) -> float:
        return self.proceeds_sol - self.cost_sol

    @property
    def ret(self) -> float:
        return self.pnl_sol / self.cost_sol if self.cost_sol else 0.0

    @property
    def hold(self) -> timedelta:
        return (self.closed or self.opened) - self.opened


@dataclass
class AuditResult:
    wallet: str
    rounds: list[Round]
    open_rounds: list[Round]
    unmatched_sells: int
    passed: bool = False
    reasons: list[str] = field(default_factory=list)

    @property
    def n(self) -> int:
        return len(self.rounds)

    @property
    def pnl_sol(self) -> float:
        return sum(r.pnl_sol for r in self.rounds)

    @property
    def win_rate(self) -> float:
        return sum(r.pnl_sol > 0 for r in self.rounds) / self.n if self.n else 0.0

    @property
    def profit_factor(self) -> float:
        gains = sum(r.pnl_sol for r in self.rounds if r.pnl_sol > 0)
        losses = -sum(r.pnl_sol for r in self.rounds if r.pnl_sol < 0)
        return gains / losses if losses else (float("inf") if gains else 0.0)

    @property
    def median_hold(self) -> timedelta:
        return median([r.hold for r in self.rounds]) if self.rounds else timedelta(0)

    @property
    def top_trade_share(self) -> float:
        """Fração do lucro total que veio da melhor rodada (sorte concentrada)."""
        total = self.pnl_sol
        if total <= 0 or not self.rounds:
            return 1.0
        return max(r.pnl_sol for r in self.rounds) / total


def _sol(swap: Swap, sol_usd: float) -> float:
    return swap.quote_amount if swap.quote == "SOL" else swap.quote_amount / sol_usd


def build_rounds(swaps: list[Swap], sol_usd: float) -> tuple[list[Round], list[Round], int]:
    open_by_mint: dict[str, Round] = {}
    done: list[Round] = []
    unmatched = 0
    for s in sorted(swaps, key=lambda x: x.ts):
        r = open_by_mint.get(s.mint)
        if s.side == "buy":
            if r is None:
                r = open_by_mint[s.mint] = Round(mint=s.mint, opened=s.ts)
            r.cost_sol += _sol(s, sol_usd)
            r.held += s.token_amount
            r.peak = max(r.peak, r.held)
            continue
        if r is None or r.held <= 0:
            unmatched += 1   # vendeu o que comprou antes da janela, ou recebeu de outro lugar
            continue
        sold = min(s.token_amount, r.held)
        r.proceeds_sol += _sol(s, sol_usd) * sold / s.token_amount
        r.held -= sold
        if r.held <= r.peak * CLOSED_FRACTION:
            r.closed = s.ts
            done.append(open_by_mint.pop(s.mint))
    return done, list(open_by_mint.values()), unmatched


def audit_wallet(wallet: str, swaps: list[Swap], criteria: dict, sol_usd: float) -> AuditResult:
    done, still_open, unmatched = build_rounds(swaps, sol_usd)
    res = AuditResult(wallet=wallet, rounds=done, open_rounds=still_open, unmatched_sells=unmatched)
    c = criteria
    if res.n < c["min_closed_trades"]:
        res.reasons.append(f"só {res.n} trades fechados (mínimo {c['min_closed_trades']})")
    if res.pnl_sol <= 0:
        res.reasons.append(f"resultado líquido {res.pnl_sol:+.2f} SOL")
    if res.profit_factor < c["min_profit_factor"]:
        res.reasons.append(f"profit factor {res.profit_factor:.2f} < {c['min_profit_factor']}")
    if res.win_rate < c["min_win_rate"]:
        res.reasons.append(f"acerto {res.win_rate:.0%} < {c['min_win_rate']:.0%}")
    min_hold = timedelta(minutes=c["min_median_hold_minutes"])
    if res.n and res.median_hold < min_hold:
        res.reasons.append(f"segura em mediana {res.median_hold} (rápido demais para copiar)")
    if res.top_trade_share > c["max_top_trade_share"]:
        res.reasons.append(f"{res.top_trade_share:.0%} do lucro veio de um trade só")
    res.passed = not res.reasons
    return res
