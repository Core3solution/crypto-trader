"""Fluxo de ordens e posicionamento de futuros como previsão do preço à vista (só compra spot).

Uso: python research/fluxo/run.py
Matrizes T x C (tempo em grade de 4h x moeda). Decisão no fechamento da barra de 1h que termina em
00/04/08/12/16/20 UTC; entrada na abertura da hora seguinte; saída na abertura H horas depois.
"""
from __future__ import annotations

import math
import sys
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from common import DISCOVERY, VALIDATION, equity_stats, by_year  # noqa: E402

FLOW = HERE.parents[1] / "data" / "r2" / "flow"
OUT = HERE / "out"
HORIZ = {"4h": 4, "24h": 24, "3d": 72, "7d": 168}
HAC_LAG = {"4h": 2, "24h": 3, "3d": 6, "7d": 14}          # dias (Newey-West)
HDAYS = {"4h": 1, "24h": 1, "3d": 3, "7d": 7}             # tamanho do bloco "independente"
WINDOWS = {"descoberta": DISCOVERY, "validacao": VALIDATION}
RANK_WIN, RANK_MIN = 540, 270                             # 90 dias / 45 dias em barras de 4h
MIN_DAYS = 30
N_PLACEBO = 20
EXPENSIVE = {"DOGEUSDT", "SHIBUSDT", "PEPEUSDT"}

GRID = pd.date_range("2017-08-17", "2025-12-31 23:00", freq="h", tz="UTC")
DEC = np.arange(len(GRID))[GRID.hour % 4 == 3]
TS = GRID[DEC]
T = len(DEC)
DAY = ((TS.normalize() - TS[0].normalize()).days).to_numpy()
NDAY = int(DAY.max()) + 1
MONTH = (TS.year * 12 + TS.month).to_numpy()
MONTH = MONTH - MONTH.min()
SYMS = sorted(p.name[:-7] for p in FLOW.glob("*_1h.csv"))
C = len(SYMS)
COST = np.array([0.006 if s in EXPENSIVE else 0.0015 for s in SYMS])


# ---------------------------------------------------------------- carga
def load_1h(sym):
    d = pd.read_csv(FLOW / f"{sym}_1h.csv")
    d.index = pd.to_datetime(d.pop("ts"), utc=True, format="ISO8601")
    return d.reindex(GRID)


def load_metrics(sym):
    """Reamostra para 1h. create_time c entra na barra floor(c): a linha de :55 já é conhecida no fechamento."""
    p = FLOW / f"{sym}_metrics.csv"
    if not p.exists():
        return None
    d = pd.read_csv(p).drop(columns="symbol")
    d.index = pd.to_datetime(d.pop("create_time"), utc=True, format="mixed")
    d = d.sort_index().where(lambda x: x > 0)
    g = d.groupby(d.index.floor("h"))
    h = g.last()
    h["sum_taker_long_short_vol_ratio"] = g["sum_taker_long_short_vol_ratio"].mean()
    return h.reindex(GRID).ffill(limit=3)


def rank(s: pd.Series) -> pd.Series:
    """Percentil do valor atual dentro dos 90 dias anteriores (inclui só passado e o presente)."""
    return s.rolling(RANK_WIN, min_periods=RANK_MIN).rank(pct=True)


