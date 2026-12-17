"""Hipótese 3 (DESCOBERTA 2020-2023): momentum intradiário. Não carrega 2024+.

Sinal: retorno acumulado até a abertura da sessão (medido no fechamento da última barra antes dela).
Entrada na abertura da barra da sessão; saída por tempo (abertura da barra h horas depois).
"""
from __future__ import annotations

import itertools

import numpy as np
import pandas as pd

import lib
from lib import common

START, MID = "2020-01-01", "2022-01-01"
LOOKS = {"desde_00utc": None, "6h": 24, "12h": 48, "24h": 96}
HOLDS = {"6,5h": 26, "12h": 48, "24h": 96}
THRS = [None, 0.0, 0.005, 0.01, 0.02]     # None = base (compra todo dia)
SESS = ["us", "us7", "eu", "utc00"]


def mom_trades(df: pd.DataFrame, sess: str, look: str | int, hold: int, thr: float | None, cost: float,
               start: str = START, delay: int = 0, short: bool = False, trend: int | None = None) -> pd.DataFrame:
    opens = lib.session_opens(df.index, sess)
    opens = opens[opens >= pd.Timestamp(start, tz="UTC")]
    pos = df.index.get_indexer(opens)
    ok = (pos > 100) & (pos + hold + delay < len(df))
    opens, pos = opens[ok], pos[ok]
    o, c = df["open"].to_numpy(), df["close"].to_numpy()
    last_close = c[pos - 1]                       # barra fechada na hora da abertura da sessão
    nlook = look if isinstance(look, int) else LOOKS[look]
    if nlook is None:
        ref_pos = df.index.get_indexer(opens.normalize())
        same = ref_pos == pos                     # sessão 00h: usa as 24h anteriores
        ref = np.where(same, o[pos - 96], o[ref_pos])
    else:
        ref = o[pos - nlook]
    sig = last_close / ref - 1
    entry, exit_ = o[pos + delay], o[pos + delay + hold]
    sel = ~np.isnan(sig) & ~np.isnan(entry) & ~np.isnan(exit_)
    if thr is not None:
        sel &= (sig < -thr) if short else (sig > thr)
    sel &= lib.trend_ok(df, opens, trend)
    sgn = -1.0 if short else 1.0
    gross = sgn * (exit_ / entry - 1)
    net = (exit_ * (1 - cost) / (entry * (1 + cost)) - 1) if not short else (1 - exit_ * (1 + cost) / (entry * (1 - cost)))
    tr = pd.DataFrame({"open_ts": opens, "exit_ts": opens + pd.to_timedelta((delay + hold) * 15, unit="min"),
                       "sig": sig, "gross": gross, "net": net, "size": 1.0, "pnl": net})
    tr["riskf"] = np.nan
    tr["r_net"] = np.nan
    return tr[sel].reset_index(drop=True)


def grid(end: str = lib.DISC_END) -> pd.DataFrame:
    rows = []
    data = {s: lib.load_15m(s, end) for s in lib.SYMS_15M}
    for sess, look, (hname, hold), thr in itertools.product(SESS, LOOKS, HOLDS.items(), THRS):
        parts = [mom_trades(df, sess, look, hold, thr, common.side_cost(s)).assign(sym=s) for s, df in data.items()]
        tr = pd.concat(parts, ignore_index=True)
        if len(tr) == 0:
            continue
        y = tr["open_ts"].dt.year
        st = common.trade_stats(tr["net"])
        row = {"sess": sess, "look": look, "hold": hname, "thr": -1 if thr is None else thr, "trades": st["trades"],
               "acerto": st["win_rate"], "pf": st["profit_factor"], "bruto_med": tr["gross"].mean(), "liq_med": st["avg"],
               "t": st["t_stat"], "liq_2020_21": tr.loc[y <= 2021, "net"].mean(), "liq_2022_23": tr.loc[y >= 2022, "net"].mean()}
        for sy in lib.SYMS_15M:
            row[f"liq_{sy[:3]}"] = tr.loc[tr.sym == sy, "net"].mean()
        for yy in sorted(y.unique()):
            row[f"liq_{yy}"] = tr.loc[y == yy, "net"].mean()
        rows.append(row)
    res = pd.DataFrame(rows)
    base = res[res.thr == -1].set_index(["sess", "look", "hold"])["bruto_med"]
    res["bruto_base"] = [base[(a, b, c)] for a, b, c in zip(res.sess, res.look, res.hold)]
    res["excesso"] = res["bruto_med"] - res["bruto_base"]
    return res


