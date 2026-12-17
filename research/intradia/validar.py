"""VALIDAÇÃO 2024-2025: roda UMA vez só as variantes fixadas em candidatas.py (5 variantes viram a validação)."""
from __future__ import annotations

import numpy as np
import pandas as pd

import lib
from lib import common
from candidatas import CAND, trades

V0 = "2024-01-01"


def stats(tr: pd.DataFrame, start: str, end: str) -> dict:
    s = lib.summarize(tr)
    s.update(lib.curve_stats(tr, start, end))
    daily = tr.groupby(tr.open_ts.dt.normalize())["net"].mean()
    s["dias"] = len(daily)
    s["t_dia"] = daily.mean() / (daily.std(ddof=1) / np.sqrt(len(daily)))
    return s


def main() -> None:
    pd.set_option("display.width", 250, "display.max_columns", 40, "display.float_format", "{:.4f}".format)
    rng = np.random.default_rng(19)
    rows, years = [], []
    for name, p in CAND.items():
        d = trades(p, lib.DISC_END)
        v = trades(p, lib.VAL_END, start=V0)
        v1 = trades(p, lib.VAL_END, start=V0, delay=1)
        sims = np.array([trades(p, lib.VAL_END, start=V0, rng=rng, shuffle="todos")["net"].mean() for _ in range(300)])
        for tag, tr, a, b in (("descoberta", d, "2020-01-01", "2023-12-31"), ("validacao", v, V0, "2025-12-31")):
            s = stats(tr, a, b)
            rows.append({"variante": name, "janela": tag, **{k: s[k] for k in
                         ["trades", "dias", "acerto", "pf", "bruto_med", "liq_med", "t", "t_dia", "ret_total", "sharpe", "max_dd"]}})
        rows[-1]["liq_atraso1"] = v1["net"].mean()
        rows[-1]["p_embaralhado"] = float((sims >= v["net"].mean()).mean())
        for tr in (d, v):
            for y, g in tr.groupby(tr.open_ts.dt.year):
                pf = common.trade_stats(g["net"])["profit_factor"]
                cur = lib.daily_curve(g, f"{y}-01-01", f"{y}-12-31")
                years.append({"variante": name, "ano": int(y), "trades": len(g), "acerto": (g.net > 0).mean(), "pf": pf,
                              "bruto_med": g.gross.mean(), "liq_med": g.net.mean(), "ret_curva": (1 + cur).prod() - 1})
        for sy in lib.SYMS_15M:
            g = v[v.sym == sy]
            print(f"{name:34s} validação {sy[:3]}: n={len(g):4d} liq={g.net.mean()*100:+.3f}% PF={common.trade_stats(g.net)['profit_factor']:.2f}")
    res, yr = pd.DataFrame(rows), pd.DataFrame(years)
    res.to_csv(lib.OUT / "validacao_resumo.csv", index=False)
    yr.to_csv(lib.OUT / "validacao_por_ano.csv", index=False)
    print("\n=== Descoberta x validação (retornos por trade sobre o valor da posição; curva: 1% de risco, posição <= 1/3 do capital) ===")
    print(res.to_string(index=False))
    print("\n=== Por ano ===")
    print(yr.to_string(index=False))
    btc = common.load("BTCUSDT", "1h")["close"].resample("1D").last().pct_change()
    for a, b in (common.DISCOVERY, common.VALIDATION):
        es = common.equity_stats(btc.loc[a:b])
        print(f"comprar e segurar BTC {a[:4]}-{b[:4]}: ret {es['total_return']*100:+.0f}%  sharpe {es['sharpe']:.2f}  dd {es['max_drawdown']*100:.0f}%"
              f" | por ano: " + "  ".join(f"{y}: {r*100:+.0f}%" for y, r in common.by_year(btc.loc[a:b]).items()))
    print("caixa: 0%")


if __name__ == "__main__":
    main()