def build():
    ret = {h: np.full((T, C), np.nan) for h in HORIZ}
    opens = np.full((len(GRID), C), np.nan)
    sig, val, fam = {}, {}, {}
    pgroup = np.zeros((T, C), int)          # quintil do retorno passado de 4h x de 24h (controle)
    pfine = np.zeros((T, C), int)           # decil x decil (controle mais fino, só na robustez)

    def put(name, family, j, cond, valid):
        if name not in sig:
            sig[name] = np.zeros((T, C), bool)
            val[name] = np.zeros((T, C), bool)
            fam[name] = family
        v = np.asarray(valid, bool)
        val[name][:, j] = v
        sig[name][:, j] = np.asarray(cond, bool) & v

    def tails(name, family, j, r):
        v = r.notna()
        put(f"{name} | muito baixo (<=5%)", family, j, r <= 0.05, v)
        put(f"{name} | baixo (<=20%)", family, j, r <= 0.20, v)
        put(f"{name} | alto (>80%)", family, j, r > 0.80, v)
        put(f"{name} | muito alto (>95%)", family, j, r > 0.95, v)

    for j, sym in enumerate(SYMS):
        d = load_1h(sym)
        o = d["open"].to_numpy()
        opens[:, j] = o
        c = COST[j]
        for hn, h in HORIZ.items():
            ent = np.full(len(GRID), np.nan)
            ex = np.full(len(GRID), np.nan)
            ent[:-1] = o[1:]
            ex[: -(1 + h)] = o[1 + h:]
            ret[hn][:, j] = (ex * (1 - c) / (ent * (1 + c)) - 1)[DEC]
        close = d["close"].ffill(limit=3)
        here = d["close"].notna().to_numpy()[DEC]
        price = {k: (close / close.shift(k) - 1).iloc[DEC] for k in (4, 24, 72, 168)}

        q4, q24 = (np.ceil(rank(price[k]).fillna(0.5).to_numpy() * 5).clip(1, 5).astype(int) - 1 for k in (4, 24))
        pgroup[:, j] = q4 * 5 + q24
        d4, d24 = (np.ceil(rank(price[k]).fillna(0.5).to_numpy() * 10).clip(1, 10).astype(int) - 1 for k in (4, 24))
        pfine[:, j] = d4 * 10 + d24
        for lab, k in (("4h", 4), ("24h", 24), ("7d", 168)):   # referência: só preço, sem fluxo
            tails(f"so preco: retorno {lab}", "preco", j, rank(price[k]))

        # 1. agressor
        for lab, k in (("4h", 4), ("24h", 24), ("7d", 168)):
            qv = d["quote_volume"].rolling(k, min_periods=int(k * 0.9)).sum()
            tb = d["taker_buy_quote"].rolling(k, min_periods=int(k * 0.9)).sum()
            imb = 2 * tb / qv.where(qv > 0) - 1
            var = imb - imb.shift(k)
            imb, var = imb.iloc[DEC].where(here), var.iloc[DEC].where(here)
            r_imb = rank(imb)
            tails(f"agressor nivel {lab}", "agressor", j, r_imb)
            tails(f"agressor variacao {lab}", "agressor", j, rank(var))
            p = price[k]
            v = imb.notna() & p.notna()
            put(f"diverg {lab} | preco cai, compra liquida", "agressor", j, (p < 0) & (imb > 0), v)
            put(f"diverg {lab} | preco sobe, venda liquida", "agressor", j, (p > 0) & (imb < 0), v)
            vr = v & r_imb.notna()
            put(f"diverg {lab} | preco cai, agressor alto (>80%)", "agressor", j, (p < 0) & (r_imb > 0.8), vr)
            put(f"diverg {lab} | preco sobe, agressor baixo (<=20%)", "agressor", j, (p > 0) & (r_imb <= 0.2), vr)

        m = load_metrics(sym)
        if m is None:
            continue
        oi = m["sum_open_interest"]
        # 2. open interest
        for lab, k in (("24h", 24), ("3d", 72)):
            doi = (oi / oi.shift(k) - 1).iloc[DEC].where(here)
            p = price[k]
            r_oi, r_p = rank(doi), rank(p)
            tails(f"OI variacao {lab}", "oi", j, r_oi)
            v = doi.notna() & p.notna()
            put(f"OIxpreco {lab} | preco sobe, OI sobe", "oi", j, (p > 0) & (doi > 0), v)
            put(f"OIxpreco {lab} | preco cai, OI sobe", "oi", j, (p < 0) & (doi > 0), v)
            put(f"OIxpreco {lab} | preco cai, OI cai", "oi", j, (p < 0) & (doi < 0), v)
            put(f"OIxpreco {lab} | preco sobe, OI cai", "oi", j, (p > 0) & (doi < 0), v)
            vr = r_oi.notna() & r_p.notna()
            put(f"OIxpreco {lab} | capitulacao (preco<=10% e OI<=10%)", "oi", j, (r_p <= 0.1) & (r_oi <= 0.1), vr)
            put(f"OIxpreco {lab} | shorts entrando forte (preco<=20% e OI>80%)", "oi", j, (r_p <= 0.2) & (r_oi > 0.8), vr)
            put(f"OIxpreco {lab} | alta alavancada (preco>80% e OI>80%)", "oi", j, (r_p > 0.8) & (r_oi > 0.8), vr)
            put(f"OIxpreco {lab} | cobertura forte (preco>80% e OI<=20%)", "oi", j, (r_p > 0.8) & (r_oi <= 0.2), vr)
        # 3. comprados/vendidos
        acc = np.log(m["count_long_short_ratio"])
        topa = np.log(m["count_toptrader_long_short_ratio"])
        topp = np.log(m["sum_toptrader_long_short_ratio"])
        tk = np.log(m["sum_taker_long_short_vol_ratio"]).rolling(24, min_periods=18).mean()

        def at(s):
            return s.iloc[DEC].where(here)

        for name, s in (
            ("LS contas geral", acc), ("LS contas grandes", topa), ("LS posicoes grandes", topp),
            ("LS geral variacao 24h", acc - acc.shift(24)), ("LS posicoes grandes variacao 24h", topp - topp.shift(24)),
            ("grandes menos varejo", topp - acc), ("grandes menos varejo variacao 24h", (topp - acc) - (topp - acc).shift(24)),
            ("agressor futuros 24h", tk),
        ):
            tails(name, "ls", j, rank(at(s)))
        ra, rt = rank(at(acc)), rank(at(topp))
        v = ra.notna() & rt.notna()
        put("diverg LS | grandes comprados (>80%) e varejo vendido (<=20%)", "ls", j, (rt > 0.8) & (ra <= 0.2), v)
        put("diverg LS | grandes vendidos (<=20%) e varejo comprado (>80%)", "ls", j, (rt <= 0.2) & (ra > 0.8), v)

    # regime do BTC: último dia COMPLETO antes da decisão
    btc = load_1h("BTCUSDT")["close"].resample("1D").last()
    above = (btc > btc.rolling(50).mean()).where(btc.rolling(50).mean().notna())
    avail = above.copy()
    avail.index = avail.index + pd.Timedelta(days=1)
    reg = avail.reindex(TS + pd.Timedelta(hours=1), method="ffill").to_numpy(dtype=float)
    return ret, sig, val, fam, reg, opens, pgroup, pfine


