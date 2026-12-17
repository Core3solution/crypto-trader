"""Lê uma transação Solana (formato jsonParsed do RPC) e diz se a carteira fez um swap.

Não depende de nenhum parser de terceiros: compara saldos antes e depois da transação
(SOL nativo + WSOL, stablecoins e o token negociado) para a carteira seguida.
Uma transação só vira Swap quando há exatamente um token não-moeda que mudou de saldo
e a moeda de cotação (SOL ou USDC/USDT) andou no sentido oposto.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone

WSOL = "So11111111111111111111111111111111111111112"
USDC = "EPjFWrd5AufqSNqeM2qFBkqeoHKs4gSNC1nkDkz2pCrn"
USDT = "Es9vMFrzaCERmJfrF4H2FYD4KCoNkY11McCe8BenwNYB"
STABLES = {USDC, USDT}
QUOTE_MINTS = STABLES | {WSOL}

DUST_SOL = 0.001      # abaixo disso a variação de SOL é taxa/rent, não pagamento
DUST_STABLE = 0.01


@dataclass(frozen=True)
class Swap:
    wallet: str
    signature: str
    ts: datetime
    mint: str
    side: str             # "buy" ou "sell"
    token_amount: float   # sempre positivo
    quote: str            # "SOL" ou "USD"
    quote_amount: float   # sempre positivo, em SOL ou em USD

    @property
    def price(self) -> float:
        """Preço pago/recebido por token, na moeda de cotação."""
        return self.quote_amount / self.token_amount


def _owner_deltas(meta: dict, wallet: str) -> dict[str, float]:
    def by_mint(balances):
        out: dict[str, float] = {}
        for b in balances or []:
            if b.get("owner") != wallet:
                continue
            amt = b.get("uiTokenAmount", {}).get("uiAmount") or 0.0
            out[b["mint"]] = out.get(b["mint"], 0.0) + float(amt)
        return out

    pre, post = by_mint(meta.get("preTokenBalances")), by_mint(meta.get("postTokenBalances"))
    return {m: post.get(m, 0.0) - pre.get(m, 0.0) for m in set(pre) | set(post)}


def _account_keys(tx: dict) -> list[str]:
    keys = tx["transaction"]["message"]["accountKeys"]
    return [k["pubkey"] if isinstance(k, dict) else k for k in keys]


def parse_swap(tx: dict, wallet: str) -> Swap | None:
    """Devolve o Swap feito por `wallet` nesta transação, ou None se não for um swap simples."""
    if not tx or tx.get("meta") is None or tx["meta"].get("err") is not None:
        return None
    meta = tx["meta"]
    keys = _account_keys(tx)
    sol = 0.0
    if wallet in keys:
        i = keys.index(wallet)
        sol = (meta["postBalances"][i] - meta["preBalances"][i]) / 1e9
        if i == 0:  # quem paga a taxa da rede: devolve a taxa para medir só o swap
            sol += meta.get("fee", 0) / 1e9
    deltas = _owner_deltas(meta, wallet)
    sol += deltas.pop(WSOL, 0.0)
    usd = sum(deltas.pop(m, 0.0) for m in STABLES)

    tokens = {m: d for m, d in deltas.items() if abs(d) > 0}
    if len(tokens) != 1:
        return None
    mint, d = next(iter(tokens.items()))
    side = "buy" if d > 0 else "sell"
    sign = -1 if side == "buy" else 1  # compra: moeda sai; venda: moeda entra

    if abs(usd) >= DUST_STABLE and usd * sign > 0:
        quote, amount = "USD", abs(usd)
    elif abs(sol) >= DUST_SOL and sol * sign > 0:
        quote, amount = "SOL", abs(sol)
    else:
        return None

    ts = datetime.fromtimestamp(tx.get("blockTime") or 0, tz=timezone.utc)
    sig = tx["transaction"]["signatures"][0]
    return Swap(wallet=wallet, signature=sig, ts=ts, mint=mint, side=side,
                token_amount=abs(d), quote=quote, quote_amount=amount)
