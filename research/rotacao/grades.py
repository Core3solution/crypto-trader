"""Grades de variantes das três hipóteses. Cada função devolve (DataFrame de parâmetros, resultado do motor, índice)."""
from __future__ import annotations

import itertools
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
import motor  # noqa: E402
import sinais  # noqa: E402

H1_GRID = dict(R=[7, 14, 28], K=[2, 3, 4, 5], L=[7, 14, 21, 30, 45, 60, 90], pond=["igual", "ivol"],
               filtro=["nenhum", "btc50", "btc100", "btc200", "dual", "btc100+dual"])
H2_GRID = dict(R=[7, 14, 28], K=[2, 3, 4, 5], L=[7, 14, 21, 30, 45, 60, 90], pond=["igual", "ivol"])
H3_GRID = dict(sinal=["mom14", "mom30", "mom60", "mom90", "ma20", "ma50", "ma100", "ma200", "blend"],
               vendido=[False, True], universo=["todas", "btc_eth", "btc"], R=[1, 7], alvo=[0.10, 0.20, 0.40])
H2_INICIO = "2020-11-01"   # a partir daqui há >= 10 perps com 90 dias de histórico


def _run(P, specs, T_list, reb_list, band, chunk=200):
    outs = []
    for i in range(0, len(T_list), chunk):
        T = np.stack(T_list[i:i + chunk]).astype(np.float32)
        reb = np.stack(reb_list[i:i + chunk])
        outs.append(motor.simulate(T, reb, P.R, P.F, P.C, band=band))
    res = {k: np.concatenate([o[k] for o in outs]) for k in outs[0]}
    return pd.DataFrame(specs), res, P.idx


def h1(grid=H1_GRID, band=motor.BANDA_CONTA, atraso=0, off=0, excluir=("SHIBUSDT", "PEPEUSDT"),
       filtro_diario=True, P=None):
    P = P or sinais.Painel("spot", excluir=excluir)
    specs, Ts, rebs = [], [], []
    for L, K, pond, filtro in itertools.product(grid["L"], grid["K"], grid["pond"], grid["filtro"]):
        T, reg = sinais.h1_alvo(P, L, K, pond, filtro, atraso)
        for R in grid["R"]:
            rb = P.reb(R, off)
            if reg is not None and filtro_diario:
                rb = rb | sinais.flips(reg)     # virada do regime do BTC dispara rebalanceamento no dia
            specs.append(dict(R=R, K=K, L=L, pond=pond, filtro=filtro)); Ts.append(T); rebs.append(rb)
    return _run(P, specs, Ts, rebs, band)


def h2(grid=H2_GRID, band=0.0, atraso=0, off=0):
    P = sinais.Painel("perp")
    specs, Ts, rebs = [], [], []
    for L, K, pond in itertools.product(grid["L"], grid["K"], grid["pond"]):
        T = sinais.h2_alvo(P, L, K, pond, atraso)
        for R in grid["R"]:
            specs.append(dict(R=R, K=K, L=L, pond=pond)); Ts.append(T); rebs.append(P.reb(R, off))
    return _run(P, specs, Ts, rebs, band)


UNIV = {"todas": None, "btc_eth": ["BTCUSDT", "ETHUSDT"], "btc": ["BTCUSDT"]}


def h3(grid=H3_GRID, atraso=0, off=0, band=None):
    frames, ress, idx = [], [], None
    for vendido, uni in itertools.product(grid["vendido"], grid["universo"]):
        P = sinais.Painel("perp" if vendido else "spot", apenas=UNIV[uni])
        b = band if band is not None else (0.0 if uni == "todas" else motor.BANDA_CONTA)
        specs, Ts, rebs = [], [], []
        for sinal, alvo in itertools.product(grid["sinal"], grid["alvo"]):
            T = sinais.h3_alvo(P, sinal, vendido, alvo, atraso)
            for R in grid["R"]:
                specs.append(dict(sinal=sinal, vendido=vendido, universo=uni, R=R, alvo=alvo))
                Ts.append(T); rebs.append(P.reb(R, off))
        df, res, idx = _run(P, specs, Ts, rebs, b)
        frames.append(df); ress.append(res)
    return pd.concat(frames, ignore_index=True), {k: np.concatenate([r[k] for r in ress]) for k in ress[0]}, idx


def referencias():
    """BTC comprar-e-segurar e cesta de pesos iguais (rebalanceada a cada 28 dias, todas as elegíveis)."""
    P = sinais.Painel("spot")
    D, N = P.R.shape
    Tb = np.zeros((D, N)); Tb[:, P.cols.index("BTCUSDT")] = 1.0
    rb_b = np.zeros(D, bool); rb_b[0] = True
    Te = P.elig / np.maximum(P.elig.sum(1, keepdims=True), 1)
    rb_e = P.reb(28); rb_e[0] = True
    res = motor.simulate(np.stack([Tb, Te]), np.stack([rb_b, rb_e]), P.R, P.F, P.C, band=0.0)
    return pd.DataFrame({"nome": ["BTC B&H", "Cesta pesos iguais"]}), res, P.idx
