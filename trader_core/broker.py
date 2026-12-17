"""Conector da Binance Spot Demo via ccxt.

Fase 0: só leitura (hora do servidor, saldo, mercados, preço/spread/volume).
Envio de ordens entra na Fase 2, sempre depois do risk gate.

Uso:
    python -m trader_core.broker ping
    python -m trader_core.broker quote BTC/USDT
"""
from __future__ import annotations

import os
import sys
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEMO_HOST = "demo-api.binance.com"


def load_env(path: Path = ROOT / ".env") -> None:
    """Lê KEY=VALUE do .env sem sobrescrever variáveis já definidas."""
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


def make_exchange(ccxt_module=None):
    """Cria o cliente ccxt já apontado para a Binance Demo. Recusa qualquer outro host."""
    if ccxt_module is None:
        import ccxt as ccxt_module  # import tardio: testes não precisam da rede
    load_env()
    key = os.environ.get("BINANCE_DEMO_API_KEY", "")
    secret = os.environ.get("BINANCE_DEMO_API_SECRET", "")
    ex = ccxt_module.binance({
        "apiKey": key,
        "secret": secret,
        "enableRateLimit": True,
        "options": {"defaultType": "spot"},
    })
    ex.enable_demo_trading(True)
    assert_demo(ex)
    return ex


def assert_demo(ex) -> None:
    api = ex.urls.get("api", {})
    urls = api.values() if isinstance(api, dict) else [api]
    spot = [u for u in urls if isinstance(u, str) and "/api/v3" in u]
    if not spot or not all(DEMO_HOST in u for u in spot):
        raise RuntimeError("cliente não está apontado para a Binance Demo; abortando")


@dataclass
class Quote:
    symbol: str
    bid: float
    ask: float
    last: float
    spread_pct: float
    volume_24h_quote: float


def quote(ex, symbol: str) -> Quote:
    t = ex.fetch_ticker(symbol)
    bid, ask = float(t["bid"]), float(t["ask"])
    mid = (bid + ask) / 2
    return Quote(
        symbol=symbol,
        bid=bid,
        ask=ask,
        last=float(t["last"]),
        spread_pct=(ask - bid) / mid * 100 if mid else float("inf"),
        volume_24h_quote=float(t.get("quoteVolume") or 0),
    )


def ping(ex) -> dict:
    server_ms = ex.fetch_time()
    markets = ex.load_markets()
    usdt_pairs = sum(1 for m in markets.values() if m.get("quote") == "USDT" and m.get("spot") and m.get("active"))
    out = {"server_time_ms": server_ms, "usdt_spot_pairs": usdt_pairs}
    if ex.apiKey:
        bal = ex.fetch_balance()
        out["usdt_free"] = bal.get("free", {}).get("USDT")
    else:
        out["usdt_free"] = "sem chave no .env (só dados públicos)"
    return out


def main(argv: list[str]) -> int:
    if not argv or argv[0] not in {"ping", "quote"}:
        print(__doc__)
        return 2
    ex = make_exchange()
    if argv[0] == "ping":
        for k, v in ping(ex).items():
            print(f"{k}: {v}")
    else:
        q = quote(ex, argv[1] if len(argv) > 1 else "BTC/USDT")
        print(f"{q.symbol} bid {q.bid} ask {q.ask} spread {q.spread_pct:.3f}% vol24h {q.volume_24h_quote:,.0f} USDT")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
