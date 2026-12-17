"""Monta painéis diários (UTC) a partir do 1h: spot, perp e funding. Cache em cache/*.pkl."""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import common  # noqa: E402

CACHE = Path(__file__).resolve().parent / "cache"
END = "2025-12-31"


def _daily(sym: str, kind: str) -> pd.DataFrame:
    h = common.load(sym, kind)
    d = common.resample(h, "1D")
    n = h["close"].resample("1D").count()
    d["nbars"] = n.reindex(d.index)
    return d


def build() -> dict:
    out = {}
    for kind, tag in (("1h", "spot"), ("perp_1h", "perp")):
        syms = [s for s in common.available(kind) if s.endswith("USDT")]
        o, c, nb = {}, {}, {}
        for s in syms:
            d = _daily(s, kind)
            o[s], c[s], nb[s] = d["open"], d["close"], d["nbars"]
        idx = pd.date_range("2019-01-01", END, freq="1D", tz="UTC")
        out[f"{tag}_open"] = pd.DataFrame(o).reindex(idx)
        out[f"{tag}_close"] = pd.DataFrame(c).reindex(idx)
        out[f"{tag}_nbars"] = pd.DataFrame(nb).reindex(idx)
    # funding: taxa com ts em (d 00:00, d+1 00:00] é atribuída à posição mantida no dia d
    f = {}
    for s in common.available("funding"):
        x = common.load(s, "funding")["funding_rate"]
        x.index = x.index - pd.Timedelta(seconds=1)
        f[s] = x.resample("1D").sum()
    out["funding"] = pd.DataFrame(f).reindex(out["perp_open"].index).reindex(columns=out["perp_open"].columns)
    return out


def get() -> dict:
    p = CACHE / "diario.pkl"
    if p.exists():
        return pd.read_pickle(p)
    CACHE.mkdir(exist_ok=True)
    d = build()
    pd.to_pickle(d, p)
    return d


if __name__ == "__main__":
    d = get()
    for tag in ("spot", "perp"):
        c = d[f"{tag}_close"]
        info = pd.DataFrame({"ini": c.apply(lambda s: s.first_valid_index()), "fim": c.apply(lambda s: s.last_valid_index()),
                             "dias": c.notna().sum(),
                             "buracos": c.apply(lambda s: s.loc[s.first_valid_index(): s.last_valid_index()].isna().sum()),
                             "dias_incompl": (d[f"{tag}_nbars"] < 24).sum()})
        print(tag); print(info.to_string())
    print(d["funding"].describe().T[["count", "mean"]].assign(aa=lambda x: x["mean"] * 365).to_string())
