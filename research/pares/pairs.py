"""H1 (reversão do spread) e H2 (tendência do spread) em pares, spot comprado + perp vendido."""
from __future__ import annotations

import numpy as np
import pandas as pd

import lib
from lib import c

# Universo fixado ANTES de olhar resultados: os 8 pares cruzados citados na tarefa (regra igual para todos).
PAIRS = [("ETHUSDT", "BTCUSDT"), ("LTCUSDT", "BTCUSDT"), ("BNBUSDT", "BTCUSDT"), ("XRPUSDT", "BTCUSDT"),
         ("ADAUSDT", "BTCUSDT"), ("LINKUSDT", "BTCUSDT"), ("SOLUSDT", "BTCUSDT"), ("SOLUSDT", "ETHUSDT")]
# Pares extras (robustez fora da carteira; "parentes" definidos a priori).
EXTRA = [("BCHUSDT", "BTCUSDT"), ("BCHUSDT", "LTCUSDT"), ("ETCUSDT", "ETHUSDT"), ("XLMUSDT", "XRPUSDT"),
         ("ATOMUSDT", "DOTUSDT"), ("AVAXUSDT", "SOLUSDT"), ("NEARUSDT", "SOLUSDT"), ("UNIUSDT", "LINKUSDT")]


def log_ratio(a: str, b: str) -> pd.Series:
    p = lib.panel()
    ok = p["perp_close"][a].notna() & p["perp_close"][b].notna()  # só opera quando os dois perps existem
    return np.log(p["spot_close"][a] / p["spot_close"][b]).where(ok)


def zscore(s: pd.Series, w: int) -> pd.Series:
    m = s.rolling(w, min_periods=w).mean()
    sd = s.rolling(w, min_periods=w).std()
    return (s - m) / sd


def state_reversion(z: np.ndarray, k: float, max_hold: int, z_stop: float = np.inf) -> np.ndarray:
    """+1 = comprado na razão (z <= -k), -1 = vendido (z >= k). Sai em z cruzando 0, por tempo ou stop.
    Depois de sair por tempo/stop só rearma quando |z| < k."""
    pos = np.zeros(len(z))
    cur, held, armed = 0, 0, True
    for i in range(len(z)):
        zi = z[i]
        if zi != zi:
            cur, held = 0, 0
            continue
        if cur != 0:
            held += 1
            if (cur > 0 and zi >= 0) or (cur < 0 and zi <= 0):
                cur = 0
            elif held >= max_hold or abs(zi) >= z_stop:
                cur, armed = 0, False
        if cur == 0:
            if not armed and abs(zi) < k:
                armed = True
            if armed and abs(zi) < z_stop:
                if zi <= -k:
                    cur, held = 1, 0
                elif zi >= k:
                    cur, held = -1, 0
        pos[i] = cur
    return pos


def state_breakout(s: pd.Series, n_in: int, n_out: int) -> np.ndarray:
    """Donchian no log da razão: compra se fecha acima da máxima das n_in barras anteriores; sai se fecha
    abaixo da mínima das n_out anteriores (simétrico para venda)."""
    hi = s.rolling(n_in, min_periods=n_in).max().shift(1).to_numpy()
    lo = s.rolling(n_in, min_periods=n_in).min().shift(1).to_numpy()
    xhi = s.rolling(n_out, min_periods=n_out).max().shift(1).to_numpy()
    xlo = s.rolling(n_out, min_periods=n_out).min().shift(1).to_numpy()
    v = s.to_numpy()
    pos = np.zeros(len(v))
    cur = 0
    for i in range(len(v)):
        x = v[i]
        if x != x or hi[i] != hi[i]:
            cur = 0
            continue
        if cur > 0 and x < xlo[i]:
            cur = 0
        elif cur < 0 and x > xhi[i]:
            cur = 0
        if cur == 0:
            if x > hi[i]:
                cur = 1
            elif x < lo[i]:
                cur = -1
        pos[i] = cur
    return pos


