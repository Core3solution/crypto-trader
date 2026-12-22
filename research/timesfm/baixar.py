"""Baixa klines públicos da Binance (mesmo padrão do fetch.py da pesquisa) para dados/*.npy.

REGRA DURA: nada a partir de 2026-07-01 (UTC) é pedido ao servidor. Todo pedido leva
endTime = LIMITE - 1 ms, então o período reservado (holdout) nunca chega a esta máquina.
"""
import json, sys, time, urllib.request
import datetime as dt
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import numpy as np

DADOS = Path(__file__).parent / "dados"
LIMITE = "2026-07-01"
MOEDAS = "BTC ETH BNB SOL XRP ADA DOGE LINK LTC TRX AVAX DOT".split()
PASSO = {"1m": 60_000, "1h": 3_600_000, "1d": 86_400_000}


def ms(s):
    return int(dt.datetime.fromisoformat(s).replace(tzinfo=dt.timezone.utc).timestamp() * 1000)


def baixar(sym, intervalo, inicio):
    destino = DADOS / f"{sym}_{intervalo}.npy"
    if destino.exists():
        return f"{destino.name}: já existe"
    t, t1, linhas = ms(inicio), ms(LIMITE), []
    while t < t1:
        url = (f"https://data-api.binance.vision/api/v3/klines?symbol={sym}&interval={intervalo}"
               f"&startTime={t}&endTime={t1 - 1}&limit=1000")
        for k in range(6):
            try:
                d = json.load(urllib.request.urlopen(url, timeout=30))
                break
            except Exception as e:
                erro = e
                time.sleep(2 * (k + 1))
        else:
            raise RuntimeError(f"{sym} {intervalo}: falha em {t}: {erro}")
        if not d:
            break
        # colunas: t,o,h,l,c,vol,quote_vol,ntrades,taker_buy_base
        linhas += [(r[0], float(r[1]), float(r[2]), float(r[3]), float(r[4]), float(r[5]),
                    float(r[7]), r[8], float(r[9])) for r in d if r[0] < t1]
        t = d[-1][0] + PASSO[intervalo]
        time.sleep(0.05)
    a = np.array(linhas, dtype=np.float64)
    assert a[-1, 0] < t1
    tmp = destino.with_suffix(".tmp.npy")
    np.save(tmp, a)
    tmp.rename(destino)
    return f"{destino.name}: {len(a)} linhas"


def main():
    DADOS.mkdir(exist_ok=True)
    tarefas = [(f"{m}USDT", "1d", "2019-01-01") for m in MOEDAS]
    tarefas += [(s, i, "2023-01-01") for s in ("ETHUSDT", "BTCUSDT") for i in ("1h", "1m")]
    with ThreadPoolExecutor(3) as ex:
        for msg in ex.map(lambda a: baixar(*a), tarefas):
            print(msg, flush=True)


if __name__ == "__main__":
    main()
