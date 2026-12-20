"""Acompanhamento em papel de um sinal de opção binária (sem conta, sem dinheiro).

Sinal (congelado em 2026-12-20, vindo de research/binarias/):
- ETHUSDT, candles de 1 min da API pública da Binance.
- RSI(14) de Wilder abaixo de 20 -> aposta em alta; acima de 80 -> aposta em queda.
- Entrada no fechamento do candle seguinte ao sinal (1 min de atraso), vencimento 15 min depois.
- Uma aposta por vez: o próximo sinal só conta depois do vencimento da anterior.
- Payout simulado de 80% (o da IQ Option), aposta fixa de R$ 5; empate devolve a aposta.

Nada aqui envia ordem nem fala com corretora de binárias (são irregulares no Brasil, ver CVM).

Uso: python -m trader_core.binarias_papel --out /mnt/project-files/crypto-trader/paper/binarias
"""
from __future__ import annotations

import argparse
import csv
import datetime as dt
import json
import math
import time
import urllib.request
from dataclasses import asdict, dataclass
from pathlib import Path

import numpy as np

SIMBOLO = "ETHUSDT"
RSI_N = 14
RSI_BAIXO = 20
RSI_ALTO = 80
VENCIMENTO_MIN = 15
ATRASO_MIN = 1
PAYOUT = 0.80
STAKE_BRL = 5.0
INICIO = dt.datetime(2026, 12, 20, 4, 0, tzinfo=dt.timezone.utc)
AQUECIMENTO = dt.timedelta(days=2)
AQUECIMENTO_CANDLES = 5 * RSI_N  # RSI instável nos primeiros candles da série
AMOSTRAS_AVISO = (100, 300, 1000)
MIN_MS = 60_000
API = "https://data-api.binance.vision/api/v3/klines"


@dataclass(frozen=True)
class Aposta:
    sinal_ms: int
    direcao: int  # 1 = alta, -1 = queda
    entrada_ms: int
    vencimento_ms: int
    preco_entrada: float
    preco_saida: float
    resultado: str  # ganho | perda | empate


def rsi_wilder(c: np.ndarray, n: int = RSI_N) -> np.ndarray:
    """RSI de Wilder (média exponencial com alfa 1/n), causal."""
    c = np.asarray(c, dtype=float)
    d = np.diff(c, prepend=c[0])
    up = np.where(d > 0, d, 0.0)
    dn = np.where(d < 0, -d, 0.0)
    a = 1.0 / n
    mu = np.empty_like(c)
    md = np.empty_like(c)
    mu[0], md[0] = up[0], dn[0]
    for i in range(1, len(c)):
        mu[i] = mu[i - 1] + a * (up[i] - mu[i - 1])
        md[i] = md[i - 1] + a * (dn[i] - md[i - 1])
    with np.errstate(divide="ignore", invalid="ignore"):
        rs = mu / np.maximum(md, 1e-12)
    return 100 - 100 / (1 + rs)


def resultado(direcao: int, entrada: float, saida: float) -> str:
    mov = (saida - entrada) * direcao
    return "ganho" if mov > 0 else "perda" if mov < 0 else "empate"


def encontrar_apostas(t: np.ndarray, c: np.ndarray, inicio_ms: int) -> list[Aposta]:
    t = np.asarray(t, dtype=np.int64)
    c = np.asarray(c, dtype=float)
    r = rsi_wilder(c)
    sinal = np.where(r < RSI_BAIXO, 1, np.where(r > RSI_ALTO, -1, 0))
    passo = ATRASO_MIN + VENCIMENTO_MIN
    apostas: list[Aposta] = []
    livre_a_partir = -1
    for i in np.flatnonzero(sinal):
        if t[i] < inicio_ms or i < max(livre_a_partir, AQUECIMENTO_CANDLES):
            continue
        if i + passo >= len(c):
            break
        if t[i + passo] - t[i] != passo * MIN_MS:
            continue  # buraco nos candles: não dá para medir com honestidade
        e, s = c[i + ATRASO_MIN], c[i + passo]
        d = int(sinal[i])
        apostas.append(Aposta(int(t[i]), d, int(t[i + ATRASO_MIN]), int(t[i + passo]),
                              float(e), float(s), resultado(d, e, s)))
        livre_a_partir = i + passo
    return apostas


def wilson(k: int, n: int, z: float = 1.96) -> tuple[float, float]:
    if n == 0:
        return 0.0, 1.0
    p = k / n
    den = 1 + z * z / n
    centro = (p + z * z / (2 * n)) / den
    meia = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / den
    return centro - meia, centro + meia


