"""Carry de funding neutro (spot comprado + perp vendido 1x): dados e motor de simulação.

Convenções:
- "Dia" d = da abertura da barra 01:00 UTC do dia d até a abertura da barra 01:00 do dia d+1.
- Decisão usa funding publicado até 00:00 UTC (inclusive); execução na abertura da barra 01:00.
- Funding recebido no dia d = prints com carimbo em (01:00 d, 01:00 d+1], valor = qty * P_abertura_da_hora * taxa.
"""
from __future__ import annotations
import sys
from pathlib import Path
import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import common as c  # noqa: E402

SYMS = c.available("funding")
EXEC_HOUR = 1


def build_panel() -> dict:
    hours = pd.date_range("2020-01-01", "2025-12-31 23:00", freq="h", tz="UTC")
    out = {k: {} for k in ("S0", "P0", "SH", "PH", "FP", "F", "SHh", "S1h")}
    for s in SYMS:
        sp = c.load(s, "1h").reindex(hours)
        pp = c.load(s, "perp_1h").reindex(hours)
        f = c.load(s, "funding")["funding_rate"]
        f.index = f.index.round("h")
        f = f.groupby(level=0).sum().reindex(hours)  # soma o que foi pago (intervalos de 2h/4h/8h)
        ok = sp["open"].notna() & pp["open"].notna()
        # dia deslocado: barras 01:00..00:00(+1)
        key = (hours - pd.Timedelta(hours=EXEC_HOUR)).floor("D")
        fp = (f * pp["open"]).shift(-1)   # print carimbado em h+1 pertence a quem segurou a barra h
        fr = f.shift(-1)
        g = pd.DataFrame({"so": sp["open"], "po": pp["open"], "sh": sp["high"], "ph": pp["high"],
                          "fp": fp, "f": fr, "ok": ok}).groupby(key)
        out["S0"][s] = g["so"].first()
        out["P0"][s] = g["po"].first()
        out["SH"][s] = g["sh"].max()
        out["PH"][s] = g["ph"].max()
        out["FP"][s] = g["fp"].sum(min_count=1)
        out["F"][s] = g["f"].sum(min_count=1)
        # maior alta em 1 barra de 1h (máxima / abertura) no dia: velocidade do risco
        out["S1h"][s] = (pp["high"] / pp["open"] - 1).groupby(key).max()
        nbad = g["ok"].sum()
        for k in ("S0", "P0", "SH", "PH"):
            out[k][s] = out[k][s].where(nbad == 24)
    pan = {k: pd.DataFrame(v)[SYMS] for k, v in out.items() if v}
    days = pan["S0"].index
    days = days[(days >= "2020-01-01") & (days <= "2025-12-30")]
    pan = {k: v.reindex(days) for k, v in pan.items()}
    pan["ok"] = pan["S0"].notna() & pan["P0"].notna()      # dia com 24 barras nas duas pernas: pode negociar
    pan["PHraw"] = pan["PH"].copy()
    for k in ("S0", "P0"):                                 # buraco de dados: carrega a posição ao último preço, sem negociar
        pan[k] = pan[k].ffill()
    pan["SH"] = pan["SH"].fillna(pan["S0"]); pan["PH"] = pan["PH"].fillna(pan["P0"])
    pan["cost"] = np.array([c.side_cost(s) + c.side_cost(s, perp=True) for s in SYMS])
    return pan


def signal(pan, L: int) -> pd.DataFrame:
    """Funding médio anualizado dos últimos L dias completos (conhecido na decisão do dia d)."""
    return (pan["F"].rolling(L, min_periods=L).mean() * 365).shift(1)


def select(sig: pd.DataFrame, avail: pd.DataFrame, N: int | None, enter: float, exit_: float,
           hold_min: int = 0) -> np.ndarray:
    """Matriz booleana de posições. N=None: todas as disponíveis com sinal > enter (histerese em exit_)."""
    sg = sig.to_numpy(); av = avail.to_numpy()
    D, n = sg.shape
    H = np.zeros((D, n), bool)
    held = np.zeros(n, bool); age = np.zeros(n, int)
    for d in range(D):
        x = sg[d]
        valid = av[d] & ~np.isnan(x)
        drop = held & (~valid | ((x < exit_) & (age >= hold_min)))
        held &= ~drop
        cand = valid & ~held & (x > enter)
        if cand.any():
            free = (n if N is None else N) - held.sum()
            if free > 0:
                idx = np.where(cand)[0]
                idx = idx[np.argsort(-x[idx])][:free]
                held[idx] = True; age[idx] = 0
        H[d] = held
        age[held] += 1
    return H


