"""Variantes escolhidas SÓ com a descoberta (2020-2023) para ver a validação. Parâmetros fixos aqui."""
from __future__ import annotations

import numpy as np
import pandas as pd

import lib
from lib import common
from d3_momentum import mom_trades

ENTRY_LAST = 23

# nome -> parâmetros. tipo 'orb' (lib.orb_trades) ou 'mom' (d3_momentum.mom_trades)
CAND = {
    "R_ORB_original_US15_meio_1R": dict(tipo="orb", sess="us", or_bars=1, stop="mid", alvo=1.0, flat=26, trend=None, side="long"),
    "A_ORB_asia60_base_24h_MM50": dict(tipo="orb", sess="asia", or_bars=4, stop="low", alvo=None, flat=96, trend=50, side="long"),
    "B_ORB_us60_base_24h_MM50": dict(tipo="orb", sess="us", or_bars=4, stop="low", alvo=None, flat=96, trend=50, side="long"),
    "C_MOM_eu_6h>2%_6,5h": dict(tipo="mom", sess="eu", look=24, thr=0.02, hold=26),
    "E_ORB_short_us60_24h_abaixoMM50": dict(tipo="orb", sess="us", or_bars=4, stop="low", alvo=None, flat=96, trend=50, side="short"),
}


def trades(p: dict, end: str, start: str = "2020-01-01", delay: int = 0, rng: np.random.Generator | None = None,
           shuffle: str | None = None) -> pd.DataFrame:
    """Trades das 3 moedas. shuffle: None | 'todos' (dias aleatórios) | 'filtro' (dias aleatórios que passam no filtro de tendência)."""
    parts = []
    for sym in lib.SYMS_15M:
        df = lib.load_15m_cached(sym, end)
        if p["tipo"] == "orb":
            perp = p["side"] == "short"
            cost = common.side_cost(sym, perp=perp)
            opens = lib.session_opens(df.index, p["sess"])
            opens = opens[opens >= pd.Timestamp(start, tz="UTC")]
            bars = lib.Bars(df, opens, p["flat"])
            f = lib.trend_ok(df, bars.opens, p["trend"])
            if perp and p["trend"]:
                f = ~f
            kw = dict(or_bars=p["or_bars"], stop_mode=p["stop"], target_r=p["alvo"], flat_bars=p["flat"],
                      entry_last=ENTRY_LAST, cost_side=cost, side=p["side"])
            if shuffle is None:
                tr = lib.orb_trades(bars, delay=delay, filt=f, **kw)
            else:
                real = lib.orb_trades_t(bars, filt=f, **kw)            # barras de gatilho reais
                pool = np.flatnonzero(bars.complete & (f if shuffle == "filtro" else True))
                days = rng.choice(pool, size=min(len(real), len(pool)), replace=False)
                ft = np.full(len(bars.opens), ENTRY_LAST + 1)
                ft[days] = rng.permutation(real)[: len(days)]
                tr = lib.orb_trades(bars, force_t=ft, **kw)
        else:
            cost = common.side_cost(sym)
            if shuffle is None:
                tr = mom_trades(df, p["sess"], p["look"], p["hold"], p["thr"], cost, start=start, delay=delay)
            else:
                allt = mom_trades(df, p["sess"], p["look"], p["hold"], None, cost, start=start)
                n = int((allt["sig"] > p["thr"]).sum())
                tr = allt.iloc[np.sort(rng.choice(len(allt), size=n, replace=False))]
        parts.append(tr.assign(sym=sym))
    return lib.resize(pd.concat(parts, ignore_index=True), 1 / len(lib.SYMS_15M))
