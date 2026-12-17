"""Fase 1: SOMENTE janela de descoberta (2020-2023). Nenhuma métrica de 2024-2025 é calculada aqui."""
from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import common  # noqa: E402
import grades  # noqa: E402
import motor  # noqa: E402

OUT = Path(__file__).resolve().parent / "resultados"
pd.set_option("display.width", 250); pd.set_option("display.max_rows", 400); pd.set_option("display.max_columns", 40)
D = common.DISCOVERY


def marg(df, cols, val=("sharpe", "cagr", "maxdd", "giro_aa", "custo_aa")):
    for c in cols:
        print(f"\n-- mediana por {c}"); print(df.groupby(c)[list(val)].median().round(3).to_string())


def main():
    OUT.mkdir(exist_ok=True)
    s, res, idx = grades.referencias()
    ref = pd.concat([s, motor.stats(res, idx, D)], axis=1); print(ref.round(3).to_string())
    ref.to_csv(OUT / "ref_descoberta.csv", index=False)

    s, res, idx = grades.h1()
    h1 = pd.concat([s, motor.stats(res, idx, D)], axis=1); h1.to_csv(OUT / "h1_descoberta.csv", index=False)
    print("\n===== H1 rotação comprada:", len(h1), "variantes")
    marg(h1, ["R", "K", "L", "pond", "filtro"])
    print(h1.pivot_table(index="L", columns="filtro", values="sharpe", aggfunc="median").round(2).to_string())
    print(h1.pivot_table(index="L", columns="filtro", values="maxdd", aggfunc="median").round(2).to_string())
    print(h1.pivot_table(index="L", columns="filtro", values="a2022", aggfunc="median").round(2).to_string())
    print(h1.pivot_table(index=["R", "K"], columns="filtro", values="sharpe", aggfunc="median").round(2).to_string())

    s, res, idx = grades.h2()
    h2 = pd.concat([s, motor.stats(res, idx, (grades.H2_INICIO, D[1]))], axis=1); h2.to_csv(OUT / "h2_descoberta.csv", index=False)
    print("\n===== H2 long-short perp:", len(h2), "variantes")
    marg(h2, ["R", "K", "L", "pond"])
    print(h2.pivot_table(index="L", columns=["R"], values="sharpe", aggfunc="median").round(2).to_string())
    print(h2.pivot_table(index="L", columns=["K"], values="sharpe", aggfunc="median").round(2).to_string())

    s, res, idx = grades.h3()
    h3 = pd.concat([s, motor.stats(res, idx, D)], axis=1); h3.to_csv(OUT / "h3_descoberta.csv", index=False)
    print("\n===== H3 tendência com alvo de vol:", len(h3), "variantes")
    marg(h3, ["sinal", "vendido", "universo", "R", "alvo"], val=("sharpe", "cagr", "maxdd", "vol", "giro_aa", "custo_aa", "expo"))
    for v in (False, True):
        x = h3[h3.vendido == v]
        print("vendido =", v); print(x.pivot_table(index="sinal", columns=["universo", "R"], values="sharpe", aggfunc="median").round(2).to_string())
        print(x.pivot_table(index="sinal", columns=["universo", "alvo"], values="maxdd", aggfunc="median").round(2).to_string())


if __name__ == "__main__":
    main()
