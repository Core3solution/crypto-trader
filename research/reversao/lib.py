"""Frente 'reversao': reversão à média comprada em spot. Motor vetorizado comum.

Convenções:
- Matrizes [T x S] num índice de tempo comum por timeframe (NaN onde a moeda não existia).
- Sinal na barra fechada i; entrada na abertura de i+1; saída na abertura da barra seguinte
  ao sinal de saída, ou na abertura da barra i+1+N (saída por tempo), o que vier primeiro.
- Retorno líquido por trade = saída*(1-c) / (entrada*(1+c)) - 1, c = common.side_cost.
"""
from __future__ import annotations

import sys
from functools import lru_cache
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import common  # noqa: E402

MAJ5 = ["BTCUSDT", "ETHUSDT", "SOLUSDT", "BNBUSDT", "XRPUSDT"]
MEMES = ["DOGEUSDT", "SHIBUSDT", "PEPEUSDT"]
ALL = [s for s in common.available("1h") if s.endswith("USDT")]
MAJ20 = [s for s in ALL if s not in MEMES]
UNIVERSES = {"maj5": MAJ5, "maj20": MAJ20, "memes": MEMES}
BARS_PER_DAY = {"1h": 24, "4h": 6, "1D": 1}
DISC, VAL = common.DISCOVERY, common.VALIDATION


class Data:
    def __init__(self, tf: str):
        self.tf = tf
        frames = {}
        for s in ALL:
            df = common.load(s, "1h")
            frames[s] = df if tf == "1h" else common.resample(df, tf)
        idx = pd.date_range("2019-01-01", "2025-12-31 23:00", freq=tf.replace("1D", "1D"), tz="UTC")
        self.idx, self.syms = idx, ALL
        g = lambda col: pd.DataFrame({s: frames[s][col].reindex(idx) for s in ALL})
        self.O, self.H, self.L, self.C, self.V = g("open"), g("high"), g("low"), g("close"), g("quote_volume")
        self.cost = np.array([common.side_cost(s) for s in ALL])
        # regime BTC: fechamento diário acima da média de 200 dias, conhecido só após o fechamento do dia
        d = common.resample(common.load("BTCUSDT", "1h"), "1D")["close"]
        reg = (d > d.rolling(200).mean())
        reg.index = reg.index + pd.Timedelta(days=1)            # disponível no fechamento do dia
        close_time = idx + pd.Timedelta(tf.replace("1D", "24h"))
        self.btc_up = reg.reindex(close_time, method="ffill").fillna(False).to_numpy(bool)
        self.year = idx.year.to_numpy()
        self._Cf = self.C.ffill().to_numpy()
        self._Oa = self.O.to_numpy()

    def cols(self, universe: str) -> list[int]:
        return [self.syms.index(s) for s in UNIVERSES[universe]]


@lru_cache(maxsize=None)
def data(tf: str) -> Data:
    return Data(tf)


def rsi(C: pd.DataFrame, n: int) -> pd.DataFrame:
    """RSI de Wilder."""
    d = C.diff()
    up = d.clip(lower=0).ewm(alpha=1 / n, adjust=False, min_periods=n).mean()
    dn = (-d.clip(upper=0)).ewm(alpha=1 / n, adjust=False, min_periods=n).mean()
    return 100 - 100 / (1 + up / dn.replace(0, np.nan))


