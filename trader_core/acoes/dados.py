"""Downloads para a pesquisa de ações: ZIPs 13F da SEC, CUSIP -> ticker (OpenFIGI) e preços (Yahoo).

Roda no computador do Gustavo (esses endereços são bloqueados na nuvem do projeto).
A SEC exige identificação: defina SEC_USER_AGENT no .env ("Nome email"). Sem ela, não baixa.
Tudo fica em cache em data/acoes/ (fora do Git).
"""
from __future__ import annotations

import json
import os
import re
import time
import urllib.error
import urllib.request
from pathlib import Path

import pandas as pd

PAGINA_13F = "https://www.sec.gov/dera/data/form-13f"
SEC = "https://www.sec.gov"
OPENFIGI = "https://api.openfigi.com/v3/mapping"
YAHOO = "https://query2.finance.yahoo.com/v8/finance/chart/{t}?period1={a}&period2={b}&interval=1d&events=div%2Csplits"
UA_PRECOS = "Mozilla/5.0 (pesquisa pessoal; crypto-trader)"


def listar_zips(html: str) -> list[str]:
    vistos, saida = set(), []
    for href in re.findall(r'href="([^"]+_form13f\.zip)"', html, flags=re.I):
        url = href if href.startswith("http") else SEC + href
        if url not in vistos:
            vistos.add(url)
            saida.append(url)
    return saida


def ticker_yahoo(t: str) -> str:
    return t.replace("/", "-").replace(".", "-")


def escolher_ticker(resp: dict) -> str | None:
    dados = resp.get("data") or []
    preferidos = [d for d in dados if d.get("marketSector") == "Equity"
                  and d.get("securityType") in ("Common Stock", "ADR", "REIT", "Depositary Receipt",
                                                 "Ltd Part", "MLP", "ETP", "Closed-End Fund")]
    for d in preferidos or dados:
        if d.get("ticker"):
            return d["ticker"]
    return None


def _ua_sec() -> str:
    ua = os.environ.get("SEC_USER_AGENT", "").strip()
    if not ua or "@" not in ua:
        raise SystemExit("Defina SEC_USER_AGENT no .env, no formato 'Seu Nome seu@email' (exigência da SEC).")
    return ua


def _get(url: str, ua: str, tentativas: int = 4) -> bytes:
    for k in range(tentativas):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": ua, "Accept-Encoding": "identity"})
            with urllib.request.urlopen(req, timeout=120) as r:
                return r.read()
        except urllib.error.HTTPError as e:
            if e.code in (429, 500, 502, 503) and k + 1 < tentativas:
                time.sleep(5 * (k + 1))
                continue
            raise
        except urllib.error.URLError:
            if k + 1 < tentativas:
                time.sleep(5 * (k + 1))
                continue
            raise
    raise RuntimeError(url)


def baixar_zips_13f(pasta: Path, reduzir: bool = True, apagar_zip: bool = True) -> list[Path]:
    """Baixa cada ZIP trimestral (pula os já reduzidos) e guarda só a versão reduzida em parquet/CSV."""
    from . import sec13f

    ua = _ua_sec()
    pasta.mkdir(parents=True, exist_ok=True)
    html = _get(PAGINA_13F, ua).decode("utf-8", "replace")
    urls = listar_zips(html)
    print(f"{len(urls)} arquivos trimestrais na página da SEC")
    saidas = []
    for url in urls:
        nome = url.rsplit("/", 1)[-1].replace(".zip", "")
        reduzido = pasta / f"{nome}.csv.gz"
        if reduzido.exists():
            saidas.append(reduzido)
            continue
        z = pasta / f"{nome}.zip"
        if not z.exists():
            print(f"baixando {nome} ...", flush=True)
            z.write_bytes(_get(url, ua))
            time.sleep(0.5)
        if reduzir:
            df = sec13f.reduzir_zip(z)
            df.to_csv(reduzido, index=False)
            print(f"  {nome}: {df['accession'].nunique()} carteiras, {len(df)} linhas", flush=True)
            if apagar_zip:
                z.unlink()
            saidas.append(reduzido)
    return saidas


def carregar_historico(pasta: Path) -> pd.DataFrame:
    partes = [pd.read_csv(p, dtype={"cik": str, "cusip": str, "accession": str},
                          parse_dates=["periodo", "data_arquivo"]) for p in sorted(pasta.glob("*.csv.gz"))]
    h = pd.concat(partes, ignore_index=True)
    return h.drop_duplicates(["accession", "cusip"])


def mapear_cusips(cusips: list[str], cache: Path) -> dict[str, str | None]:
    """CUSIP -> ticker via OpenFIGI (grátis: 25 pedidos/min, 10 CUSIPs cada; OPENFIGI_API_KEY acelera)."""
    mapa = json.loads(cache.read_text()) if cache.exists() else {}
    faltam = [c for c in dict.fromkeys(cusips) if c not in mapa]
    chave = os.environ.get("OPENFIGI_API_KEY", "").strip()
    lote, pausa = (100, 0.3) if chave else (10, 2.6)
    for i in range(0, len(faltam), lote):
        bloco = faltam[i:i + lote]
        corpo = json.dumps([{"idType": "ID_CUSIP", "idValue": c, "exchCode": "US"} for c in bloco]).encode()
        cab = {"Content-Type": "application/json"}
        if chave:
            cab["X-OPENFIGI-APIKEY"] = chave
        for k in range(5):
            try:
                req = urllib.request.Request(OPENFIGI, data=corpo, headers=cab, method="POST")
                with urllib.request.urlopen(req, timeout=60) as r:
                    resp = json.loads(r.read())
                break
            except urllib.error.HTTPError as e:
                if e.code == 429:
                    time.sleep(30)
                    continue
                raise
        for c, item in zip(bloco, resp):
            mapa[c] = escolher_ticker(item)
        cache.write_text(json.dumps(mapa, indent=0))
        print(f"OpenFIGI {min(i + lote, len(faltam))}/{len(faltam)}", flush=True)
        time.sleep(pausa)
    return {c: mapa.get(c) for c in cusips}


def precos_yahoo(tickers: list[str], pasta: Path, inicio: str = "2012-01-01") -> pd.DataFrame:
    """Fechamento ajustado diário, um CSV por ticker em cache. Ticker sem dado fica de fora."""
    pasta.mkdir(parents=True, exist_ok=True)
    a = int(pd.Timestamp(inicio).timestamp())
    b = int(time.time())
    series = {}
    for t in dict.fromkeys(tickers):
        arq = pasta / f"{t}.csv"
        if not arq.exists():
            try:
                raw = json.loads(_get(YAHOO.format(t=t, a=a, b=b), UA_PRECOS, tentativas=2))
                r = raw["chart"]["result"][0]
                adj = r["indicators"]["adjclose"][0]["adjclose"]
                s = pd.Series(adj, index=pd.to_datetime(r["timestamp"], unit="s").normalize(), name=t)
                s.to_frame("adj").to_csv(arq)
            except Exception as e:  # noqa: BLE001 - ticker sem dado é esperado (deslistadas)
                arq.write_text("Date,adj\n")
                print(f"sem preço: {t} ({type(e).__name__})", flush=True)
            time.sleep(0.4)
        s = pd.read_csv(arq, index_col=0, parse_dates=True)["adj"]
        if len(s):
            series[t] = s[~s.index.duplicated()]
    return pd.DataFrame(series).sort_index()
