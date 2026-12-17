"""Motor de simulação de carteira diária, vetorizado sobre variantes.

Convenção temporal: o alvo T[d] é calculado só com fechamentos até o dia d-1 (barra fechada às
00:00 UTC do dia d) e executado na ABERTURA do dia d. A carteira rende abertura(d) -> abertura(d+1).
Pesos são frações do patrimônio; negativos = vendido em perp. Caixa = 1 - soma(pesos comprados).
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import common  # noqa: E402

BANDA_CONTA = common.MIN_ORDER_USDT / common.CAPITAL_USDT  # ordem mínima como fração do capital (~5,7%)


def simulate(T, reb, R, F, C, band=0.0, cap=1.0):
    """T: (V,D,N) pesos-alvo; reb: (V,D) bool (dia de rebalanceamento); R: (D,N) retorno abertura->abertura;
    F: (D,N) funding diário (0 no spot); C: (N,) custo por lado. band: ordens com |delta peso| < band não
    são executadas (ordem mínima), exceto zeragens. cap: exposição bruta máxima.
    Retorna dict de arrays (V,D): ret, giro, custo, bruto."""
    V, D, N = T.shape
    w = np.zeros((V, N))
    ret = np.zeros((V, D)); giro = np.zeros((V, D)); custo = np.zeros((V, D)); bruto = np.zeros((V, D))
    for d in range(D):
        rb = reb[:, d]
        if rb.any():
            tgt = np.nan_to_num(T[rb, d, :].astype(float))
            cur = w[rb]
            delta = tgt - cur
            if band > 0:
                ok = (np.abs(delta) >= band) | ((tgt == 0) & (cur != 0))
                delta = np.where(ok, delta, 0.0)
                new = cur + delta
                exc = np.abs(new).sum(1) - cap
                # se ordens ignoradas deixarem a carteira acima do limite, reduz as ordens que aumentam posição
                inc = np.where(np.sign(delta) == np.sign(new), np.abs(delta), 0.0)
                tot = inc.sum(1)
                f = np.where((exc > 1e-12) & (tot > 0), np.clip(1 - exc / np.where(tot > 0, tot, 1), 0, 1), 1.0)
                delta = np.where(inc > 0, delta * f[:, None], delta)
            new = cur + delta
            giro[rb, d] = np.abs(delta).sum(1)
            custo[rb, d] = (np.abs(delta) * C).sum(1)
            w[rb] = new
        bruto[:, d] = np.abs(w).sum(1)
        pnl = (w * R[d]).sum(1) - (w * F[d]).sum(1) - custo[:, d]
        ret[:, d] = pnl
        w = w * (1 + R[d]) / (1 + pnl)[:, None]
    return {"ret": ret, "giro": giro, "custo": custo, "bruto": bruto}


def stats(res, idx: pd.DatetimeIndex, span) -> pd.DataFrame:
    """Métricas por variante numa janela (mesmas fórmulas de common.equity_stats)."""
    m = np.asarray((idx >= pd.Timestamp(span[0], tz="UTC")) & (idx <= pd.Timestamp(span[1], tz="UTC")))
    r = res["ret"][:, m]
    n = r.shape[1]; yrs = n / 365
    eq = np.cumprod(1 + r, axis=1)
    dd = (eq / np.maximum.accumulate(eq, axis=1) - 1).min(1)
    sd = r.std(1, ddof=1)
    out = pd.DataFrame({
        "cagr": np.where(eq[:, -1] > 0, eq[:, -1] ** (1 / yrs) - 1, np.nan),
        "sharpe": np.where(sd > 0, r.mean(1) / np.where(sd > 0, sd, 1) * np.sqrt(365), 0.0),
        "maxdd": dd,
        "vol": sd * np.sqrt(365),
        "giro_aa": res["giro"][:, m].sum(1) / yrs,
        "custo_aa": res["custo"][:, m].sum(1) / yrs,
        "expo": res["bruto"][:, m].mean(1),
    })
    years = idx[m].year.values
    for y in np.unique(years):
        out[f"a{y}"] = np.prod(1 + r[:, years == y], axis=1) - 1
    return out


def series(res, idx, v) -> pd.Series:
    return pd.Series(res["ret"][v], index=idx)
