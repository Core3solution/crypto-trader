"""Fase 2: variantes FIXADAS após a descoberta (lista abaixo, escrita antes de olhar 2024-2025).
Roda descoberta e validação lado a lado e grava os retornos diários. Cada linha de ESCOLHAS = 1 olhada na validação."""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import common  # noqa: E402
import grades  # noqa: E402
import motor  # noqa: E402
import sanidade  # noqa: E402

OUT = Path(__file__).resolve().parent / "resultados"
pd.set_option("display.width", 280); pd.set_option("display.max_columns", 40)

ESCOLHAS = [
    ("V1 H1 rotação K5 L30 R14 igual BTC>MM100", "h1", dict(R=14, K=5, L=30, pond="igual", filtro="btc100")),
    ("V2 cesta igual (todas) + BTC>MM100, sem seleção", "cesta", dict(n=100)),
    ("V3 H2 long-short perp K5 L30 R7 ivol", "h2", dict(R=7, K=5, L=30, pond="ivol")),
    ("V4 H3 tendência comprada, todas, blend, R7, vol 10% (inviável na conta)", "h3", dict(sinal="blend", vendido=False, universo="todas", R=7, alvo=0.10)),
    ("V5 H3 tendência comprada, BTC+ETH, blend, R7, vol 10%", "h3", dict(sinal="blend", vendido=False, universo="btc_eth", R=7, alvo=0.10)),
    ("V6 H3 tendência long-short perp, todas, blend, R7, vol 10%", "h3", dict(sinal="blend", vendido=True, universo="todas", R=7, alvo=0.10)),
    ("V7 H3 tendência comprada, BTC+ETH, blend, R7, vol 20%", "h3", dict(sinal="blend", vendido=False, universo="btc_eth", R=7, alvo=0.20)),
]


def rodar(tipo, par, **kw):
    g = {k: [v] for k, v in par.items()}
    if tipo == "h1":
        _, res, idx = grades.h1(grid=g, **kw)
    elif tipo == "h2":
        _, res, idx = grades.h2(grid=g, **kw)
    elif tipo == "h3":
        _, res, idx = grades.h3(grid=g, **kw)
    elif tipo == "cesta":
        _, res, idx = sanidade.cesta_filtrada(common.DISCOVERY, **par, **kw)
    return res, idx


def linha(nome, res, idx, ini_desc=common.DISCOVERY[0]):
    out = {"variante": nome}
    for tag, span in (("D", (ini_desc, common.DISCOVERY[1])), ("V", common.VALIDATION)):
        st = motor.stats(res, idx, span).iloc[0]
        for k in ("cagr", "sharpe", "maxdd", "vol", "giro_aa", "custo_aa", "expo"):
            out[f"{tag}_{k}"] = st[k]
        for k in st.index:
            if k.startswith("a20"):
                out[k] = st[k]
    return out


def main():
    OUT.mkdir(exist_ok=True)
    rows, rets = [], {}
    s, res, idx = grades.referencias()
    for i, n in enumerate(s["nome"]):
        r1 = {k: v[i:i + 1] for k, v in res.items()}
        rows.append(linha(n, r1, idx)); rets[n] = pd.Series(res["ret"][i], index=idx)
    for nome, tipo, par in ESCOLHAS:
        res, idx = rodar(tipo, par)
        rows.append(linha(nome, res, idx, grades.H2_INICIO if tipo == "h2" else common.DISCOVERY[0]))
        rets[nome] = pd.Series(res["ret"][0], index=idx)
    df = pd.DataFrame(rows)
    df.to_csv(OUT / "validacao.csv", index=False)
    pd.DataFrame(rets).to_csv(OUT / "retornos_diarios.csv")
    print(df.set_index("variante").round(3).T.to_string())
    # conferência com common.equity_stats / by_year
    for n, r in rets.items():
        v = common.window(r, common.VALIDATION)
        print(n, {k: round(x, 3) for k, x in common.equity_stats(v).items()}, common.by_year(v).round(3).to_dict())
    return df


if __name__ == "__main__":
    main()
