"""Hipótese 1 (DESCOBERTA 2020-2023): ORB por sessão em BTC/ETH/SOL 15m. Não carrega 2024+."""
from __future__ import annotations

import itertools

import numpy as np
import pandas as pd

import lib
from lib import common

START = "2020-01-01"
OR_BARS = [1, 2, 4]                 # 15, 30, 60 min
STOPS = ["mid", "low"]
TARGETS = [1.0, 1.5, 2.0, None]
FLATS = [26, 48, 96]                # 6,5h (pregão dos EUA), 12h, 24h depois da abertura
TRENDS = [None, 20, 50]
SESS = ["utc00", "asia", "eu", "us", "us7"]
ENTRY_LAST = 23                     # último gatilho até 6h depois da abertura (como o no_entries_after)


def grid(side: str, end: str = lib.DISC_END, start: str = START) -> tuple[pd.DataFrame, dict]:
    rows, keep = [], {}
    perp = side == "short"
    for sym in lib.SYMS_15M:
        df = lib.load_15m(sym, end)
        cost = common.side_cost(sym, perp=perp)
        for sess in SESS:
            opens = lib.session_opens(df.index, sess)
            opens = opens[opens >= pd.Timestamp(start, tz="UTC")]
            bars = lib.Bars(df, opens, max(FLATS))
            for trend in TRENDS:
                f = lib.trend_ok(df, bars.opens, trend)
                if perp and trend:
                    f = ~f & lib.trend_ok(df, bars.opens, None)  # short só abaixo da média
                for ob, stop, tgt, flat in itertools.product(OR_BARS, STOPS, TARGETS, FLATS):
                    tr = lib.orb_trades(bars, ob, stop, tgt, flat, ENTRY_LAST, cost, side=side, filt=f)
                    key = (sess, ob, stop, tgt if tgt else 0.0, flat, trend or 0)
                    keep.setdefault(key, []).append(tr.assign(sym=sym))
    for key, parts in keep.items():
        tr = lib.resize(pd.concat(parts, ignore_index=True), 1 / len(lib.SYMS_15M))
        s = lib.summarize(tr)
        y = tr["open_ts"].dt.year
        row = dict(zip(["sess", "or_bars", "stop", "alvo_r", "flat", "trend"], key)) | s
        row["liq_2020_21"] = tr.loc[y <= 2021, "net"].mean()
        row["liq_2022_23"] = tr.loc[y >= 2022, "net"].mean()
        for sym in lib.SYMS_15M:
            row[f"liq_{sym[:3]}"] = tr.loc[tr["sym"] == sym, "net"].mean()
        for yy in sorted(y.unique()):
            row[f"liq_{yy}"] = tr.loc[y == yy, "net"].mean()
        rows.append(row)
    return pd.DataFrame(rows), keep


def main() -> None:
    pd.set_option("display.width", 250, "display.max_columns", 40, "display.float_format", "{:.4f}".format)
    for side in ("long", "short"):
        res, _ = grid(side)
        res.to_csv(lib.OUT / f"d1_orb_{side}_descoberta.csv", index=False)
        print(f"\n=== ORB {side}: {len(res)} variantes (3 moedas agrupadas), descoberta 2020-2023 ===")
        print("variantes com líquido médio > 0:", int((res["liq_med"] > 0).sum()),
              "| com PF>=1.3:", int((res["pf"] >= 1.3).sum()),
              "| positivas nas duas metades:", int(((res["liq_2020_21"] > 0) & (res["liq_2022_23"] > 0)).sum()))
        print("bruto médio > 0:", int((res["bruto_med"] > 0).sum()), "| mediana do bruto:", f"{res['bruto_med'].median():.5f}",
              "| mediana do líquido:", f"{res['liq_med'].median():.5f}")
        cols = ["sess", "or_bars", "stop", "alvo_r", "flat", "trend", "trades", "acerto", "pf", "bruto_med", "liq_med",
                "t", "sharpe", "max_dd", "liq_2020_21", "liq_2022_23", "liq_BTC", "liq_ETH", "liq_SOL"]
        print(res.sort_values("liq_med", ascending=False)[cols].head(25).to_string(index=False))
        print("\nMédia do líquido por dimensão:")
        for c in ["sess", "or_bars", "stop", "alvo_r", "flat", "trend"]:
            print(res.groupby(c)[["bruto_med", "liq_med", "pf"]].mean().round(5).T.to_string())


if __name__ == "__main__":
    main()
