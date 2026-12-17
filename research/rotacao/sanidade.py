"""Fase 1b: testes de sanidade e comparações, por janela (padrão: SÓ descoberta)."""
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
import sinais  # noqa: E402

pd.set_option("display.width", 250); pd.set_option("display.max_rows", 400); pd.set_option("display.max_columns", 40)
COLS = ["cagr", "sharpe", "maxdd", "vol", "giro_aa", "custo_aa", "expo"]
H1C = dict(R=14, K=5, L=30, pond="igual", filtro="btc100")


def g1(**kw):
    return {k: [v] for k, v in {**H1C, **kw}.items()}


def h1_um(span, label, grid=None, **kw):
    s, res, idx = grades.h1(grid=grid or g1(), **kw)
    st = motor.stats(res, idx, span); st.insert(0, "teste", label)
    return st


def cesta_filtrada(span, n=100, R=28, atraso=0, band=0.0):
    """Cesta de pesos iguais de todas as elegíveis + filtro BTC > MMn (sem seleção por momentum)."""
    P = sinais.Painel("spot")
    reg = sinais.btc_regime(n, atraso)
    T = P.elig / np.maximum(P.elig.sum(1, keepdims=True), 1) * reg[:, None]
    rb = P.reb(R) | sinais.flips(reg)
    res = motor.simulate(T[None], rb[None], P.R, P.F, P.C, band=band)
    return motor.stats(res, P.idx, span), res, P.idx


def h1_aleatorio(span, n=300, seed=0, **par):
    """Mesmo calendário e mesmo filtro, mas K moedas sorteadas entre as elegíveis (score aleatório)."""
    p = {**H1C, **par}
    P = sinais.Painel("spot"); rng = np.random.default_rng(seed)
    reg = sinais.btc_regime(int(p["filtro"][3:]))
    rb = P.reb(p["R"]) | sinais.flips(reg)
    Ts = []
    for _ in range(n):
        mask = sinais.topk(rng.random(P.R.shape), P.elig, p["K"])
        Ts.append(sinais.pesos(mask, p["K"]) * reg[:, None])
    res = motor.simulate(np.stack(Ts).astype(np.float32), np.repeat(rb[None], n, 0), P.R, P.F, P.C, band=motor.BANDA_CONTA)
    return motor.stats(res, P.idx, span)


def regime_deslocado(span, n=300, seed=1, **par):
    """Mesmas moedas escolhidas, mas o regime do BTC é deslocado circularmente no tempo (mesma frequência e blocos)."""
    p = {**H1C, **par}
    P = sinais.Painel("spot"); rng = np.random.default_rng(seed)
    T0, _ = sinais.h1_alvo(P, p["L"], p["K"], p["pond"], "nenhum")
    reg = sinais.btc_regime(int(p["filtro"][3:]))
    Ts, rbs = [], []
    for _ in range(n):
        r = np.roll(reg, int(rng.integers(60, len(reg) - 60)))
        Ts.append(T0 * r[:, None]); rbs.append(P.reb(p["R"]) | sinais.flips(r))
    res = motor.simulate(np.stack(Ts).astype(np.float32), np.stack(rbs), P.R, P.F, P.C, band=motor.BANDA_CONTA)
    return motor.stats(res, P.idx, span)


def pct(real, dist):
    return float((dist < real).mean())


def main(span=common.DISCOVERY):
    print("JANELA", span)
    rows = [h1_um(span, "H1 base " + str(H1C))]
    rows.append(h1_um(span, "atraso +1 dia", atraso=1))
    rows.append(h1_um(span, "atraso +2 dias", atraso=2))
    for off in range(1, 14, 2):
        rows.append(h1_um(span, f"dia de rebalanceamento deslocado {off}", off=off))
    rows.append(h1_um(span, "sem banda de ordem mínima", band=0.0))
    rows.append(h1_um(span, "filtro só no rebalanceamento", filtro_diario=False))
    rows.append(h1_um(span, "com SHIB/PEPE", excluir=()))
    rows.append(h1_um(span, "sem DOGE", excluir=("SHIBUSDT", "PEPEUSDT", "DOGEUSDT")))
    for k, vals in dict(R=[7, 28], K=[3, 4], L=[21, 45], pond=["ivol"], filtro=["btc50", "btc200", "nenhum"]).items():
        for v in vals:
            rows.append(h1_um(span, f"vizinho {k}={v}", grid=g1(**{k: v})))
    st, _, _ = cesta_filtrada(span); st.insert(0, "teste", "CESTA igual (todas) + BTC>MM100, sem seleção"); rows.append(st)
    st, _, _ = cesta_filtrada(span, n=50); st.insert(0, "teste", "CESTA igual (todas) + BTC>MM50"); rows.append(st)
    st, _, _ = cesta_filtrada(span, n=200); st.insert(0, "teste", "CESTA igual (todas) + BTC>MM200"); rows.append(st)
    df = pd.concat(rows, ignore_index=True)
    print(df.round(3).to_string())
    base = df.iloc[0]
    al = h1_aleatorio(span); rg = regime_deslocado(span)
    print("\nSeleção aleatória de K moedas (300 sorteios): sharpe mediana %.2f [p5 %.2f, p95 %.2f]; cagr mediana %.2f; percentil da estratégia: sharpe %.2f, cagr %.2f"
          % (al.sharpe.median(), al.sharpe.quantile(.05), al.sharpe.quantile(.95), al.cagr.median(), pct(base.sharpe, al.sharpe), pct(base.cagr, al.cagr)))
    print("Regime BTC deslocado no tempo (300): sharpe mediana %.2f [p5 %.2f, p95 %.2f]; maxdd mediana %.2f; percentil da estratégia: sharpe %.2f"
          % (rg.sharpe.median(), rg.sharpe.quantile(.05), rg.sharpe.quantile(.95), rg.maxdd.median(), pct(base.sharpe, rg.sharpe)))
    return df


if __name__ == "__main__":
    main()
