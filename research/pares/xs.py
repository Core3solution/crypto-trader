"""H3 (reversão/momento cross-sectional) e H4 (líder-seguidor BTC -> altcoins)."""
from __future__ import annotations

import numpy as np
import pandas as pd

import lib
from lib import c

COINS = lib.PERP_COINS


def _engine(w_long: pd.DataFrame, w_short: pd.DataFrame, impl: str, delay: int = 1) -> dict:
    """w_long >= 0 e w_short <= 0 decididos no fechamento de t (NaN = manter); executa na abertura de t+delay."""
    p = lib.panel()
    idx = p["idx"]
    lperp = impl == "perp"
    P = pd.concat([p["perp_open" if lperp else "spot_open"][COINS], p["perp_open"][COINS]], axis=1)
    E = pd.concat([w_long[COINS], w_short[COINS]], axis=1).ffill().shift(delay).fillna(0.0)
    cost = np.array([c.side_cost(s, lperp) for s in COINS] + [c.side_cost(s, True) for s in COINS])
    zero = pd.DataFrame(0.0, idx, COINS)
    F = pd.concat([p["funding"][COINS] if lperp else zero, p["funding"][COINS]], axis=1)
    r = lib.simulate(P, E, cost, F)
    return {"net": (r["cur"] + r["prev"]).sum(1), "traded": r["traded"].sum(1), "tc": r["tc"].sum(1),
            "fund": r["fund"].sum(1), "gross": r["price"].sum(1)}


def xs_weights(look: int, hold: int, k: int, sign: int = -1, offset: int = 0) -> tuple[pd.DataFrame, pd.DataFrame]:
    """A cada `hold` horas (fechamento da barra), ordena as moedas pelo retorno das últimas `look` horas
    (fechamento spot). sign=-1 (reversão): compra as k piores, vende as k melhores; sign=+1: momento.
    50% do capital em cada lado, peso igual. Só entram moedas com perp e spot há pelo menos look+24h."""
    p = lib.panel()
    idx = p["idx"]
    cl = p["spot_close"][COINS]
    ret = np.log(cl / cl.shift(look))
    ok = cl.shift(look + 24).notna() & p["perp_close"][COINS].shift(look + 24).notna()
    ret = ret.where(ok)
    hrs = np.arange(len(idx))
    reb = (hrs % hold) == ((hold - 1 + offset) % hold)
    score = (sign * ret)[reb]
    n = score.notna().sum(axis=1)
    rk_hi = score.rank(axis=1, ascending=False)  # 1 = maior score -> comprar
    rk_lo = score.rank(axis=1, ascending=True)   # 1 = menor score -> vender
    valid = (n >= 3 * k).to_numpy()[:, None]
    wl = pd.DataFrame(np.where(valid & (rk_hi <= k), 0.5 / k, 0.0), score.index, COINS)
    ws = pd.DataFrame(np.where(valid & (rk_lo <= k), -0.5 / k, 0.0), score.index, COINS)
    return wl.reindex(idx), ws.reindex(idx)


def run_xs(look: int, hold: int, k: int, sign: int = -1, impl: str = "spot_perp", delay: int = 1,
           offset: int = 0, shuffle_seed: int | None = None) -> dict:
    wl, ws = xs_weights(look, hold, k, sign, offset)
    if shuffle_seed is not None:  # sorteia as moedas de cada cesta (mesma frequência e tamanho)
        rng = np.random.default_rng(shuffle_seed)
        a, b = wl.to_numpy().copy(), ws.to_numpy().copy()
        for i in np.flatnonzero(np.isfinite(a[:, 0]) & (a.sum(1) > 0)):
            perm = rng.permutation(np.flatnonzero((a[i] != 0) | (b[i] != 0) | np.isfinite(lib.panel()["perp_close"][COINS].to_numpy()[i])))
            a[i], b[i] = 0.0, 0.0
            a[i, perm[:k]], b[i, perm[k:2 * k]] = 0.5 / k, -0.5 / k
        wl, ws = pd.DataFrame(a, wl.index, COINS), pd.DataFrame(b, ws.index, COINS)
    return _engine(wl, ws, impl, delay)


