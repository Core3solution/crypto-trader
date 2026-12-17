"""H1/H2: grade de variantes de reversão e tendência do spread, carteira de 8 pares com peso igual."""
from __future__ import annotations

import numpy as np
import pandas as pd

import lib
import pairs
from lib import c

H1_GRID = [(w, k) for w in (72, 168, 336, 720, 1440) for k in (1.5, 2.0, 2.5)]
H2_GRID = [(n, n // 2) for n in (168, 336, 720, 1440, 2160)]


def positions(kind: str, a: str, b: str, prm: tuple) -> np.ndarray:
    s = pairs.log_ratio(a, b)
    if kind == "rev":
        w, k = prm[0], prm[1]
        hold = prm[2] if len(prm) > 2 else w
        zs = prm[3] if len(prm) > 3 else np.inf
        return pairs.state_reversion(pairs.zscore(s, w).to_numpy(), k, hold, zs)
    if kind == "trend":
        return pairs.state_breakout(s, prm[0], prm[1])
    raise ValueError(kind)


def run_variant(kind: str, prm: tuple, plist=pairs.PAIRS, delay: int = 1, impl: str = "spot_perp",
                shuffle_seed: int | None = None) -> tuple[dict, dict]:
    per = {}
    for i, (a, b) in enumerate(plist):
        pos = positions(kind, a, b, prm)
        if shuffle_seed is not None:
            pos = shuffle_blocks(pos, np.random.default_rng(shuffle_seed + i))
        per[(a, b)] = pairs.run_pair(a, b, pos, delay=delay, impl=impl)
    return pairs.portfolio(list(per.values())), per


def shuffle_blocks(pos: np.ndarray, rng) -> np.ndarray:
    """Embaralha: mantém a duração de cada trade e de cada intervalo parado, permuta a ordem e sorteia o lado.
    Feito separadamente em cada janela (descoberta/validação) para preservar a frequência."""
    idx = lib.panel()["idx"]
    out = np.zeros_like(pos)
    cut = int(np.searchsorted(idx, pd.Timestamp(c.VALIDATION[0], tz="UTC")))
    for lo, hi in ((0, cut), (cut, len(pos))):
        seg = pos[lo:hi]
        edges = np.r_[0, np.flatnonzero(seg[1:] != seg[:-1]) + 1, len(seg)]
        blocks = [(seg[edges[i]] != 0, edges[i + 1] - edges[i]) for i in range(len(edges) - 1)]
        order = rng.permutation(len(blocks))
        i = lo
        for j in order:
            act, n = blocks[j]
            out[i:i + n] = rng.choice([-1.0, 1.0]) if act else 0.0
            i += n
    return out


def row(name: str, res: dict, span) -> dict:
    idx = lib.panel()["idx"]
    r = {"variante": name}
    r.update(lib.summarize(res["net"], res["traded"], res["tc"], res["fund"], idx, span, res["trades"], res["unreal"]))
    r["expos"] = float(c.window(pd.Series(res["exposure"], idx), span).mean())
    r["bruto_ano"] = float(c.window(pd.Series(res["gross"], idx), span).sum() / (len(c.window(pd.Series(res["gross"], idx), span)) / 8760))
    return r


COLS = ["variante", "trades", "pf", "win", "sharpe", "cagr", "maxdd", "giro_ano", "bruto_ano", "custo_ano",
        "funding_ano", "expos", "anos_pos", "por_ano"]

if __name__ == "__main__":
    rows = []
    for w, k in H1_GRID:
        res, _ = run_variant("rev", (w, k))
        rows.append(row(f"rev W={w}h k={k}", res, c.DISCOVERY))
    for n, m in H2_GRID:
        res, _ = run_variant("trend", (n, m))
        rows.append(row(f"trend N={n}h out={m}h", res, c.DISCOVERY))
    print(lib.fmt(rows, COLS))