def gen_trades(D: Data, entry: np.ndarray, score: np.ndarray, exit_sig: np.ndarray | None,
               max_hold: int, cols: list[int], delay: int = 0) -> pd.DataFrame:
    """entry/exit_sig/score: [T x S]. Uma posição por moeda. delay: atraso extra do sinal em barras."""
    T = entry.shape[0]
    O = D._Oa
    out = []
    ar = np.arange(T)
    for j in cols:
        sig = np.flatnonzero(entry[:, j]) + delay
        sig = sig[sig < T - 2]
        if sig.size == 0:
            continue
        if exit_sig is not None:
            a = np.where(exit_sig[:, j], ar, T + 10)
            nxt = np.minimum.accumulate(a[::-1])[::-1]
        o = O[:, j]
        c = D.cost[j]
        free = 0
        for i in sig:
            if i < free:
                continue
            e = i + 1
            if np.isnan(o[e]):
                continue
            x = e + max_hold
            if exit_sig is not None:
                x = min(x, nxt[e] + 1)
            if x > T - 1:
                continue
            while x < T - 1 and np.isnan(o[x]):
                x += 1
            if np.isnan(o[x]):
                continue
            ret = o[x] * (1 - c) / (o[e] * (1 + c)) - 1
            out.append((j, e, x, ret, score[i - delay, j]))
            free = x
    t = pd.DataFrame(out, columns=["s", "e", "x", "ret", "score"])
    t["entry"] = D.idx[t["e"].to_numpy()] if len(t) else pd.NaT
    return t


def portfolio(D: Data, t: pd.DataFrame, max_pos: int = 3, w: float = 0.30):
    """Até max_pos posições de w do capital (capital fixo). Prioridade: menor score. Retorna (retornos diários, trades aceitos)."""
    T = len(D.idx)
    pnl = np.zeros(T)
    t = t.sort_values(["e", "score"])
    open_x: list[int] = []
    acc = []
    Cf, O = D._Cf, D._Oa
    for k, (j, e, x) in enumerate(zip(t["s"].to_numpy(), t["e"].to_numpy(), t["x"].to_numpy())):
        open_x = [v for v in open_x if v > e]
        if len(open_x) >= max_pos:
            continue
        open_x.append(x)
        acc.append(k)
        c = D.cost[j]
        units = w / (O[e, j] * (1 + c))
        path = Cf[e:x, j]
        pnl[e] += units * path[0] - w
        if x - e > 1:
            pnl[e + 1:x] += units * np.diff(path)
        pnl[x] += units * (O[x, j] * (1 - c) - path[-1])
    daily = pd.Series(pnl, index=D.idx).resample("1D").sum()
    return daily, t.iloc[acc]


def evaluate(D: Data, t: pd.DataFrame, span: tuple[str, str], with_port: bool = True) -> dict:
    lo, hi = pd.Timestamp(span[0], tz="UTC"), pd.Timestamp(span[1], tz="UTC") + pd.Timedelta(days=1)
    tt = t[(t["entry"] >= lo) & (t["entry"] < hi)]
    st = common.trade_stats(tt["ret"])
    r = {"n": st.get("trades", 0), "win": st.get("win_rate", np.nan), "avg%": 100 * st.get("avg", np.nan),
         "pf": st.get("profit_factor", np.nan), "t": st.get("t_stat", np.nan)}
    if len(tt):
        yr = tt.groupby(tt["entry"].dt.year)["ret"].agg(["size", "mean"])
        for y, row in yr.iterrows():
            r[f"n{y}"] = int(row["size"]); r[f"avg{y}%"] = 100 * row["mean"]
    if with_port and len(tt):
        daily, acc = portfolio(D, tt)
        daily = daily.loc[span[0]:span[1]]
        es = common.equity_stats(daily)
        ps = common.trade_stats(acc["ret"])
        r.update({"p_n": ps["trades"], "p_avg%": 100 * ps["avg"], "p_pf": ps["profit_factor"],
                  "p_ret%": 100 * es["total_return"], "p_sharpe": es["sharpe"], "p_dd%": 100 * es["max_drawdown"]})
        for y, v in common.by_year(daily).items():
            r[f"p{y}%"] = 100 * v
        # dependência de poucos eventos: fração do lucro total nos 5% melhores trades e resultado sem o melhor mês
        m = acc.groupby(acc["entry"].dt.strftime("%Y-%m"))["ret"].sum()
        r["p_sem_melhor_mes"] = float(acc["ret"].sum() - m.max()) * 0.30 * 100
    return r