# ---------------------------------------------------------------- estatística
def window_returns(ret):
    """Zera (NaN) sinais fora da janela e operações cuja saída passa do fim da janela."""
    out, rows = {}, {}
    for w, (a, b) in WINDOWS.items():
        start = pd.Timestamp(a, tz="UTC")
        end = pd.Timestamp(b, tz="UTC") + pd.Timedelta(days=1)
        inw = np.flatnonzero((TS >= start) & (TS < end))
        rows[w] = slice(inw[0], inw[-1] + 1)
        for hn, h in HORIZ.items():
            r = ret[hn][rows[w]].copy()
            r[np.asarray(TS[rows[w]] + pd.Timedelta(hours=1 + h) >= end)] = np.nan
            out[w, hn] = r
    return out, rows


def hac_t(daily_sum, daily_n, lag):
    """Média das médias diárias e t com Newey-West na grade de calendário."""
    has = daily_n > 0
    n = int(has.sum())
    if n == 0:
        return np.nan, np.nan, 0
    x = daily_sum[has] / daily_n[has]
    mean = x.mean()
    u = np.zeros(len(daily_n))
    u[has] = x - mean
    s = u @ u
    for k in range(1, lag + 1):
        s += 2 * (1 - k / (lag + 1)) * (u[k:] @ u[:-k])
    se = math.sqrt(max(s, 0)) / n
    return mean, (mean / se if se > 0 and n >= MIN_DAYS else np.nan), n


def pval(t):
    return math.erfc(abs(t) / math.sqrt(2)) if np.isfinite(t) else np.nan


def wilson(p, n, z=1.96):
    if n == 0:
        return np.nan, np.nan
    den = 1 + z * z / n
    mid = (p + z * z / (2 * n)) / den
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / den
    return mid - half, mid + half


