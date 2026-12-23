"""Dados da rodada 2 (23/12/2026), só do arquivo público oficial da Binance (S3).

- daily: candles diários de TODOS os pares contra USDT que já existiram (inclui moedas
  retiradas da corretora, para não ter viés de sobrevivência).
- flow: candles 1h com volume comprador agressor (taker buy) de 23 moedas e métricas
  de posicionamento dos futuros (open interest, long/short) de 10 moedas.
Nada de 2026 é baixado: o ano segue trancado para a confirmação.

Uso: python research/fetch_r2.py daily|flow DESTINO
"""
from __future__ import annotations

import http.client
import io
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import zipfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pandas as pd

S3 = "https://s3-ap-northeast-1.amazonaws.com/data.binance.vision"
LAST = "2025-12"
STABLE = {"USDC", "BUSD", "TUSD", "FDUSD", "DAI", "USDP", "PAX", "USDS", "USDSB", "SUSD", "UST", "USTC",
          "EUR", "GBP", "AUD", "AEUR", "EURI", "USD1", "XUSD", "BFUSD", "USDE", "PYUSD", "FRAX", "BKRW",
          "USDQ", "RLUSD", "U"}
FLOW = ["BTC", "ETH", "BNB", "SOL", "XRP", "ADA", "DOGE", "AVAX", "LINK", "LTC", "DOT", "TRX",
        "BCH", "ATOM", "ETC", "XLM", "UNI", "NEAR", "FIL", "EOS", "MATIC", "SHIB", "PEPE"]
METRICS = ["BTC", "ETH", "BNB", "SOL", "XRP", "ADA", "DOGE", "AVAX", "LINK", "LTC"]
KCOLS = ["ts", "open", "high", "low", "close", "volume", "quote_volume", "trades", "taker_buy_quote"]


def get(url: str) -> bytes | None:
    for attempt in range(6):
        try:
            with urllib.request.urlopen(url, timeout=60) as r:
                return r.read()
        except urllib.error.HTTPError as e:
            if e.code in (403, 404):
                return None
        except (urllib.error.URLError, OSError, http.client.HTTPException):
            pass
        time.sleep(1.5 * (attempt + 1))
    raise RuntimeError(f"falhou: {url}")


def listing(prefix: str, what: str) -> list[str]:
    """what='Prefix' (subpastas) ou 'Key' (arquivos)."""
    out, marker = [], ""
    while True:
        q = urllib.parse.urlencode({"delimiter": "/", "prefix": prefix, "marker": marker})
        xml = get(f"{S3}?{q}").decode()
        tag = "<CommonPrefixes><Prefix>" if what == "Prefix" else "<Key>"
        items = re.findall(re.escape(tag) + r"([^<]+)<", xml)
        out += items
        if "<IsTruncated>true" not in xml:
            return out
        nm = re.search(r"<NextMarker>([^<]+)<", xml)
        marker = nm.group(1) if nm else items[-1]


def read_zip(key: str) -> pd.DataFrame | None:
    raw = get(f"{S3}/{key}")
    if raw is None:
        return None
    with zipfile.ZipFile(io.BytesIO(raw)) as z, z.open(z.namelist()[0]) as f:
        first = f.readline().decode()
        f.seek(0)
        return pd.read_csv(f, header=0 if not first[0].isdigit() else None)


def klines(sym: str, interval: str, market: str = "spot") -> pd.DataFrame | None:
    keys = [k for k in listing(f"data/{market}/monthly/klines/{sym}/{interval}/", "Key")
            if k.endswith(".zip") and k[-11:-4] <= LAST]
    parts = []
    for k in keys:
        df = read_zip(k)
        if df is not None and len(df):
            df = df.iloc[:, [0, 1, 2, 3, 4, 5, 7, 8, 10]]
            df.columns = KCOLS
            parts.append(df.astype(float))
    if not parts:
        return None
    df = pd.concat(parts)
    ts = df["ts"].astype("int64")
    df["ts"] = pd.to_datetime(ts.where(ts < 10**14, ts // 1000), unit="ms", utc=True)
    return df.drop_duplicates("ts").sort_values("ts")


def daily_one(job):
    sym, dest = job
    out = dest / f"{sym}.csv"
    if out.exists():
        return None
    df = klines(sym, "1d")
    if df is None:
        return f"{sym}: nada"
    df.to_csv(out, index=False)
    return None


def flow_one(job):
    kind, base, dest = job
    sym = f"{base}USDT"
    out = dest / f"{sym}_{kind}.csv"
    if out.exists():
        return f"{sym} {kind}: já existe"
    if kind == "1h":
        df = klines(sym, "1h")
    else:
        keys = [k for k in listing(f"data/futures/um/daily/metrics/{sym}/", "Key")
                if k.endswith(".zip") and k[-14:-7] <= LAST]
        with ThreadPoolExecutor(16) as pool:
            parts = [p for p in pool.map(read_zip, keys) if p is not None]
        df = pd.concat(parts).drop_duplicates("create_time").sort_values("create_time") if parts else None
    if df is None:
        return f"{sym} {kind}: nada"
    df.to_csv(out, index=False)
    return f"{sym} {kind}: {len(df)} linhas"


if __name__ == "__main__":
    kind, dest = sys.argv[1], Path(sys.argv[2]) / sys.argv[1]
    dest.mkdir(parents=True, exist_ok=True)
    if kind == "daily":
        syms = [p.rstrip("/").split("/")[-1] for p in listing("data/spot/monthly/klines/", "Prefix")]
        todos = set(syms)

        def alavancado(s: str) -> bool:  # tokens alavancados vêm em pares XUP/XDOWN ou XBULL/XBEAR
            for a, b in (("UP", "DOWN"), ("DOWN", "UP"), ("BULL", "BEAR"), ("BEAR", "BULL")):
                if s.endswith(a + "USDT") and s[: -len(a) - 4] + b + "USDT" in todos:
                    return True
            return False

        syms = [s for s in syms if s.endswith("USDT") and s[:-4] not in STABLE and not alavancado(s)]
        print(len(syms), "pares USDT", flush=True)
        jobs, fn, workers = [(s, dest) for s in syms], daily_one, 12
    else:
        jobs = [("1h", b, dest) for b in FLOW] + [("metrics", b, dest) for b in METRICS]
        fn, workers = flow_one, 12
    with ThreadPoolExecutor(workers) as ex:
        for line in ex.map(fn, jobs):
            if line:
                print(line, flush=True)
    print("FIM", flush=True)
