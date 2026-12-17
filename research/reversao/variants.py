"""Definição das variantes (sinais) das três hipóteses. Cada variante é um dict de parâmetros."""
from __future__ import annotations

from functools import lru_cache
from itertools import product

import numpy as np
import pandas as pd

import lib

H = {"1h": 1, "4h": 4, "1D": 24}


@lru_cache(maxsize=None)
def base(tf):
    D = lib.data(tf)
    Cf = D.C.ffill()
    return D, Cf, D.C.notna().to_numpy()


@lru_cache(maxsize=None)
def _rsi(tf, n):
    return lib.rsi(base(tf)[1], n).to_numpy()


@lru_cache(maxsize=None)
def _above_sma(tf, n):
    Cf = base(tf)[1]
    return (Cf > Cf.rolling(n).mean()).to_numpy()


@lru_cache(maxsize=None)
def _zret(tf, k, win):
    Cf = base(tf)[1]
    r = np.log(Cf).diff(k)
    return (r / r.rolling(win).std().shift(k)).to_numpy()   # desvio medido até antes da janela da queda


@lru_cache(maxsize=None)
def _bbz(tf, n):
    Cf = base(tf)[1]
    return ((Cf - Cf.rolling(n).mean()) / Cf.rolling(n).std()).to_numpy()


@lru_cache(maxsize=None)
def _volmult(tf, win):
    V = base(tf)[0].V
    return (V / V.rolling(win).mean().shift(1)).to_numpy()


def _filter(tf, flt):
    D = base(tf)[0]
    m = np.ones(D.C.shape, bool)
    if flt in ("sma200", "both"):
        m &= _above_sma(tf, 200)
    if flt in ("btc", "both"):
        m &= D.btc_up[:, None]
    if flt == "btc_down":
        m &= ~D.btc_up[:, None]
    return m


def signals(v: dict):
    """Retorna (D, entry, score, exit_sig, max_hold)."""
    tf = v["tf"]
    D, Cf, valid = base(tf)
    fam = v["fam"]
    with np.errstate(invalid="ignore"):
        if fam == "rsi":
            sc = _rsi(tf, v["n"])
            entry = sc < v["thr"]
            ex = _above_sma(tf, v["exit_sma"]) if v.get("exit_sma") else None
        elif fam == "zret":
            sc = _zret(tf, v["k"], 720 // H[tf])
            entry = sc < -v["z"]
            ex = None
        elif fam == "boll":
            sc = _bbz(tf, 20)
            entry = sc < -v["z"]
            ex = None
        elif fam == "capit":
            sc = _zret(tf, 1, 720 // H[tf])
            entry = (sc < -v["z"]) & (_volmult(tf, 168 // H[tf]) > v["vm"])
            ex = None
        else:
            raise ValueError(fam)
    entry = entry & valid & _filter(tf, v.get("flt", "none"))
    return D, entry, np.nan_to_num(sc, nan=0.0), ex, v["hold"]


def name(v: dict) -> str:
    return "|".join(f"{k}={v[k]}" for k in v)


def grid() -> list[dict]:
    out = []
    unis, flts = ["maj5", "maj20", "memes"], ["none", "sma200", "btc", "both"]
    # H1: RSI curto; saída por fechamento acima da média de 5 (limite 10 barras) ou por tempo (5 barras)
    for tf, (n, thr), (exs, hold), flt, u in product(
            ["1h", "4h", "1D"], [(2, 5), (2, 10), (3, 10), (3, 15), (5, 20), (5, 25)],
            [(5, 10), (None, 5)], flts, unis):
        out.append(dict(fam="rsi", tf=tf, n=n, thr=thr, exit_sma=exs, hold=hold, flt=flt, uni=u))
    # H2a: z-score do retorno de k horas (1h), saída por tempo
    for k, z, hold, flt, u in product([4, 8, 24], [2, 3, 4], [6, 24, 72], ["none", "btc"], unis):
        out.append(dict(fam="zret", tf="1h", k=k, z=z, hold=hold, flt=flt, uni=u))
    # H2b: fechamento abaixo da banda de Bollinger(20) inferior
    for (tf, hold), z, flt, u in product([("1h", 6), ("1h", 24), ("4h", 3), ("4h", 6), ("4h", 18)],
                                         [2.5, 3.0, 3.5], ["none", "btc"], unis):
        out.append(dict(fam="boll", tf=tf, z=z, hold=hold, flt=flt, uni=u))
    # H3: capitulação: barra com queda extrema (z do retorno de 1 barra) + volume vm x a média de 7 dias
    for (tf, hold), z, vm, flt, u in product([("1h", 6), ("1h", 24), ("1h", 72), ("4h", 6), ("4h", 18)],
                                             [3, 4], [3, 5], ["none", "btc"], unis):
        out.append(dict(fam="capit", tf=tf, z=z, vm=vm, hold=hold, flt=flt, uni=u))
    return out