def account(pan, H: np.ndarray, s: float = 0.6, band: float = 0.25, slots: int | None = None,
            capital: float = c.CAPITAL_USDT, min_order: float | None = None,
            i0: int = 0, i1: int | None = None, mm: float = 0.025) -> dict:
    """Contabilidade com quantidades reais (sem rebalanceamento grátis).
    s = fração do capital em spot (nocional do short = mesmo valor); o resto é margem.
    band = só rebalanceia a moeda quando |valor - alvo| > band*alvo. slots=None: alvo = s*E/n_em_carteira.
    Margem conservadora intradiária: (E - sum q*S_max) / sum q*S_max, com a máxima do SPOT como proxy do
    preço de marcação (pavios do último preço do perp não liquidam); todas as máximas ao mesmo tempo."""
    OK = pan["ok"].to_numpy()
    S0 = pan["S0"].to_numpy(); P0 = pan["P0"].to_numpy(); SH = pan["SH"].to_numpy(); PH = pan["PH"].to_numpy()
    FP = np.nan_to_num(pan["FP"].to_numpy()); cost = pan["cost"]
    D, n = S0.shape
    i1 = D - 1 if i1 is None else i1
    q = np.zeros(n); E = capital
    ret = np.zeros(i1 - i0); mr = np.full(i1 - i0, np.nan); turn = np.zeros(i1 - i0); fees = np.zeros(i1 - i0)
    expo = np.zeros(i1 - i0); fund = np.zeros(i1 - i0); ntr = 0; skipped = 0
    for k, d in enumerate(range(i0, i1)):
        E0 = E
        h = H[d] & ~np.isnan(S0[d])
        nh = h.sum()
        sl = slots if slots is not None else max(nh, 1)
        s0 = np.nan_to_num(S0[d])
        cur = q * s0
        tgt = np.where(OK[d], np.where(h, s * E / sl, 0.0), cur)   # sem dados completos no dia: não negocia
        diff = tgt - cur
        tr = ((cur == 0) & (tgt > 0)) | ((tgt == 0) & (cur > 0)) | (np.abs(diff) > band * np.maximum(tgt, 1e-12))
        tr &= np.abs(diff) > 1e-12
        if min_order is not None:
            small = tr & (np.abs(diff) < min_order) & (tgt > 0)
            skipped += int(small.sum()); tr &= ~small
        if tr.any():
            v = np.abs(diff[tr]).sum()
            fee = (np.abs(diff) * cost)[tr].sum()
            E -= fee; fees[k] = fee / E0; turn[k] = v / E0; ntr += int(tr.sum())
            q[tr] = tgt[tr] / np.where(s0[tr] > 0, s0[tr], 1)
        pos = q > 0
        if pos.any():
            expo[k] = (q[pos] * S0[d][pos]).sum() / E
            mr[k] = (E - (q[pos] * SH[d][pos]).sum()) / (q[pos] * SH[d][pos]).sum()
            fd = (q[pos] * FP[d][pos]).sum()
            pnl = (q[pos] * ((S0[d + 1][pos] - S0[d][pos]) - (P0[d + 1][pos] - P0[d][pos]))).sum() + fd
            E += pnl; fund[k] = fd / E0
        ret[k] = E / E0 - 1
    idx = pan["S0"].index[i0:i1]
    return {"ret": pd.Series(ret, idx), "mr": pd.Series(mr, idx), "turn": pd.Series(turn, idx),
            "fees": pd.Series(fees, idx), "expo": pd.Series(expo, idx), "fund": pd.Series(fund, idx),
            "ntrades": ntr, "skipped": skipped, "E": E}


def span_idx(pan, span):
    idx = pan["S0"].index
    i0 = idx.searchsorted(pd.Timestamp(span[0], tz="UTC"))
    i1 = min(idx.searchsorted(pd.Timestamp(span[1], tz="UTC"), side="right"), len(idx) - 1)
    return i0, i1


def summarize(res: dict) -> dict:
    r = res["ret"]
    st = c.equity_stats(r)
    yrs = len(r) / 365
    return {"cagr%": 100 * st["cagr"], "sharpe": st["sharpe"], "mdd%": 100 * st["max_drawdown"],
            "pior_mes%": 100 * st["worst_month"], "giro/ano": res["turn"].sum() / yrs,
            "custo%/ano": 100 * res["fees"].sum() / yrs, "fund%/ano": 100 * res["fund"].sum() / yrs,
            "expo": res["expo"].mean(), "mr_min": res["mr"].min(), "trades": res["ntrades"]}
