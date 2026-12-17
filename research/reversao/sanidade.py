"""Testes de sanidade para as variantes escolhidas: atraso +1 barra, sinais embaralhados,
vizinhança de parâmetros (+-25%), custo dobrado/triplicado, concentração em eventos."""
from __future__ import annotations

import numpy as np
import pandas as pd

import lib
import variants as V

SELECIONADAS = {
    "A_zret4h": dict(fam="zret", tf="1h", k=4, z=4, hold=6, flt="btc", uni="maj20"),
    "B_capit": dict(fam="capit", tf="1h", z=3, vm=5, hold=24, flt="btc", uni="maj20"),
    "C_rsi4h": dict(fam="rsi", tf="4h", n=3, thr=10, exit_sma=5, hold=10, flt="both", uni="maj5"),
    "D_memes": dict(fam="zret", tf="1h", k=24, z=2, hold=72, flt="btc", uni="memes"),
}
VIZINHOS = {  # parâmetro -> (-25%, +25%)
    "A_zret4h": {"k": (3, 5), "z": (3, 5), "hold": (4, 8)},
    "B_capit": {"z": (2.25, 3.75), "vm": (3.75, 6.25), "hold": (18, 30)},
    "C_rsi4h": {"n": (2, 4), "thr": (7.5, 12.5), "exit_sma": (4, 6), "hold": (8, 12)},
    "D_memes": {"k": (18, 30), "z": (1.5, 2.5), "hold": (54, 90)},
}


def trades(v, delay=0, span=None):
    D, entry, score, ex, hold = V.signals(v)
    t = lib.gen_trades(D, entry, score, ex, hold, D.cols(v["uni"]), delay=delay)
    if span:
        lo, hi = pd.Timestamp(span[0], tz="UTC"), pd.Timestamp(span[1], tz="UTC") + pd.Timedelta(days=1)
        t = t[(t["entry"] >= lo) & (t["entry"] < hi)]
    return D, t


def shuffle(v, span, n_iter=200, regime_only=False, seed=7):
    """Mesmo nº de trades por moeda, datas de entrada aleatórias na janela (opcional: só no regime do filtro)."""
    D, entry, score, ex, hold = V.signals(v)
    _, t = trades(v, span=span)
    cnt = t.groupby("s").size()
    lo, hi = D.idx.searchsorted(pd.Timestamp(span[0], tz="UTC")), D.idx.searchsorted(pd.Timestamp(span[1], tz="UTC") + pd.Timedelta(days=1))
    rng = np.random.default_rng(seed)
    valid = D.C.notna().to_numpy()
    if regime_only:
        valid = valid & V._filter(v["tf"], v.get("flt", "none"))
    means = []
    for _ in range(n_iter):
        e = np.zeros_like(entry)
        for j, n in cnt.items():
            cand = np.flatnonzero(valid[lo:hi - hold - 2, j]) + lo
            e[rng.choice(cand, size=min(n, cand.size), replace=False), j] = True
        tt = lib.gen_trades(D, e, score, ex, hold, D.cols(v["uni"]))
        means.append(tt["ret"].mean())
    return np.array(means)


def report(nome, v, span, n_iter=200):
    D, t = trades(v, span=span)
    r = lib.evaluate(D, t, span)
    out = {"variante": nome, "n": r["n"], "avg%": r["avg%"], "pf": r["pf"], "p_sharpe": r.get("p_sharpe"), "p_dd%": r.get("p_dd%")}
    # atraso
    _, t1 = trades(v, delay=1, span=span)
    out["atraso+1 avg%"] = 100 * t1["ret"].mean()
    out["atraso+1 pf"] = lib.common.trade_stats(t1["ret"])["profit_factor"]
    # custo extra por lado (slippage maior em pânico)
    c2 = D.cost[t["s"].to_numpy()]
    for extra, lab in [(0.001, "+0,10%/lado"), (0.0025, "+0,25%/lado")]:
        out[f"avg% custo {lab}"] = 100 * (t["ret"] - 2 * extra).mean()
    # embaralhado
    for ro, lab in [(False, "aleat."), (True, "aleat. no regime")]:
        m = shuffle(v, span, n_iter, ro)
        out[f"{lab} avg%"] = 100 * m.mean()
        out[f"{lab} p95%"] = 100 * np.quantile(m, 0.95)
        out[f"{lab} p-valor"] = float((m >= t["ret"].mean()).mean())
    # concentração: dias distintos, t por dia, sem os 5 melhores dias, por moeda
    day = t["entry"].dt.strftime("%Y-%m-%d")
    bd = t.groupby(day)["ret"].agg(["mean", "sum", "size"])
    out["dias c/ entrada"] = len(bd)
    out["t (média por dia)"] = float(bd["mean"].mean() / (bd["mean"].std(ddof=1) / np.sqrt(len(bd)))) if len(bd) > 2 else np.nan
    out["avg% por dia"] = 100 * bd["mean"].mean()
    top = bd["sum"].nlargest(5)
    out["% do lucro nos 5 melhores dias"] = 100 * top.sum() / t["ret"].sum() if t["ret"].sum() != 0 else np.nan
    out["avg% sem 5 melhores dias"] = 100 * t[~day.isin(top.index)]["ret"].mean()
    out["moedas com avg>0"] = f"{int((t.groupby('s')['ret'].mean() > 0).sum())}/{t['s'].nunique()}"
    # vizinhança
    viz = []
    for p, alts in VIZINHOS[nome].items():
        for a in alts:
            v2 = dict(v); v2[p] = a
            _, t2 = trades(v2, span=span)
            viz.append((f"{p}={a}", len(t2), 100 * t2["ret"].mean(), lib.common.trade_stats(t2["ret"]).get("profit_factor", np.nan)))
    out["vizinhos (param, n, avg%, pf)"] = "; ".join(f"{a}: n={n}, {m:.2f}%, PF {pf:.2f}" for a, n, m, pf in viz)
    out["vizinhos com avg>0"] = f"{sum(m > 0 for _, _, m, _ in viz)}/{len(viz)}"
    return out


def main(span=lib.DISC, tag="descoberta"):
    rows = [report(n, v, span) for n, v in SELECIONADAS.items()]
    df = pd.DataFrame(rows).set_index("variante").T
    df.to_csv(lib.Path(__file__).parent / "out" / f"sanidade_{tag}.csv")
    with pd.option_context("display.width", 250, "display.max_colwidth", 200):
        print(df.to_string())


if __name__ == "__main__":
    main()
