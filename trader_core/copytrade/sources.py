"""Clientes HTTP mínimos (só biblioteca padrão): RPC Solana, DexScreener e cotações da Binance.

Só leitura. Nenhuma chave privada, nenhuma assinatura de transação existe neste projeto.
A URL do RPC (com a chave da Helius, se houver) vem do .env: SOLANA_RPC_URL.
"""
from __future__ import annotations

import json
import time
import urllib.error
import urllib.request

UA = {"User-Agent": "crypto-trader-paper/0.1", "Content-Type": "application/json"}
DEXSCREENER = "https://api.dexscreener.com/tokens/v1/solana/"
BINANCE_PRICE = "https://data-api.binance.vision/api/v3/ticker/price?symbol="


def _http(url: str, body: dict | None = None, timeout: float = 15, retries: int = 4):
    data = json.dumps(body).encode() if body is not None else None
    delay = 1.0
    for attempt in range(retries + 1):
        try:
            req = urllib.request.Request(url, data=data, headers=UA, method="POST" if data else "GET")
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return json.loads(r.read())
        except urllib.error.HTTPError as e:
            if e.code not in (429, 500, 502, 503, 504) or attempt == retries:
                raise
        except (urllib.error.URLError, TimeoutError):
            if attempt == retries:
                raise
        time.sleep(delay)
        delay *= 2


class SolanaRPC:
    def __init__(self, url: str, min_interval: float = 0.15):
        self.url, self.min_interval, self._last = url, min_interval, 0.0
        self.calls = 0

    def call(self, method: str, params: list):
        wait = self.min_interval - (time.monotonic() - self._last)
        if wait > 0:
            time.sleep(wait)
        self._last = time.monotonic()
        self.calls += 1
        out = _http(self.url, {"jsonrpc": "2.0", "id": 1, "method": method, "params": params})
        if "error" in out:
            raise RuntimeError(f"RPC {method}: {out['error']}")
        return out["result"]

    def signatures(self, address: str, *, limit: int = 50, before: str | None = None,
                   until: str | None = None) -> list[dict]:
        opts = {"limit": limit}
        if before:
            opts["before"] = before
        if until:
            opts["until"] = until
        return self.call("getSignaturesForAddress", [address, opts])

    def transaction(self, signature: str) -> dict | None:
        return self.call("getTransaction", [signature, {"encoding": "jsonParsed",
                                                        "maxSupportedTransactionVersion": 0}])

    def mint_info(self, mint: str) -> dict:
        return self.call("getAccountInfo", [mint, {"encoding": "jsonParsed"}])

    def largest_accounts(self, mint: str) -> list[dict]:
        return self.call("getTokenLargestAccounts", [mint])["value"]

    def supply(self, mint: str) -> float:
        return float(self.call("getTokenSupply", [mint])["value"]["uiAmount"] or 0)


def dexscreener_pairs(mints: list[str]) -> list[dict]:
    """Até 30 tokens por chamada (limite da API: 300 req/min)."""
    out: list[dict] = []
    for i in range(0, len(mints), 30):
        out += _http(DEXSCREENER + ",".join(mints[i:i + 30])) or []
    return out


def binance_price(symbol: str) -> float:
    return float(_http(BINANCE_PRICE + symbol)["price"])