def main() -> None:
    pd.set_option("display.width", 250, "display.max_columns", 40, "display.float_format", "{:.4f}".format)
    res = grid()
    res.to_csv(lib.OUT / "d3_momentum_descoberta.csv", index=False)
    sel = res[res.thr >= 0]
    print(f"=== Momentum intradiário: {len(sel)} variantes com limiar (+{len(res) - len(sel)} bases), descoberta ===")
    print("líquido > 0:", int((sel.liq_med > 0).sum()), "| PF>=1.3:", int((sel.pf >= 1.3).sum()),
          "| positivas nas duas metades:", int(((sel.liq_2020_21 > 0) & (sel.liq_2022_23 > 0)).sum()),
          "| positivas nos 4 anos:", int((sel[[f"liq_{y}" for y in range(2020, 2024)]] > 0).all(axis=1).sum()))
    cols = ["sess", "look", "hold", "thr", "trades", "acerto", "pf", "bruto_med", "liq_med", "t", "excesso",
            "liq_2020", "liq_2021", "liq_2022", "liq_2023", "liq_BTC", "liq_ETH", "liq_SOL"]
    print(sel.sort_values("liq_med", ascending=False)[cols].head(20).to_string(index=False))
    print("\nBases (comprar todo dia na abertura da sessão):")
    print(res[(res.thr == -1) & (res.look == "24h")][cols].to_string(index=False))
    print("\nMédia do líquido por dimensão (variantes com limiar):")
    for c in ["sess", "look", "hold", "thr"]:
        print(sel.groupby(c)[["bruto_med", "liq_med", "excesso", "pf"]].mean().round(5).T.to_string())

    # Correlação sinal x retorno seguinte (sem limiar), por metade
    print("\nCorrelação de postos (Spearman) entre o retorno até a abertura dos EUA e o retorno seguinte:")
    data = {s: lib.load_15m(s, lib.DISC_END) for s in lib.SYMS_15M}
    for look, (hname, hold) in itertools.product(LOOKS, HOLDS.items()):
        out = []
        for s, df in data.items():
            tr = mom_trades(df, "us", look, hold, None, 0.0)
            a, b = tr[tr.open_ts < MID], tr[tr.open_ts >= MID]
            out.append(f"{s[:3]} {a.sig.rank().corr(a.gross.rank()):+.3f}/{b.sig.rank().corr(b.gross.rank()):+.3f}")
        print(f"  look {look:11s} hold {hname:5s}  (2020-21/2022-23)  " + "  ".join(out))

    # Primeira meia hora do pregão dos EUA prevê a última? (Gao et al.) Só bruto: 30 min não paga 0,30%.
    print("\nPrimeira meia hora (09:30-10:00 NY) x última meia hora (15:30-16:00 NY), dias úteis:")
    for s, df in data.items():
        opens = lib.session_opens(df.index, "us")
        opens = opens[opens >= pd.Timestamp(START, tz="UTC")]
        b = lib.Bars(df, opens, 26)
        first = b.C[:, 1] / b.O[:, 0] - 1
        last = b.O[:, 26] / b.O[:, 24] - 1
        m = b.complete
        up = m & (first > 0)
        print(f"  {s}: corr {np.corrcoef(first[m], last[m])[0, 1]:+.3f} | última meia hora média quando a primeira subiu "
              f"{last[up].mean()*100:+.4f}% (n={up.sum()}), quando caiu {last[m & (first <= 0)].mean()*100:+.4f}%  (custo 0,30%)")


if __name__ == "__main__":
    main()
