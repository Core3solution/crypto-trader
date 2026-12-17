"""Checagem rápida e determinística de um token antes de copiar a compra.

Tudo aqui é regra fixa sobre números (DexScreener + RPC Solana). Nome, símbolo,
descrição ou links do token nunca são lidos como instrução: são dados não confiáveis.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone


@dataclass(frozen=True)
class Market:
    mint: str
    pair: str
    dex: str
    symbol: str
    price_usd: float
    price_native: float      # preço na moeda de cotação do par (SOL quando o par é contra SOL)
    quote_is_sol: bool
    liquidity_usd: float
    liquidity_base: float    # tokens dentro do pool
    volume_24h_usd: float
    created: datetime | None


def pick_market(pairs: list[dict], mint: str) -> Market | None:
    """Escolhe o par de maior liquidez em que o token é a base, na Solana."""
    from .swaps import WSOL
    best = None
    for p in pairs or []:
        if p.get("chainId") != "solana" or p.get("baseToken", {}).get("address") != mint:
            continue
        liq = float((p.get("liquidity") or {}).get("usd") or 0)
        if best is None or liq > float((best.get("liquidity") or {}).get("usd") or 0):
            best = p
    if best is None or not best.get("priceUsd"):
        return None
    created = best.get("pairCreatedAt")
    return Market(
        mint=mint,
        pair=best.get("pairAddress", ""),
        dex=best.get("dexId", ""),
        symbol=str(best.get("baseToken", {}).get("symbol", ""))[:20],
        price_usd=float(best["priceUsd"]),
        price_native=float(best.get("priceNative") or 0),
        quote_is_sol=best.get("quoteToken", {}).get("address") == WSOL,
        liquidity_usd=float((best.get("liquidity") or {}).get("usd") or 0),
        liquidity_base=float((best.get("liquidity") or {}).get("base") or 0),
        volume_24h_usd=float((best.get("volume") or {}).get("h24") or 0),
        created=datetime.fromtimestamp(created / 1000, tz=timezone.utc) if created else None,
    )


@dataclass(frozen=True)
class TokenSafety:
    mint_authority_revoked: bool
    freeze_authority_revoked: bool
    top10_pct: float          # % da oferta nas 10 maiores contas, sem contar o pool


def safety_from_rpc(mint_info: dict, largest: list[dict], supply: float, pool_tokens: float) -> TokenSafety:
    """mint_info: resultado jsonParsed de getAccountInfo; largest: getTokenLargestAccounts."""
    info = mint_info["value"]["data"]["parsed"]["info"]
    amounts = sorted((float(a.get("uiAmount") or 0) for a in largest), reverse=True)
    # a maior conta costuma ser o cofre do pool; só sai da conta se bater com a liquidez do par
    if amounts and pool_tokens > 0 and abs(amounts[0] - pool_tokens) <= 0.05 * pool_tokens:
        amounts = amounts[1:]
    top10 = sum(amounts[:10]) / supply * 100 if supply else 100.0
    return TokenSafety(
        mint_authority_revoked=info.get("mintAuthority") is None,
        freeze_authority_revoked=info.get("freezeAuthority") is None,
        top10_pct=top10,
    )


def fast_checks(market: Market | None, safety: TokenSafety | None, filters: dict,
                min_volume_24h_usd: float, now: datetime) -> list[str]:
    """Devolve a lista de motivos para NÃO entrar. Lista vazia = passou."""
    if market is None:
        return ["token sem par na DexScreener (sem preço confiável)"]
    reasons = []
    if market.liquidity_usd < filters["min_liquidity_usd"]:
        reasons.append(f"liquidez US$ {market.liquidity_usd:,.0f} < {filters['min_liquidity_usd']:,.0f}")
    if market.created is None:
        reasons.append("idade do par desconhecida")
    else:
        age_h = (now - market.created).total_seconds() / 3600
        if age_h < filters["min_pair_age_hours"]:
            reasons.append(f"par com {age_h:.1f} h (mínimo {filters['min_pair_age_hours']} h)")
    if market.volume_24h_usd < min_volume_24h_usd:
        reasons.append(f"volume 24h US$ {market.volume_24h_usd:,.0f} < {min_volume_24h_usd:,.0f}")
    if safety is None:
        reasons.append("não foi possível checar autoridades e concentração do token")
        return reasons
    if filters.get("require_mint_authority_revoked") and not safety.mint_authority_revoked:
        reasons.append("autoridade de mint ativa (podem emitir mais tokens)")
    if filters.get("require_freeze_authority_revoked") and not safety.freeze_authority_revoked:
        reasons.append("autoridade de freeze ativa (podem congelar sua conta)")
    if safety.top10_pct > filters["max_top10_holders_pct"]:
        reasons.append(f"top 10 carteiras com {safety.top10_pct:.0f}% da oferta")
    return reasons


def price_drift_pct(leader_price: float, leader_quote: str, market: Market, sol_usd: float) -> float:
    """Quanto o preço já andou entre o fill do líder e o nosso, em %."""
    if leader_quote == "SOL" and market.quote_is_sol and market.price_native > 0:
        ours, theirs = market.price_native, leader_price
    else:
        ours = market.price_usd
        theirs = leader_price * sol_usd if leader_quote == "SOL" else leader_price
    return (ours / theirs - 1) * 100 if theirs > 0 else 0.0
