"""Etapa 1: roda TODAS as variantes somente na janela de descoberta (2020-2023)."""
import time
from pathlib import Path

import pandas as pd

import lib
import variants as V

OUT = Path(__file__).parent / "out"


def run_variant(v, span, delay=0, with_port=True):
    D, entry, score, ex, hold = V.signals(v)
    t = lib.gen_trades(D, entry, score, ex, hold, D.cols(v["uni"]), delay=delay)
    return lib.evaluate(D, t, span, with_port)


def main():
    OUT.mkdir(exist_ok=True)
    t0 = time.time()
    rows = []
    for v in V.grid():
        rows.append({"variante": V.name(v), **v, **run_variant(v, lib.DISC)})
    df = pd.DataFrame(rows)
    df.to_csv(OUT / "descoberta.csv", index=False)
    print(f"{len(df)} variantes na descoberta em {time.time()-t0:.0f}s")


if __name__ == "__main__":
    main()
