"""Etapa 2: roda SOMENTE as variantes pré-escolhidas (sanidade.SELECIONADAS) na validação 2024-2025."""
from pathlib import Path

import pandas as pd

import lib
from sanidade import SELECIONADAS, trades

OUT = Path(__file__).parent / "out"


def benchmark(span):
    d = lib.common.resample(lib.common.load("BTCUSDT", "1h"), "1D")["close"].pct_change()
    d = d.loc[span[0]:span[1]]
    es = lib.common.equity_stats(d)
    r = {"p_ret%": 100 * es["total_return"], "p_sharpe": es["sharpe"], "p_dd%": 100 * es["max_drawdown"]}
    for y, v in lib.common.by_year(d).items():
        r[f"p{y}%"] = 100 * v
    return r


def main(sel=SELECIONADAS, tag="validacao"):
    rows = []
    for nome, v in sel.items():
        for jan, span in [("descoberta", lib.DISC), ("validacao", lib.VAL)]:
            D, t = trades(v, span=span)
            rows.append({"variante": nome, "janela": jan, **lib.evaluate(D, t, span)})
    for jan, span in [("descoberta", lib.DISC), ("validacao", lib.VAL)]:
        rows.append({"variante": "BTC comprar e segurar", "janela": jan, **benchmark(span)})
    df = pd.DataFrame(rows)
    df.to_csv(OUT / f"{tag}.csv", index=False)
    cols = ["variante", "janela", "n", "win", "avg%", "pf", "t", "p_n", "p_avg%", "p_pf", "p_ret%", "p_sharpe", "p_dd%", "p_sem_melhor_mes"] + \
        [c for y in range(2020, 2026) for c in (f"n{y}", f"avg{y}%", f"p{y}%") if c in df]
    with pd.option_context("display.width", 300, "display.max_columns", 60):
        print(df[cols].round(2).to_string(index=False))


if __name__ == "__main__":
    main()
