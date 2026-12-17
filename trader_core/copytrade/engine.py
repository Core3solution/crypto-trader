"""Livro de papel do copy trade: decide, registra e fecha posições. Não envia ordem nenhuma.

Dois livros andam juntos:
- "sombra": copia TODA compra do líder (mesmo as reprovadas nos filtros), sem stop, e sai
  quando o líder vende. Mede se copiar o líder, com o nosso atraso e custos, dá dinheiro.
- "gate": só entra se o token passar na checagem rápida, o preço não tiver fugido e o
  risk gate (trader_core.risk.check_order) aprovar. Usa stop fixo. É o que o robô faria.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import datetime, timedelta

from ..limits import Limits
from ..risk import AccountState, OrderProposal, check_order
from .checks import Market, TokenSafety, fast_checks, price_drift_pct
from .swaps import Swap


@dataclass
class Position:
    book: str                 # "sombra" ou "gate"
    leader: str
    mint: str
    symbol: str
    signature: str
    opened: str               # ISO UTC
    market_price: float       # preço de mercado (USD) quando detectamos
    fill_price: float         # com custo de entrada
    qty: float                # tokens (gate) ou 1 USDT nominal / fill (sombra)
    leader_price_usd: float
    drift_pct: float
    latency_s: float
    stop: float | None = None
    reasons: list[str] = field(default_factory=list)   # por que o gate recusou (só sombra)
    closed: str | None = None
    exit_market: float | None = None
    exit_fill: float | None = None
    exit_reason: str | None = None
    last_price: float | None = None

    @property
    def ret_pct(self) -> float:
        px = self.exit_fill if self.exit_fill is not None else self.last_price or self.fill_price
        return (px / self.fill_price - 1) * 100

    @property
    def pnl_usdt(self) -> float:
        px = self.exit_fill if self.exit_fill is not None else self.last_price or self.fill_price
        return self.qty * (px - self.fill_price)


class CopyBook:
    def __init__(self, limits: Limits, cfg: dict, capital_usdt: float):
        self.limits = limits
        self.cfg = cfg
        self.capital = capital_usdt
        self.positions: list[Position] = []
        self.ignored: list[dict] = []   # sinais vistos e descartados antes de virar posição

    # ---------- estado ----------
    def open(self, book: str | None = None) -> list[Position]:
        return [p for p in self.positions if p.closed is None and (book is None or p.book == book)]

    def closed(self, book: str | None = None) -> list[Position]:
        return [p for p in self.positions if p.closed is not None and (book is None or p.book == book)]

    def account_state(self, now: datetime) -> AccountState:
        gate_closed = self.closed("gate")
        realized = sum(p.pnl_usdt for p in gate_closed)
        unreal = sum(p.pnl_usdt for p in self.open("gate"))
        invested = sum(p.qty * p.fill_price for p in self.open("gate"))
        equity = self.capital + realized + unreal
        curve, peak = self.capital, self.capital
        for p in sorted(gate_closed, key=lambda x: x.closed):
            curve += p.pnl_usdt
            peak = max(peak, curve)
        day = now.date()
        week_start = day - timedelta(days=day.weekday())
        pnl_today = sum(p.pnl_usdt for p in gate_closed if _d(p.closed).date() == day)
        pnl_week = sum(p.pnl_usdt for p in gate_closed if _d(p.closed).date() >= week_start)
        streak, last_loss = 0, None
        for p in sorted(gate_closed, key=lambda x: x.closed, reverse=True):
            if p.pnl_usdt >= 0:
                break
            streak += 1
            last_loss = last_loss or _d(p.closed)
        return AccountState(
            start_equity=self.capital, equity=equity, peak_equity=max(peak, equity),
            cash=self.capital + realized - invested,
            open_positions=[(p.mint, "meme", p.qty * p.fill_price) for p in self.open("gate")],
            trades_today=sum(1 for p in self.positions if p.book == "gate" and _d(p.opened).date() == day),
            pnl_today=pnl_today, pnl_week=pnl_week, consecutive_losses=streak, last_loss_at=last_loss,
        )

    # ---------- eventos ----------
    def on_swap(self, swap: Swap, market: Market | None, safety: TokenSafety | None,
                now: datetime, sol_usd: float) -> list[str]:
        if swap.side == "sell":
            return self._leader_sold(swap, market, now)
        sig, paper = self.cfg["signal"], self.cfg["paper"]
        age = (now - swap.ts).total_seconds()
        leader_sol = swap.quote_amount if swap.quote == "SOL" else swap.quote_amount / sol_usd
        skip = None
        if age > sig["max_signal_age_seconds"]:
            skip = f"sinal com {age:.0f}s (máximo {sig['max_signal_age_seconds']}s)"
        elif leader_sol < sig["min_leader_buy_sol"]:
            skip = f"compra pequena do líder ({leader_sol:.2f} SOL)"
        elif market is None:
            skip = "token sem preço na DexScreener"
        elif any(p.leader == swap.wallet and p.mint == swap.mint for p in self.open()):
            skip = "já copiando este token deste líder"
        if skip:
            self.ignored.append({"ts": now.isoformat(), "leader": swap.wallet, "mint": swap.mint,
                                 "signature": swap.signature, "motivo": skip})
            return [f"ignorado {swap.mint[:6]}: {skip}"]

        cost = paper["cost_pct_per_side"] / 100
        leader_usd = swap.price * sol_usd if swap.quote == "SOL" else swap.price
        drift = price_drift_pct(swap.price, swap.quote, market, sol_usd)
        fill = market.price_usd * (1 + cost)
        base = dict(leader=swap.wallet, mint=swap.mint, symbol=market.symbol, signature=swap.signature,
                    opened=now.isoformat(), market_price=market.price_usd, fill_price=fill,
                    leader_price_usd=leader_usd, drift_pct=drift, latency_s=age)

        reasons = fast_checks(market, safety, self.limits.dex_meme_filters,
                              self.limits.min_volume_24h_usd["meme"], now)
        if drift > sig["max_price_drift_pct"]:
            reasons.append(f"preço já subiu {drift:.1f}% desde a compra do líder")
        verdict = None
        if not reasons:
            stop = market.price_usd * (1 - paper["stop_pct"] / 100)
            target = market.price_usd * (1 + paper["nominal_target_r"] * paper["stop_pct"] / 100)
            verdict = check_order(self.limits, self.account_state(now), OrderProposal(
                symbol=swap.mint, kind="meme", entry=market.price_usd, stop=stop, target=target, qty=None,
                spread_pct=0.0, volume_24h_usd=market.volume_24h_usd, now=now))
            if not verdict.passed:
                reasons += [f"risk gate: {r}" for r in verdict.reasons]

        self.positions.append(Position(book="sombra", qty=1.0 / fill, reasons=reasons, **base))
        events = [f"sombra abriu {market.symbol} ({swap.mint[:6]}) atraso {age:.0f}s, deriva {drift:+.1f}%"]
        if verdict is not None and verdict.passed:
            qty = verdict.sizing.notional / fill
            self.positions.append(Position(book="gate", qty=qty, stop=market.price_usd * (1 - paper["stop_pct"] / 100),
                                           **base))
            events.append(f"GATE abriu {market.symbol}: {verdict.sizing.notional:.2f} USDT, stop -{paper['stop_pct']}%")
        else:
            events.append(f"gate recusou {market.symbol}: " + "; ".join(reasons))
        return events

    def _leader_sold(self, swap: Swap, market: Market | None, now: datetime) -> list[str]:
        events = []
        for p in self.open():
            if p.leader == swap.wallet and p.mint == swap.mint:
                px = market.price_usd if market else (p.last_price or p.market_price)
                self._close(p, px, now, "líder vendeu")
                events.append(f"{p.book} fechou {p.symbol}: líder vendeu, {p.ret_pct:+.1f}%")
        return events

    def mark(self, prices: dict[str, float], now: datetime) -> list[str]:
        events = []
        max_hold = timedelta(hours=self.cfg["paper"]["max_hold_hours"])
        cost = self.cfg["paper"]["cost_pct_per_side"] / 100
        for p in self.open():
            px = prices.get(p.mint)
            if px is not None:
                p.last_price = px * (1 - cost)
            if p.stop is not None and px is not None and px <= p.stop:
                self._close(p, px, now, "stop")   # executa no preço visto, não no stop (gap)
                events.append(f"{p.book} fechou {p.symbol} no stop: {p.ret_pct:+.1f}%")
            elif now - _d(p.opened) >= max_hold:
                last = p.last_price / (1 - cost) if p.last_price else p.market_price
                self._close(p, px if px is not None else last, now, "tempo máximo")
                events.append(f"{p.book} fechou {p.symbol} por tempo: {p.ret_pct:+.1f}%")
        return events

    def _close(self, p: Position, market_px: float, now: datetime, reason: str) -> None:
        cost = self.cfg["paper"]["cost_pct_per_side"] / 100
        p.closed, p.exit_market, p.exit_fill, p.exit_reason = now.isoformat(), market_px, market_px * (1 - cost), reason

    # ---------- persistência ----------
    def to_dict(self) -> dict:
        return {"capital_usdt": self.capital, "positions": [asdict(p) for p in self.positions],
                "ignored": self.ignored[-500:]}

    @classmethod
    def from_dict(cls, limits: Limits, cfg: dict, raw: dict) -> "CopyBook":
        book = cls(limits, cfg, raw["capital_usdt"])
        book.positions = [Position(**p) for p in raw.get("positions", [])]
        book.ignored = raw.get("ignored", [])
        return book


def _d(iso: str) -> datetime:
    return datetime.fromisoformat(iso)