def resumir(apostas: list[Aposta]) -> dict:
    g = sum(a.resultado == "ganho" for a in apostas)
    p = sum(a.resultado == "perda" for a in apostas)
    e = sum(a.resultado == "empate" for a in apostas)
    n = g + p
    lo, hi = wilson(g, n)
    return {
        "apostas": len(apostas), "ganhos": g, "perdas": p, "empates": e,
        "acerto": g / n if n else float("nan"), "ic95": (lo, hi),
        "pnl_brl": g * STAKE_BRL * PAYOUT - p * STAKE_BRL,
        "empate_minimo": 1 / (1 + PAYOUT),
    }


def baixar_candles(inicio_ms: int, fim_ms: int) -> tuple[np.ndarray, np.ndarray]:
    ts, cs = [], []
    t = inicio_ms
    while t < fim_ms:
        url = f"{API}?symbol={SIMBOLO}&interval=1m&startTime={t}&limit=1000"
        for tentativa in range(5):
            try:
                with urllib.request.urlopen(url, timeout=30) as resp:
                    lote = json.load(resp)
                break
            except OSError:
                if tentativa == 4:
                    raise
                time.sleep(2 ** tentativa)
        if not lote:
            break
        for k in lote:
            if k[6] >= fim_ms:  # candle ainda aberto
                break
            ts.append(int(k[0]))
            cs.append(float(k[4]))
        t = int(lote[-1][0]) + MIN_MS
    return np.array(ts, dtype=np.int64), np.array(cs)


def _fmt(ms: int) -> str:
    return dt.datetime.fromtimestamp(ms / 1000, dt.timezone.utc).strftime("%Y-%m-%d %H:%M")


def relatorio(apostas: list[Aposta], ate_ms: int) -> str:
    r = resumir(apostas)
    n = r["ganhos"] + r["perdas"]
    lo, hi = r["ic95"]
    be = r["empate_minimo"]
    if n < AMOSTRAS_AVISO[1]:
        veredito = f"Amostra pequena: primeira leitura com {AMOSTRAS_AVISO[1]} apostas."
    elif lo > be:
        veredito = "Acerto acima do empate com 95% de confiança."
    elif hi < be:
        veredito = "Acerto abaixo do empate com 95% de confiança: o sinal não se paga."
    else:
        veredito = "Ainda inconclusivo: o intervalo de confiança cruza o empate."
    acerto = f"{r['acerto']:.1%}" if n else "-"
    linhas = [
        "# Papel: opção binária de reversão em ETH (15 min, payout 80%)",
        "",
        f"- Início: {INICIO:%Y-%m-%d %H:%M} UTC; dados até {_fmt(ate_ms)} UTC",
        f"- Apostas: **{r['apostas']}** ({r['ganhos']} ganhos, {r['perdas']} perdas, {r['empates']} empates)",
        f"- Acerto: **{acerto}** (IC 95%: {lo:.1%} a {hi:.1%}); empate exige {be:.1%}",
        f"- Resultado simulado: R$ {r['pnl_brl']:+.2f} com R$ {STAKE_BRL:.0f} por aposta",
        f"- {veredito}",
        "",
        "## Últimas apostas (UTC)",
        "",
        "| Sinal | Direção | Entrada | Vencimento | Resultado |",
        "| --- | --- | --- | --- | --- |",
    ]
    for a in apostas[-10:][::-1]:
        linhas.append(f"| {_fmt(a.sinal_ms)} | {'alta' if a.direcao > 0 else 'queda'} | "
                      f"{a.preco_entrada:.2f} | {a.preco_saida:.2f} | {a.resultado} |")
    if not apostas:
        linhas.append("| - | - | - | - | nenhuma ainda |")
    linhas += ["", "Só registro: nenhuma conta, nenhuma ordem. Parâmetros congelados em trader_core/binarias_papel.py."]
    return "\n".join(linhas) + "\n"


def main(argv: list[str] | None = None) -> dict:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--out", required=True, type=Path)
    args = ap.parse_args(argv)
    agora = int(time.time() * 1000)
    t, c = baixar_candles(int((INICIO - AQUECIMENTO).timestamp() * 1000), agora)
    apostas = encontrar_apostas(t, c, int(INICIO.timestamp() * 1000))
    args.out.mkdir(parents=True, exist_ok=True)
    with open(args.out / "apostas.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(Aposta.__dataclass_fields__))
        w.writeheader()
        for a in apostas:
            w.writerow(asdict(a))
    texto = relatorio(apostas, int(t[-1]) if len(t) else agora)
    (args.out / "ULTIMO.md").write_text(texto, encoding="utf-8")
    hoje = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%d")
    (args.out / f"{hoje}.md").write_text(texto, encoding="utf-8")
    r = resumir(apostas)
    print(json.dumps({k: v for k, v in r.items()}, ensure_ascii=False, default=str))
    return r


if __name__ == "__main__":
    main()
