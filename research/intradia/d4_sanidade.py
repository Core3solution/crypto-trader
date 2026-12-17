"""Testes de sanidade e vizinhança das variantes escolhidas, SÓ na descoberta (2020-2023)."""
from __future__ import annotations

import numpy as np
import pandas as pd

import lib
from candidatas import CAND, trades

NPERM = 300


def line(tr: pd.DataFrame) -> str:
    s = lib.summarize(tr)
    daily = tr.groupby(tr.open_ts.dt.normalize())["net"].mean()   # cesta por dia: trades das 3 moedas no mesmo dia não são independentes
    td = daily.mean() / (daily.std(ddof=1) / np.sqrt(len(daily)))
    return (f"n={s['trades']:5d} dias={len(daily)} t_dia={td:+.2f} acerto={s['acerto']:.3f} PF={s['pf']:.2f} bruto={s['bruto_med']*100:+.3f}% "
            f"liq={s['liq_med']*100:+.3f}% t={s['t']:+.2f} | curva: ret={s['ret_total']*100:+.1f}% sharpe={s['sharpe']:.2f} dd={s['max_dd']*100:.1f}%")


def neighbours(p: dict) -> dict:
    out = {}
    if p["tipo"] == "orb":
        for k, vals in {"or_bars": [3, 5], "flat": [72, 120]}.items():
            for v in vals:
                out[f"{k}={v}"] = p | {k: v}
        if p["trend"]:
            for v in (38, 62):
                out[f"trend={v}"] = p | {"trend": v}
        other = "mid" if p["stop"] == "low" else "low"
        out[f"stop={other}"] = p | {"stop": other}
    else:
        for k, vals in {"look": [18, 30], "hold": [20, 32], "thr": [0.015, 0.025]}.items():
            for v in vals:
                out[f"{k}={v}"] = p | {k: v}
    return out


def main(end: str = lib.DISC_END, tag: str = "descoberta") -> None:
    rng = np.random.default_rng(19)
    rows = []
    for name, p in CAND.items():
        tr = trades(p, end)
        print(f"\n##### {name}  [{tag}]\n  base        {line(tr)}")
        y = tr.groupby(tr.open_ts.dt.year)["net"].agg(["size", "mean"])
        print("  por ano (n, líquido médio %): " + "  ".join(f"{i}: {int(r['size'])}, {r['mean']*100:+.3f}" for i, r in y.iterrows()))
        print("  por moeda (líquido médio %):  " + "  ".join(f"{s[:3]} {tr[tr.sym == s].net.mean()*100:+.3f}" for s in lib.SYMS_15M))
        print(f"  saídas: {tr['how'].value_counts().to_dict() if 'how' in tr else 'tempo'}")
        d1 = trades(p, end, delay=1)
        print(f"  atraso +1   {line(d1)}")
        act = tr["net"].mean()
        res = {}
        for mode in (["todos", "filtro"] if p["tipo"] == "orb" and p["trend"] else ["todos"]):
            sims = np.array([trades(p, end, rng=rng, shuffle=mode)["net"].mean() for _ in range(NPERM)])
            res[mode] = (sims.mean(), float((sims >= act).mean()))
            print(f"  embaralhado ({mode:6s}): média {sims.mean()*100:+.3f}%  p95 {np.quantile(sims, .95)*100:+.3f}%  "
                  f"real {act*100:+.3f}%  p-valor {res[mode][1]:.3f}")
        nb = {}
        for k, q in neighbours(p).items():
            t2 = trades(q, end)
            nb[k] = t2["net"].mean()
            print(f"  vizinho {k:10s} {line(t2)}")
        rows.append({"variante": name, "liq": act, "liq_atraso1": d1["net"].mean(),
                     "p_embaralhado_todos": res["todos"][1], "p_embaralhado_filtro": res.get("filtro", (np.nan, np.nan))[1],
                     "vizinhos_positivos": f"{sum(v > 0 for v in nb.values())}/{len(nb)}"})
    pd.DataFrame(rows).to_csv(lib.OUT / f"d4_sanidade_{tag}.csv", index=False)


if __name__ == "__main__":
    main()