class Base:
    """Base por moeda (e, opcionalmente, por grupo: mês ou regime) sobre as linhas em que o indicador existe."""

    def __init__(self):
        self.cache = {}

    @staticmethod
    def demean(r, ok, group, ng):
        g = group if group.ndim == 2 else group[:, None]
        full = np.broadcast_to(g * C + np.arange(C), r.shape)
        key = full[ok]
        s = np.bincount(key, r[ok], ng * C)
        n = np.bincount(key, minlength=ng * C)
        up = np.bincount(key, (r[ok] > 0).astype(float), ng * C)
        with np.errstate(invalid="ignore", divide="ignore"):
            return (s / n)[full], (up / n)[full]


def evaluate(S, V, R, rows, hn, full=True, group=None, pg=None):
    """Uma célula: S = sinal, V = indicador disponível, R = retorno líquido (todos já na janela)."""
    ok = V & np.isfinite(R)
    S = S & ok
    n = int(S.sum())
    if n == 0:
        return {"n_obs": 0}
    zero = np.zeros(len(R), int)
    base, base_up = Base.demean(R, ok, zero, 1)
    day = np.broadcast_to(DAY[rows][:, None], R.shape)[S]
    x = (R - base)[S]
    ds = np.bincount(day, x, NDAY)
    dn = np.bincount(day, minlength=NDAY)
    exc, t, nd = hac_t(ds, dn, HAC_LAG[hn])
    res = {"n_obs": n, "n_dias": nd, "excesso": exc, "t_dia": t, "p": pval(t)}
    if not full:
        return res
    ret = R[S]
    blocks = len(np.unique(day // HDAYS[hn]))
    prob = float((ret > 0).mean())
    lo, hi = wilson(prob, blocks)
    mb, _ = Base.demean(R, ok, MONTH[rows], int(MONTH.max()) + 1)
    mexc = hac_t(np.bincount(day, (R - mb)[S], NDAY), dn, HAC_LAG[hn])[0]
    res.update(
        blocos_indep=blocks, moedas=int((S.sum(0) > 0).sum()), prob_pos=prob, prob_ic_inf=lo, prob_ic_sup=hi,
        prob_base=float(base_up[S].mean()), ret_medio=float(ret.mean()), ret_base=float(base[S].mean()),
        excesso_por_obs=float(x.mean()), excesso_intra_mes=mexc,
    )
    if pg is not None:     # base da mesma moeda com o mesmo comportamento recente do preço
        pb, _ = Base.demean(R, ok, pg, int(pg.max()) + 1)
        pm, pt, _ = hac_t(np.bincount(day, (R - pb)[S], NDAY), dn, HAC_LAG[hn])
        res.update(excesso_controlando_preco=pm, t_controlando_preco=pt)
    if group is not None:  # base do mesmo regime do BTC
        gb, _ = Base.demean(R, ok, group, 2)
        res["excesso_vs_base_regime"] = hac_t(np.bincount(day, (R - gb)[S], NDAY), dn, HAC_LAG[hn])[0]
    return res


def bh(p, q=0.10):
    p = np.asarray(p, float)
    idx = np.flatnonzero(np.isfinite(p))
    out = np.zeros(len(p), bool)
    if len(idx) == 0:
        return out
    o = idx[np.argsort(p[idx])]
    below = p[o] <= q * np.arange(1, len(o) + 1) / len(o)
    if below.any():
        out[o[: np.flatnonzero(below).max() + 1]] = True
    return out


def table(names, sig, val, fam, R, rows, group=None, pg=None):
    lines = []
    for name in names:
        for hn in HORIZ:
            row = {"indicador_faixa": name, "familia": fam[name], "horizonte": hn}
            for w, suf in (("descoberta", "desc"), ("validacao", "val")):
                g = None if group is None else group[rows[w]]
                res = evaluate(sig[name][rows[w]], val[name][rows[w]], R[w, hn], rows[w], hn, group=g, pg=None if pg is None else pg[rows[w]])
                row.update({f"{k}_{suf}": v for k, v in res.items()})
            lines.append(row)
    return pd.DataFrame(lines)


def classify(t):
    t["passa_bh_desc"] = bh(t["p_desc"])
    t["mesmo_sinal"] = (np.sign(t["excesso_desc"]) == np.sign(t["excesso_val"])) & t["excesso_val"].notna()
    t["p_unilateral_val"] = np.where(t["mesmo_sinal"], t["p_val"] / 2, 1 - t["p_val"] / 2)
    t["sustenta"] = t["passa_bh_desc"] & t["mesmo_sinal"] & (t["n_dias_val"] >= MIN_DAYS)
    t["sustenta_forte"] = t["sustenta"] & (t["p_unilateral_val"] < 0.05)
    return t


def placebo(names, sig, val, R, rows, seed=7):
    """Desloca em bloco (mesmo deslocamento para todas as moedas, >= 60 dias, circular dentro da janela)."""
    rng = np.random.default_rng(seed)
    out = []
    for rep in range(N_PLACEBO):
        cells = []
        shift = {w: int(rng.integers(360, (rows[w].stop - rows[w].start) - 360)) for w in WINDOWS}
        for name in names:
            sh = {w: (np.roll(sig[name][rows[w]], shift[w], 0), np.roll(val[name][rows[w]], shift[w], 0))
                  for w in WINDOWS}
            for hn in HORIZ:
                a = evaluate(*sh["descoberta"], R["descoberta", hn], rows["descoberta"], hn, full=False)
                b = evaluate(*sh["validacao"], R["validacao", hn], rows["validacao"], hn, full=False)
                cells.append((a.get("p", np.nan), a.get("excesso", np.nan), b.get("excesso", np.nan), b.get("n_dias", 0),
                              b.get("p", np.nan)))
        p, e1, e2, nd2, p2 = map(np.array, zip(*cells))
        passed = bh(p)
        same = (np.sign(e1) == np.sign(e2)) & (nd2 >= MIN_DAYS)
        out.append({"rep": rep, "celulas": int(np.isfinite(p).sum()), "frac_p05": float(np.mean(p[np.isfinite(p)] < 0.05)),
                    "passa_bh": int(passed.sum()), "sustenta": int((passed & same).sum()),
                    "sustenta_forte": int((passed & same & (p2 / 2 < 0.05)).sum()),
                    "p05_e_mesmo_sinal": int(((p < 0.05) & same).sum())})
    return pd.DataFrame(out)


# ---------------------------------------------------------------- combinações
def combos(single, sig, val, fam, reg):
    """Escolhe os fatores SÓ pela descoberta: por família, 3 melhores positivos e 3 negativos (t em 24h/3d)."""
    pool = single[single.horizonte.isin(["24h", "3d"]) & (single.n_dias_desc >= 100)]
    picks = []
    for f in ("agressor", "oi", "ls"):
        g = pool[pool.familia == f]
        for asc in (False, True):
            s = g.sort_values("t_dia_desc", ascending=asc).indicador_faixa
            chosen = []
            for name in s:
                if name.split(" | ")[0] not in [c.split(" | ")[0] for c in chosen]:
                    chosen.append(name)
                if len(chosen) == 3:
                    break
            picks += [(f, "neg" if asc else "pos", n) for n in chosen]
    names = []

    def add(name, s, v):
        sig[name], val[name], fam[name] = s, v, "combinacao"
        names.append(name)

    for i, (fa, da, a) in enumerate(picks):
        for fb, db, b in picks[i + 1:]:
            if fa != fb and da == db:
                add(f"{a} E {b}", sig[a] & sig[b], val[a] & val[b])
    ok = np.isfinite(reg)[:, None]
    for _, _, a in picks:
        for lab, flag in (("acima", 1.0), ("abaixo", 0.0)):
            add(f"{a} E BTC {lab} da MM50", sig[a] & (reg == flag)[:, None], val[a] & ok)
    return names, picks


# ---------------------------------------------------------------- simulação
def portfolio(signal, valid, hold, opens, mode):
    """Parcelas a cada 4h (hold = horizonte em barras de 4h). Cada moeda pesa 1/N(moedas disponíveis),
    dividido em `hold` parcelas; sem alavancagem. Marcação a cada 4h (abertura a abertura), somada por dia.
    'comprar': compra só com sinal; 'filtro': compra quando NÃO há sinal; 'sempre': compra sempre."""
    entry = DEC + 1
    keep = entry < len(GRID)
    o = opens[entry[keep]]
    v = valid[keep] & np.isfinite(o)
    s = signal[keep] & v
    buy = s if mode == "comprar" else (v & ~s if mode == "filtro" else v)
    w = buy / np.maximum(v.sum(1), 1)[:, None] / hold
    cs = np.vstack([np.zeros((1, C)), np.cumsum(w, 0)])
    lo = np.maximum(np.arange(len(w)) + 1 - hold, 0)
    pos = cs[1:] - cs[lo]
    closing = np.vstack([np.zeros((hold, C)), w[:-hold]])
    with np.errstate(invalid="ignore"):
        dr = np.vstack([o[1:] / o[:-1] - 1, np.zeros((1, C))])
    step = np.nansum(pos * np.nan_to_num(dr), 1) - ((w + closing) * COST).sum(1)
    idx = GRID[entry[keep]].normalize()
    daily = pd.Series(step, index=idx).groupby(level=0).sum()
    expo = pd.Series(pos.sum(1), index=idx).groupby(level=0).mean()
    return daily, expo


def simulate(tab, sig, val, opens):
    """Para cada horizonte, até 4 sinais positivos e 4 negativos que se sustentam (menor p na validação)."""
    out = []
    cand = tab[tab.sustenta & (tab.familia != "preco")].sort_values("p_unilateral_val")
    cand = pd.concat([cand[cand.excesso_desc > 0].groupby("horizonte").head(4),
                      cand[cand.excesso_desc < 0].groupby("horizonte").head(4),
                      cand[(cand.horizonte != "4h") & (cand.ret_medio_desc > 0) & (cand.ret_medio_val > 0)],
                      cand[(cand.horizonte != "4h") & cand.indicador_faixa.str.contains("capitulacao")]])
    cand = cand.drop_duplicates(subset=["indicador_faixa", "horizonte"])
    for _, c in cand.iterrows():
        name, hn = c.indicador_faixa, c.horizonte
        positive = c.excesso_desc > 0
        for mode, delay in ((("comprar" if positive else "filtro"), 0), (("comprar" if positive else "filtro"), 1),
                            ("sempre", 0)):
            d, expo = portfolio(np.roll(sig[name], delay, 0), val[name], HORIZ[hn] // 4, opens, mode)
            for w, (a, b) in WINDOWS.items():
                x = d.loc[a:b]
                x = x[expo.loc[a:b].cummax() > 0]
                if x.empty:
                    continue
                st = equity_stats(x)
                out.append({"regra": name, "horizonte": hn, "modo": mode, "atraso_barras_4h": delay, "janela": w,
                            "retorno_total": st["total_return"], "sharpe": st["sharpe"],
                            "max_drawdown": st["max_drawdown"], "exposicao_media": float(expo.loc[x.index].mean()),
                            "por_ano": " ".join(f"{y}:{v:+.1%}" for y, v in by_year(x).items())})
    return pd.DataFrame(out)


def robustness(tab, sig, val, R, rows, pg, pfine):
    """Para o que se sustenta em 24h+: atraso de +1 barra de 4h e excesso ano a ano."""
    out = []
    for _, c in tab[tab.sustenta & (tab.horizonte != "4h")].iterrows():
        name, hn = c.indicador_faixa, c.horizonte
        row = {"indicador_faixa": name, "horizonte": hn}
        for w, suf in (("descoberta", "desc"), ("validacao", "val")):
            sl = rows[w]
            row[f"atraso1_{suf}"] = evaluate(np.roll(sig[name][sl], 1, 0), val[name][sl], R[w, hn], sl, hn,
                                             full=False).get("excesso", np.nan)
            fine = evaluate(sig[name][sl], val[name][sl], R[w, hn], sl, hn, pg=pfine[sl])
            row[f"preco_fino_{suf}"] = fine.get("excesso_controlando_preco", np.nan)
            row[f"t_preco_fino_{suf}"] = fine.get("t_controlando_preco", np.nan)
            years = np.asarray(TS[sl].year)
            for y in np.unique(years):
                r = R[w, hn].copy()
                r[years != y] = np.nan
                res = evaluate(sig[name][sl], val[name][sl], r, sl, hn, full=False)
                row[f"exc_{y}"] = res.get("excesso", np.nan) if res.get("n_dias", 0) >= 10 else np.nan
        out.append(row)
    return pd.DataFrame(out)


RENAME = {
    "excesso": "excesso_medio_diario", "t_dia": "t_agrupado_dia", "p": "p_valor", "blocos_indep": "blocos_independentes",
    "prob_pos": "prob_retorno_liq_positivo", "ret_medio": "retorno_medio_liquido", "ret_base": "retorno_base",
    "n_obs": "n_observacoes", "n_dias": "n_dias_distintos",
}


def export(tab):
    """Formato longo: uma linha por célula (indicador x faixa x horizonte x janela)."""
    parts = []
    for suf, w in (("desc", "descoberta"), ("val", "validacao")):
        cols = [c for c in tab.columns if c.endswith("_" + suf) and c not in ("passa_bh_desc", "p_unilateral_val")]
        d = tab[["indicador_faixa", "familia", "horizonte"] + cols].copy()
        d.columns = ["indicador_faixa", "familia", "horizonte"] + [RENAME.get(c[: -len(suf) - 1], c[: -len(suf) - 1]) for c in cols]
        d.insert(3, "janela", w)
        for c in ("passa_bh_desc", "mesmo_sinal", "sustenta", "sustenta_forte", "p_unilateral_val"):
            d[c] = tab[c]
        parts.append(d)
    pd.concat(parts).sort_values(["familia", "indicador_faixa", "horizonte", "janela"]).to_csv(
        OUT / "tabela.csv", index=False, float_format="%.6g")


def main():
    OUT.mkdir(exist_ok=True)
    ret, sig, val, fam, reg, opens, pg, pfine = build()
    R, rows = window_returns(ret)
    names = [n for n in sig if fam[n] != "preco"]
    pnames = [n for n in sig if fam[n] == "preco"]
    single = classify(table(names, sig, val, fam, R, rows, pg=pg))
    price_ref = classify(table(pnames, sig, val, fam, R, rows))      # controle: fora da contagem de descobertas
    cnames, picks = combos(single, sig, val, fam, reg)
    comb = table(cnames, sig, val, fam, R, rows, group=reg_group(reg), pg=pg)
    tab = classify(pd.concat([single, comb], ignore_index=True))
    export(pd.concat([tab, price_ref], ignore_index=True))
    rob_ = robustness(tab, sig, val, R, rows, pg, pfine)
    rob_.to_csv(OUT / "robustez.csv", index=False, float_format="%.5f")

    pd.set_option("display.width", 250, "display.max_rows", 500, "display.max_colwidth", 110)
    for label, part in (("SIMPLES", tab[tab.familia != "combinacao"]), ("COMBINACOES", tab[tab.familia == "combinacao"])):
        tested = part.p_desc.notna()
        print(f"\n== {label}: {len(part)} celulas-horizonte ({2 * len(part)} com janela); testaveis desc {tested.sum()}; "
              f"p<0.05 desc {(part.p_desc < 0.05).sum()} ({(part.p_desc[tested] < 0.05).mean():.1%}); "
              f"p<0.05 val {(part.p_val < 0.05).sum()} ({(part.p_val[part.p_val.notna()] < 0.05).mean():.1%}); "
              f"passa BH {part.passa_bh_desc.sum()}; sustenta {part.sustenta.sum()}; forte {part.sustenta_forte.sum()}")
        both = part.dropna(subset=["t_dia_desc", "t_dia_val"])
        print(f"correlacao excesso desc x val: {both.excesso_desc.corr(both.excesso_val):.3f}; "
              f"mesmo sinal {(np.sign(both.excesso_desc) == np.sign(both.excesso_val)).mean():.1%}")
    cols = ["indicador_faixa", "horizonte", "n_dias_desc", "excesso_desc", "t_dia_desc", "excesso_intra_mes_desc",
            "n_dias_val", "excesso_val", "t_dia_val", "excesso_intra_mes_val", "prob_pos_desc", "prob_base_desc",
            "prob_pos_val", "prob_base_val", "ret_medio_val"]
    print("\n== sustenta\n", tab[tab.sustenta].sort_values("p_unilateral_val")[cols].to_string(index=False))
    print("\n== passa BH desc mas vira na validacao\n", tab[tab.passa_bh_desc & ~tab.sustenta][cols].head(60).to_string(index=False))
    rob = tab.dropna(subset=["t_dia_desc", "t_dia_val"])
    rob = rob[(rob.t_dia_desc.abs() > 2) & (rob.t_dia_val.abs() > 2) & (np.sign(rob.t_dia_desc) == np.sign(rob.t_dia_val))]
    print("\n== |t|>2 nas duas, mesmo sinal\n", rob[cols].to_string(index=False))

    pl = placebo(names, sig, val, R, rows)
    pl.to_csv(OUT / "placebo.csv", index=False)
    print("\n== placebo (simples)\n", pl.describe().loc[["mean", "min", "max"]].to_string())
    real = tab[tab.familia != "combinacao"]
    print("real: sustenta", real.sustenta.sum(), "p05_e_mesmo_sinal",
          ((real.p_desc < 0.05) & real.mesmo_sinal & (real.n_dias_val >= MIN_DAYS)).sum())

    ctl = tab[tab.sustenta]
    held = ctl[(np.sign(ctl.excesso_controlando_preco_desc) == np.sign(ctl.excesso_desc))
               & (np.sign(ctl.excesso_controlando_preco_val) == np.sign(ctl.excesso_desc))
               & (ctl.t_controlando_preco_desc.abs() > 2) & (ctl.t_controlando_preco_val.abs() > 2)]
    cc = ["indicador_faixa", "horizonte", "excesso_desc", "t_dia_desc", "excesso_controlando_preco_desc",
          "t_controlando_preco_desc", "excesso_val", "t_dia_val", "excesso_controlando_preco_val",
          "t_controlando_preco_val", "ret_medio_desc", "ret_medio_val"]
    print(f"\n== sustenta E resiste ao controle de preco (|t|>2 nas duas): {len(held)} de {len(ctl)}")
    print(held[cc].to_string(index=False))
    print("\n== sustenta em 24h+ (todos)\n", ctl[ctl.horizonte != "4h"][cc].to_string(index=False))
    print("\n== so preco que sustenta\n", price_ref[price_ref.sustenta][["indicador_faixa", "horizonte", "excesso_desc",
          "t_dia_desc", "excesso_val", "t_dia_val"]].to_string(index=False))
    print("\n== robustez 24h+\n", rob_.to_string(index=False))
    fino = rob_[(rob_.t_preco_fino_desc.abs() > 2) & (rob_.t_preco_fino_val.abs() > 2)
                & (np.sign(rob_.preco_fino_desc) == np.sign(rob_.preco_fino_val))]
    print(f"\n== controle fino de preco (deciles): {len(fino)} de {len(rob_)}\n",
          fino[["indicador_faixa", "horizonte", "preco_fino_desc", "t_preco_fino_desc", "preco_fino_val",
                "t_preco_fino_val"]].to_string(index=False))
    print("\n== com retorno liquido medio > 0 nas duas janelas e sustenta\n",
          ctl[(ctl.ret_medio_desc > 0) & (ctl.ret_medio_val > 0)][cc].to_string(index=False))

    sim = simulate(tab, sig, val, opens)
    sim.to_csv(OUT / "simulacao.csv", index=False, float_format="%.4f")
    print("\n== simulacao\n", sim.to_string(index=False))
    # referências
    for s in ("BTCUSDT",):
        o = pd.Series(opens[:, SYMS.index(s)], index=GRID)
        d = o[o.index.hour == 0].pct_change().shift(-1)
        for w, (a, b) in WINDOWS.items():
            st = equity_stats(d.loc[a:b])
            print("comprar e segurar BTC", w, {k: round(v, 3) for k, v in st.items()})

    # resumo família x horizonte
    print("\n== resumo por indicador (faixa extrema de maior |t| na descoberta)")
    s = real.dropna(subset=["t_dia_desc"]).copy()
    s["indicador"] = s.indicador_faixa.str.split(" | ", regex=False).str[0]
    best = s.loc[s.groupby(["indicador", "horizonte"]).t_dia_desc.apply(lambda x: x.abs().idxmax()).values]
    best[["indicador", "horizonte", "indicador_faixa", "excesso_desc", "t_dia_desc", "excesso_val", "t_dia_val"]].to_csv(
        OUT / "resumo_indicador.csv", index=False, float_format="%.5f")
    print(best[["indicador_faixa", "horizonte", "excesso_desc", "t_dia_desc", "excesso_val", "t_dia_val"]].to_string(index=False))
    print("\nfatores escolhidos para combinar:", picks)


def reg_group(reg):
    return np.nan_to_num(reg, nan=0.0).astype(int)


if __name__ == "__main__":
    main()