def run_pair(a: str, b: str, pos: np.ndarray, delay: int = 1, impl: str = "spot_perp") -> dict:
    """Simula um par com 50% do capital em cada perna. pos[t] decidido no fechamento de t.
    Devolve resultado horário líquido (fração do capital do par), giro, custos, funding e trades."""
    p = lib.panel()
    idx = p["idx"]
    e = pd.Series(pos, idx).shift(delay).fillna(0.0)
    lp, sp = (e > 0) * 0.5, (e < 0) * 0.5
    long_px = p["spot_open"] if impl == "spot_perp" else p["perp_open"]
    lperp = impl != "spot_perp"
    P = pd.concat([long_px[a], p["perp_open"][b], long_px[b], p["perp_open"][a]], axis=1)
    E = pd.concat([lp, -lp, sp, -sp], axis=1)
    cost = np.array([c.side_cost(a, lperp), c.side_cost(b, True), c.side_cost(b, lperp), c.side_cost(a, True)])
    zero = pd.Series(0.0, idx)
    F = pd.concat([p["funding"][a] if lperp else zero, p["funding"][b],
                   p["funding"][b] if lperp else zero, p["funding"][a]], axis=1)
    r = lib.simulate(P, E, cost, F)
    cur, prev = r["cur"].sum(1), r["prev"].sum(1)
    ev = e.to_numpy()
    tid = (np.cumsum(np.r_[ev[0] != 0, (ev[1:] != ev[:-1]) & (ev[1:] != 0)]) * (ev != 0)).astype(int)
    tid_prev = np.r_[0, tid[:-1]]
    n = int(tid.max()) + 1
    tr = np.bincount(tid.astype(int), cur, n) + np.bincount(tid_prev.astype(int), prev, n)
    last = pd.Series(np.arange(len(tid)), index=tid).groupby(level=0).max()
    trades = pd.Series(tr[1:], index=idx[np.minimum(last.reindex(range(1, n)).to_numpy().astype(int) + 1, len(idx) - 1)])
    net = cur + prev
    cs = np.cumsum(net)
    start = np.r_[ev[0] != 0, (ev[1:] != ev[:-1]) & (ev[1:] != 0)]
    base = pd.Series(np.where(start, cs - net, np.nan)).ffill().fillna(0.0).to_numpy()
    unreal = np.where(ev != 0, cs - base, 0.0)  # resultado acumulado do trade aberto
    return {"net": net, "unreal": unreal, "traded": r["traded"].sum(1), "tc": r["tc"].sum(1), "fund": r["fund"].sum(1),
            "gross": r["price"].sum(1), "trades": trades, "exposure": (ev != 0)}


def portfolio(results: list[dict]) -> dict:
    """Carteira com peso igual: cada par recebe 1/N do capital (pernas de 1/(2N))."""
    n = len(results)
    out = {k: sum(r[k] for r in results) / n for k in ("net", "unreal", "traded", "tc", "fund", "gross")}
    out["trades"] = pd.concat([r["trades"] for r in results]).sort_index()  # retorno sobre o capital do par
    out["exposure"] = sum(r["exposure"] for r in results) / n
    return out


def half_life(s: pd.Series) -> tuple[float, float]:
    """AR(1) diário no log da razão: meia-vida (dias) e estatística t do coeficiente (tipo Dickey-Fuller)."""
    d = s.resample("1D").last().dropna()
    y, x = d.diff().dropna().to_numpy(), d.shift(1).dropna().to_numpy()
    X = np.c_[np.ones(len(x)), x]
    beta, *_ = np.linalg.lstsq(X, y, rcond=None)
    res = y - X @ beta
    se = np.sqrt(res.var(ddof=2) * np.linalg.inv(X.T @ X)[1, 1])
    hl = -np.log(2) / np.log1p(beta[1]) if -1 < beta[1] < 0 else np.inf
    return float(hl), float(beta[1] / se)