def row(name: str, res: dict, span) -> dict:
    idx = lib.panel()["idx"]
    r = {"variante": name}
    r.update(lib.summarize(res["net"], res["traded"], res["tc"], res["fund"], idx, span))
    g = c.window(pd.Series(res["gross"], idx), span)
    r["bruto_ano"] = float(g.sum() / (len(g) / 8760))
    return r


COLS = ["variante", "sharpe", "cagr", "maxdd", "giro_ano", "bruto_ano", "custo_ano", "funding_ano", "anos_pos", "por_ano"]

XS_GRID = [(look, hold, k) for look, hold in ((4, 4), (24, 4), (24, 24), (72, 24), (168, 24), (168, 168), (720, 168))
           for k in (3, 5)]

if __name__ == "__main__":
    rows = []
    for look, hold, k in XS_GRID:
        for sign, nm in ((-1, "rev"), (1, "mom")):
            for impl in ("spot_perp", "perp"):
                res = run_xs(look, hold, k, sign, impl)
                rows.append(row(f"xs-{nm} L={look}h H={hold}h k={k} {impl}", res, c.DISCOVERY))
    print(lib.fmt(rows, COLS))


# ---------------------------------------------------------------- H4: líder-seguidor
LL_ALTS = ["ETHUSDT", "BNBUSDT", "XRPUSDT", "ADAUSDT", "LINKUSDT", "LTCUSDT", "BCHUSDT", "SOLUSDT"]  # a priori


def leadlag_stats(span) -> pd.DataFrame:
    """Previsibilidade bruta: retorno do BTC na barra t (fechamento/abertura do perp) contra o retorno da
    altcoin de abertura(t+1) a abertura(t+2) (o que dá para capturar), total e relativo ao BTC. direction=-1 em run_leadlag opera o contrário."""
    p = lib.panel()
    po, pc = p["perp_open"], p["perp_close"]
    sig = c.window(pc["BTCUSDT"] / po["BTCUSDT"] - 1, span)
    fwd = c.window(po.shift(-2) / po.shift(-1) - 1, span)
    rows = []
    for s in COINS:
        y = fwd[s]
        rel = y - fwd["BTCUSDT"]
        m = sig.notna() & y.notna()
        r = {"moeda": s[:-4], "corr_prox": np.corrcoef(sig[m], y[m])[0, 1], "corr_rel": np.corrcoef(sig[m], rel[m])[0, 1]}
        for thr in (0.005, 0.01, 0.02):
            hit = m & (sig.abs() >= thr)
            r[f"n>{thr:.1%}"] = int(hit.sum())
            r[f"bps>{thr:.1%}"] = float((np.sign(sig[hit]) * y[hit]).mean() * 1e4)
            r[f"rel_bps>{thr:.1%}"] = float((np.sign(sig[hit]) * rel[hit]).mean() * 1e4)
        rows.append(r)
    return pd.DataFrame(rows)


def run_leadlag(thr: float, hold: int, hedge: bool = True, delay: int = 1, direction: int = 1) -> dict:
    """Se |retorno do BTC na barra t| >= thr: posição na direção do BTC em cesta igual de 8 altcoins (perp),
    com BTC perp na ponta oposta (hedge); mantém `hold` horas (sinal novo renova o prazo)."""
    p = lib.panel()
    idx = p["idx"]
    sig = p["perp_close"]["BTCUSDT"] / p["perp_open"]["BTCUSDT"] - 1
    d = pd.Series(np.where(sig.abs() >= thr, direction * np.sign(sig), np.nan), idx)
    if hold > 1:
        d = d.ffill(limit=hold - 1)
    d = d.fillna(0.0)
    w = pd.DataFrame(0.0, idx, COINS)
    avail = p["perp_close"][LL_ALTS].notna()
    for s in LL_ALTS:
        w[s] = d * 0.5 / len(LL_ALTS) * avail[s]
    if hedge:
        w["BTCUSDT"] = -d * 0.5
    return _engine(w.clip(lower=0), w.clip(upper=0), "perp", delay)
