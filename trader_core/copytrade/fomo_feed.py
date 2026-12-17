"""Sinais do copy trade a partir dos trades que a própria fomo mostra (API com o seu login).

A fomo não mostra as carteiras reais: os endereços do perfil e dos trades não existem na
Solana. Então a fonte é a API de trades da fomo, lida na sua aba logada. Este módulo é puro:
compara duas leituras seguidas dos trades de um trader e diz o que mudou (compra nova,
venda), e audita os trades fechados que a fomo mostra (os 20 mais recentes).

Tudo que vem da fomo é dado não confiável: só números, datas e endereços de token validados.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

from .audit import Round
from .swaps import Swap

SOLANA_NETWORK_ID = 1399811149
MINT_RE = re.compile(r"^[1-9A-HJ-NP-Za-km-z]{32,44}$")
TRADE_ID_RE = re.compile(r"^[0-9a-fA-F-]{8,64}$")
EPS = 1e-6


def _ts(s: str | None) -> datetime | None:
    if not s:
        return None
    return datetime.fromisoformat(s.replace("Z", "+00:00")).astimezone(timezone.utc)


def _num(x) -> float:
    try:
        return float(x)
    except (TypeError, ValueError):
        return 0.0


@dataclass(frozen=True)
class FomoTrade:
    id: str
    mint: str
    opened: datetime
    updated: datetime
    closed: datetime | None
    open_tokens: float       # tokens comprados por swap (sumSwapOpen; não é USD)
    closed_tokens: float     # tokens vendidos por swap (sumSwapClosed)
    bought_in_tokens: float  # tokens que entraram por transferência paga (compra pelo app), sem os recebidos de fora
    transfer_price: float
    entry_price: float       # preço médio de entrada em USD
    exit_price: float
    realized_pnl_usd: float
    cost_basis_usd: float


def parse_trades(response_object: dict) -> list[FomoTrade]:
    """Lê activeTrades + closedTrades da resposta de /trades (só Solana, só campos numéricos)."""
    out = []
    for item in (response_object.get("activeTrades") or []) + (response_object.get("closedTrades") or []):
        t = (item or {}).get("trade") or {}
        if t.get("networkId") != SOLANA_NETWORK_ID:
            continue
        mint, tid = str(t.get("tokenAddress") or ""), str(t.get("id") or "")
        if not MINT_RE.match(mint) or not TRADE_ID_RE.match(tid):
            continue
        opened, updated = _ts(t.get("createdAt")), _ts(t.get("updatedAt"))
        if opened is None:
            continue
        out.append(FomoTrade(
            id=tid, mint=mint, opened=opened, updated=updated or opened, closed=_ts(t.get("closedAt")),
            open_tokens=_num(t.get("sumSwapOpen")), closed_tokens=_num(t.get("sumSwapClosed")),
            bought_in_tokens=0.0 if t.get("isExternallyReceived") else _num(t.get("sumTransferIn")),
            transfer_price=_num(t.get("avgTransferInPrice")),
            entry_price=_num(t.get("displayAvgEntryPriceUsd") or t.get("avgEntryPrice")),
            exit_price=_num(t.get("displayAvgExitPriceUsd") or t.get("avgExitPrice")),
            realized_pnl_usd=_num(t.get("realizedPnlUsd")), cost_basis_usd=_num(t.get("totalCostBasis")),
        ))
    return out


def diff(leader: str, prev: dict[str, dict] | None, trades: list[FomoTrade]) -> tuple[dict[str, dict], list[Swap]]:
    """Compara com a leitura anterior. Na primeira leitura só guarda a base (não copia o passado).

    Compra nova = trade que não existia antes, com compra por swap ou por transferência paga
    (a fomo registra parte das compras feitas pelo app como transferência com preço);
    tokens recebidos de fora (isExternallyReceived) não contam.
    Venda = sumSwapClosed (tokens vendidos) aumentou. Valores em USD = tokens x preço médio.
    Recompras dentro do mesmo trade são ignoradas (o livro já copia a primeira entrada).
    """
    snap = {t.id: {"open": t.open_tokens, "closed": t.closed_tokens} for t in trades}
    if prev is None:
        return snap, []
    events = []
    for t in trades:
        before = prev.get(t.id)
        if before is None:
            tokens = t.open_tokens or t.bought_in_tokens
            price = t.entry_price or t.transfer_price
            if tokens > 0 and price > 0:
                events.append(Swap(wallet=leader, signature=f"fomo:{t.id}:buy", ts=t.opened, mint=t.mint,
                                   side="buy", token_amount=tokens, quote="USD", quote_amount=tokens * price))
            continue
        sold = t.closed_tokens - before["closed"]
        if sold > EPS * max(1.0, t.closed_tokens):
            px = t.exit_price or t.entry_price
            events.append(Swap(wallet=leader, signature=f"fomo:{t.id}:sell:{t.closed_tokens:.6g}", ts=t.updated,
                               mint=t.mint, side="sell", token_amount=sold, quote="USD",
                               quote_amount=max(sold * px, 1e-9)))
    # trades que sumiram da lista (paginação) continuam na base para não virar "compra nova" depois
    merged = {**prev, **snap}
    return merged, events


def audit_rounds(trades: list[FomoTrade], sol_usd: float) -> list[Round]:
    """Converte os trades fechados da fomo em rodadas para reaproveitar os critérios da auditoria."""
    rounds = []
    for t in trades:
        if t.closed is None or t.cost_basis_usd <= 0:
            continue
        cost = t.cost_basis_usd / sol_usd
        rounds.append(Round(mint=t.mint, opened=t.opened, closed=t.closed, cost_sol=cost,
                            proceeds_sol=cost + t.realized_pnl_usd / sol_usd))
    return rounds


def audit_fomo(leader: str, trades: list[FomoTrade], closed_count: int, criteria: dict, sol_usd: float):
    from .audit import AuditResult
    rounds = audit_rounds(trades, sol_usd)
    res = AuditResult(wallet=leader, rounds=rounds, open_rounds=[], unmatched_sells=0)
    c = criteria
    if closed_count < c["min_closed_trades"]:
        res.reasons.append(f"só {closed_count} trades fechados na fomo (mínimo {c['min_closed_trades']})")
    if res.n < c.get("min_visible_trades", 10):
        res.reasons.append(f"só {res.n} trades fechados visíveis para auditar")
    if res.pnl_sol <= 0:
        res.reasons.append(f"resultado dos últimos {res.n} trades: {res.pnl_sol * sol_usd:+,.0f} USD")
    if res.profit_factor < c["min_profit_factor"]:
        res.reasons.append(f"profit factor {res.profit_factor:.2f} < {c['min_profit_factor']}")
    if res.win_rate < c["min_win_rate"]:
        res.reasons.append(f"acerto {res.win_rate:.0%} < {c['min_win_rate']:.0%}")
    if res.n and res.median_hold < timedelta(minutes=c["min_median_hold_minutes"]):
        res.reasons.append(f"segura em mediana {res.median_hold} (rápido demais para copiar)")
    max_hold = c.get("max_median_hold_hours")
    if max_hold and res.n and res.median_hold > timedelta(hours=max_hold):
        res.reasons.append(f"segura em mediana {res.median_hold.days} dias (acima do tempo máximo da simulação)")
    if res.pnl_sol > 0 and res.top_trade_share > c["max_top_trade_share"]:
        res.reasons.append(f"{res.top_trade_share:.0%} do lucro veio de um trade só")
    res.passed = not res.reasons
    return res
