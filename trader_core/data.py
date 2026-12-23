"""Coleta de candles (OHLCV) da Binance a partir do endpoint público de dados.

Usa só `data-api.binance.vision` (dados de mercado, sem chave, sem conta).
Os candles ficam em cache CSV em `data/klines/` (fora do Git) e são
atualizados de forma incremental.

Uso:
    python -m trader_core.data fetch BTCUSDT 1h --since 2024-01-01
    python -m trader_core.data fetch BTCUSDT,ETHUSDT,SOLUSDT,DOGEUSDT 1h --since 2024-01-01
"""
from __future__ import annotations

import argparse
import json
import sys
import time
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
CACHE_DIR = ROOT / "data" / "klines"
BASE_URL = "https://data-api.binance.vision/api/v3/klines"
COLUMNS = ("ts", "open", "high", "low", "close", "volume", "quote_volume")
_UNITS = {"m": 60_000, "h": 3_600_000, "d": 86_400_000, "w": 604_800_000}

GetJson = Callable[[str, dict], list]


def interval_ms(interval: str) -> int:
    return int(interval[:-1]) * _UNITS[interval[-1]]


def _http_get_json(url: str, params: dict) -> list:
    full = f"{url}?{urllib.parse.urlencode(params)}"
    req = urllib.request.Request(full, headers={"User-Agent": "crypto-trader-backtest"})
    with urllib.request.urlopen(req, timeout=30) as resp:
        return json.loads(resp.read().decode())


TS_UNIT = "us"   # mesma resolução para candle baixado e candle lido do cache (merge_asof exige)


def parse_klines(rows: list) -> pd.DataFrame:
    """Converte o formato da Binance ([openTime, o, h, l, c, v, closeTime, quoteVol, ...])."""
    df = pd.DataFrame(
        [(r[0], r[1], r[2], r[3], r[4], r[5], r[7]) for r in rows],
        columns=COLUMNS,
    )
    df["ts"] = pd.to_datetime(df["ts"].astype("int64"), unit="ms", utc=True).dt.as_unit(TS_UNIT)
    for c in COLUMNS[1:]:
        df[c] = df[c].astype(float)
    return df


def fetch_klines(symbol: str, interval: str, start_ms: int, end_ms: int | None = None,
                 get_json: GetJson = _http_get_json, limit: int = 1000,
                 now_ms: int | None = None, pause: float = 0.2) -> pd.DataFrame:
    """Baixa candles fechados entre start_ms e end_ms, paginando de `limit` em `limit`."""
    now_ms = now_ms if now_ms is not None else int(time.time() * 1000)
    end_ms = min(end_ms, now_ms) if end_ms is not None else now_ms
    rows: list = []
    cursor = start_ms
    while cursor < end_ms:
        page = get_json(BASE_URL, {"symbol": symbol, "interval": interval,
                                   "startTime": cursor, "endTime": end_ms, "limit": limit})
        if not page:
            break
        rows.extend(r for r in page if r[6] < now_ms)  # só candles já fechados
        cursor = page[-1][0] + interval_ms(interval)
        if len(page) < limit:
            break
        if pause:
            time.sleep(pause)
    if not rows:
        return pd.DataFrame(columns=COLUMNS)
    return parse_klines(rows)


def cache_path(symbol: str, interval: str) -> Path:
    return CACHE_DIR / f"{symbol}_{interval}.csv"


def load_cache(path: Path) -> pd.DataFrame:
    if not Path(path).exists():
        return pd.DataFrame(columns=COLUMNS)
    df = pd.read_csv(path)
    df["ts"] = pd.to_datetime(df["ts"], utc=True).dt.as_unit(TS_UNIT)
    return df


def save_cache(path: Path, new: pd.DataFrame) -> pd.DataFrame:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    old = load_cache(path)
    frames = [f for f in (old, new) if not f.empty]
    df = pd.concat(frames) if frames else new
    df = df.drop_duplicates("ts", keep="last").sort_values("ts").reset_index(drop=True)
    df.to_csv(path, index=False)
    return df


def update(symbol: str, interval: str, since: datetime, get_json: GetJson = _http_get_json) -> pd.DataFrame:
    """Completa o cache a partir do último candle salvo (ou de `since`).

    O último salvo é baixado de novo: com o relógio do PC adiantado, ele pode ter sido gravado
    antes de fechar.
    """
    path = cache_path(symbol, interval)
    old = load_cache(path)
    start = int(since.timestamp() * 1000)
    if not old.empty:
        first = int(old["ts"].iloc[0].timestamp() * 1000)
        if start < first:  # pediram histórico anterior ao cache: preenche para trás
            save_cache(path, fetch_klines(symbol, interval, start, end_ms=first, get_json=get_json))
        start = max(start, int(old["ts"].iloc[-1].timestamp() * 1000))
    new = fetch_klines(symbol, interval, start, get_json=get_json)
    return save_cache(path, new)


def load(symbol: str, interval: str) -> pd.DataFrame:
    df = load_cache(cache_path(symbol, interval))
    if df.empty:
        raise FileNotFoundError(f"sem dados em {cache_path(symbol, interval)}; rode "
                                f"`python -m trader_core.data fetch {symbol} {interval}` primeiro")
    return df


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(prog="python -m trader_core.data")
    sub = ap.add_subparsers(dest="cmd", required=True)
    f = sub.add_parser("fetch", help="baixa/atualiza candles no cache local")
    f.add_argument("symbols", help="ex.: BTCUSDT,ETHUSDT")
    f.add_argument("interval", help="ex.: 15m, 1h, 4h, 1d")
    f.add_argument("--since", default="2024-01-01")
    a = ap.parse_args(argv)
    since = datetime.fromisoformat(a.since).replace(tzinfo=timezone.utc)
    for sym in a.symbols.split(","):
        df = update(sym.strip().upper(), a.interval, since)
        print(f"{sym}: {len(df)} candles {a.interval} de {df['ts'].iloc[0]:%Y-%m-%d} "
              f"a {df['ts'].iloc[-1]:%Y-%m-%d %H:%M} UTC -> {cache_path(sym.strip().upper(), a.interval)}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
