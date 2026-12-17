"""Baixa os dados da pesquisa (só dados públicos de mercado, sem chave).

- Spot (candles): API pública data-api.binance.vision, via trader_core.data.
- Futuros perpétuos (candles 1h e taxa de funding): arquivo público oficial da
  Binance (bucket data.binance.vision no S3).

Uso: python research/fetch_data.py spot|futures  DESTINO
"""
from __future__ import annotations

import io
import sys
import time
import urllib.error
import urllib.request
import zipfile
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from trader_core import data as tdata  # noqa: E402

S3 = "https://s3-ap-northeast-1.amazonaws.com/data.binance.vision/data/futures/um/monthly"
SINCE = datetime(2019, 1, 1, tzinfo=timezone.utc)
UNIVERSE = ["BTC", "ETH", "BNB", "SOL", "XRP", "ADA", "DOGE", "AVAX", "LINK", "LTC", "DOT", "TRX",
            "BCH", "ATOM", "ETC", "XLM", "UNI", "NEAR", "FIL", "EOS", "MATIC", "SHIB", "PEPE"]
CROSS = ["ETHBTC", "SOLBTC", "BNBBTC", "XRPBTC", "LTCBTC", "ADABTC", "LINKBTC", "SOLETH"]
M15 = ["BTCUSDT", "ETHUSDT", "SOLUSDT"]
PERPS = ["BTC", "ETH", "BNB", "SOL", "XRP", "ADA", "DOGE", "AVAX", "LINK", "LTC", "DOT", "TRX",
         "BCH", "ATOM", "ETC", "XLM", "UNI", "NEAR", "FIL"]


def spot_one(job):
    sym, interval, dest = job
    out = dest / f"{sym}_{interval}.csv"
    if out.exists():
        return f"{sym} {interval}: já existe"
    try:
        df = tdata.fetch_klines(sym, interval, int(SINCE.timestamp() * 1000), pause=0.05)
    except Exception as e:  # noqa: BLE001
        return f"{sym} {interval}: ERRO {e}"
    if df.empty:
        return f"{sym} {interval}: vazio"
    df.to_csv(out, index=False)
    return f"{sym} {interval}: {len(df)} de {df.ts.iloc[0]:%Y-%m-%d} a {df.ts.iloc[-1]:%Y-%m-%d}"


def _zip_csv(url):
    for attempt in range(5):
        try:
            with urllib.request.urlopen(url, timeout=60) as r:
                raw = r.read()
            break
        except urllib.error.HTTPError as e:
            if e.code in (403, 404):
                return None
            if attempt == 4:
                raise
        except (urllib.error.URLError, OSError):
            if attempt == 4:
                raise
        time.sleep(2 * (attempt + 1))
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        with z.open(z.namelist()[0]) as f:
            first = f.readline().decode()
            f.seek(0)
            return pd.read_csv(f, header=0 if not first[0].isdigit() else None)


def months():
    now = datetime.now(timezone.utc)
    y, m = 2019, 9
    while (y, m) < (now.year, now.month):
        yield f"{y}-{m:02d}"
        m += 1
        if m == 13:
            y, m = y + 1, 1


def fut_one(job):
    base, dest = job
    sym = f"{base}USDT"
    if (dest / f"{sym}_funding.csv").exists():
        return f"{sym}: já existe"
    kl, fr = [], []
    for ym in months():
        k = _zip_csv(f"{S3}/klines/{sym}/1h/{sym}-1h-{ym}.zip")
        if k is not None:
            k = k.iloc[:, [0, 1, 2, 3, 4, 5, 7]]
            k.columns = list(tdata.COLUMNS)
            kl.append(k)
        f = _zip_csv(f"{S3}/fundingRate/{sym}/{sym}-fundingRate-{ym}.zip")
        if f is not None:
            f = f.iloc[:, [0, 2]]
            f.columns = ["ts", "funding_rate"]
            fr.append(f)
    msg = []
    for name, parts in (("perp_1h", kl), ("funding", fr)):
        if not parts:
            msg.append(f"{name}: nada")
            continue
        df = pd.concat(parts).astype(float)
        ts = df["ts"].astype("int64")
        ts = ts.where(ts < 10**14, ts // 1000)
        df["ts"] = pd.to_datetime(ts, unit="ms", utc=True)
        df = df.drop_duplicates("ts").sort_values("ts")
        df.to_csv(dest / f"{sym}_{name}.csv", index=False)
        msg.append(f"{name}: {len(df)} de {df.ts.iloc[0]:%Y-%m} a {df.ts.iloc[-1]:%Y-%m}")
    return f"{sym} " + "; ".join(msg)


if __name__ == "__main__":
    kind, dest = sys.argv[1], Path(sys.argv[2])
    dest.mkdir(parents=True, exist_ok=True)
    if kind == "spot":
        jobs = [(f"{b}USDT", "1h", dest) for b in UNIVERSE] + [(s, "1h", dest) for s in CROSS] \
            + [(s, "15m", dest) for s in M15]
        fn, workers = spot_one, 4
    else:
        jobs, fn, workers = [(b, dest) for b in PERPS], fut_one, 8
    with ThreadPoolExecutor(workers) as ex:
        for line in ex.map(fn, jobs):
            print(line, flush=True)
