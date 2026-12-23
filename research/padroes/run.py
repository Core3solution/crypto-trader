"""Catálogo de padrões diários por tipo de mercado (rodada 2). Só leitura de data/r2/daily.

Uso: python research/padroes/run.py   (grava research/padroes/out/*.csv e imprime o resumo)
"""
from __future__ import annotations

import math
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
DATA = HERE.parents[1] / "data" / "r2" / "daily"
OUT = HERE / "out"

WINDOWS = {"descoberta": ("2020-01-01", "2023-12-31"), "validacao": ("2024-01-01", "2025-12-31")}
HORIZONS = (1, 3, 7, 14)
MARKETS = ("grandes", "medias", "pequenas", "memes")
REGIMES = ("todos", "acima50", "abaixo50", "acima200", "abaixo200")
MEMES = {m + "USDT" for m in (
    "DOGE SHIB PEPE FLOKI BONK WIF BOME MEME 1000SATS PEOPLE TURBO NEIRO DOGS PNUT 1000CAT 1MBABYDOGE "
    "BABYDOGE MOG BRETT POPCAT TRUMP PENGU FARTCOIN ACT GOAT MOODENG SPX ELON LUNC").split()}
# lastreados / espelhos de outro ativo (as estáveis já foram filtradas no download)
NOT_COINS = {m + "USDT" for m in "PAXG XAUT WBTC WBETH BNSOL BETH KGST".split()}
MIN_DAYS = 120
MIN_TEST_DAYS = 30
GLOBAL_END = pd.Timestamp("2025-12-31")
FDR = 0.10
PLACEBO_RUNS = 20


# ------------------------------------------------------------------ dados e sinais
def wilder_rsi(c: np.ndarray, n: int = 14) -> np.ndarray:
    out = np.full(c.size, np.nan)
    if c.size <= n:
        return out
    d = np.diff(c)
    g, lo = np.maximum(d, 0), np.maximum(-d, 0)
    ag, al = g[:n].mean(), lo[:n].mean()
    for i in range(n, c.size):
        if i > n:
            ag = (ag * (n - 1) + g[i - 1]) / n
            al = (al * (n - 1) + lo[i - 1]) / n
        out[i] = 100 - 100 / (1 + ag / al) if al else 100.0
    return out


def segment_frame(d: pd.DataFrame, listing: bool) -> pd.DataFrame:
    """Indicadores e saídas de UM trecho contínuo (sem buraco > 3 dias)."""
    c, o, v = d["close"], d["open"], d["volume"]
    ret = c.pct_change()
    ma20 = c.rolling(20).mean()
    hi20 = c.shift(1).rolling(20).max()
    vol_ratio = v / v.shift(1).rolling(20).mean()
    sd = ret.shift(1).rolling(60, min_periods=30).std()
    rsi = pd.Series(wilder_rsi(c.to_numpy()), index=d.index)
    hi5, lo5 = c.rolling(5).max(), c.rolling(5).min()
    run = c.shift(5) / c.shift(15) - 1
    rng5 = (hi5 - lo5) / c

    sig = {}
    sig["rompimento20"] = c > hi20
    sig["rompimento20_com_volume"] = (c > hi20) & (vol_ratio >= 1.5)
    sig["rompimento20_sem_volume"] = (c > hi20) & (vol_ratio < 1.5)
    sig["bandeira_original_10_5"] = (run > 0.10) & (rng5 < 0.05)
    sig["bandeira_cripto_25_10"] = (run > 0.25) & (rng5 < 0.10) & (c >= 0.95 * c.rolling(15).max())
    sig["retomada_mm20"] = (c.shift(1) < ma20.shift(1)) & (c > ma20)
    sig["sobrevenda_rsi30"] = rsi < 30
    sig["repique_rsi_volta_acima30"] = (rsi.shift(1) < 30) & (rsi >= 30)
    sig["repique_alta_apos_sobrevenda"] = (rsi.shift(1) < 30) & (ret > 0)
    sig["pico_volume_alta"] = (vol_ratio >= 3) & (ret > 0)
    sig["pico_volume_queda"] = (vol_ratio >= 3) & (ret < 0)
    sig["queda_forte_2dp"] = ret < -2 * sd
    sig["alta_forte_2dp"] = ret > 2 * sd
    k = np.arange(len(d))
    sig["recem_listada_d2_30"] = pd.Series(listing & (k >= 1) & (k <= 29), index=d.index)

    out = pd.DataFrame({"s_" + n: s.astype(bool) for n, s in sig.items()}, index=d.index)
    for n, s in sig.items():  # teste de sanidade: mesmo sinal atrasado em 1 barra
        out["a_" + n] = s.shift(1, fill_value=False).astype(bool)
    out["vol_alto"] = np.where(vol_ratio.isna(), np.nan, (vol_ratio >= 1.5).astype(float))
    out["ret30"] = c / c.shift(30) - 1

    n = len(d)
    cv, ov = c.to_numpy(), o.to_numpy()
    entry = np.full(n, np.nan)
    entry[:-1] = ov[1:]
    ended = d.index[-1] < GLOBAL_END  # série saiu da corretora (ou quebrou): realiza no último fechamento
    for h in HORIZONS:
        ex = np.full(n, np.nan)
        if n > h:
            ex[:-h] = cv[h:]
        if ended:
            ex[max(n - h, 0):] = cv[-1]
        out[f"bruto{h}"] = ex / entry  # NaN quando não há barra de entrada
        out[f"trunc{h}"] = ended & (np.arange(n) + h > n - 1) & ~np.isnan(entry)
    return out


def load_all():
    frames, qv = [], {}
    stats = dict(arquivos=0, usados=0, curtas=0, nao_moedas=0, quebras=0)
    for f in sorted(DATA.glob("*.csv")):
        sym = f.stem
        stats["arquivos"] += 1
        if sym in NOT_COINS:
            stats["nao_moedas"] += 1
            continue
        d = pd.read_csv(f, usecols=["ts", "open", "high", "low", "close", "volume", "quote_volume"])
        if len(d) < MIN_DAYS:
            stats["curtas"] += 1
            continue
        stats["usados"] += 1
        d["ts"] = pd.to_datetime(d["ts"], utc=True, format="ISO8601").dt.tz_localize(None).dt.normalize()
        d = d.set_index("ts").sort_index()
        seg = (d.index.to_series().diff().dt.days > 3).cumsum()
        stats["quebras"] += int(seg.iloc[-1])
        for i, (_, part) in enumerate(d.groupby(seg)):
            fr = segment_frame(part, listing=(i == 0 and part.index[0] > pd.Timestamp("2017-09-01")))
            # mediana dos 30 dias ANTERIORES
            fr["med_qv"] = part["quote_volume"].shift(1).rolling(30, min_periods=1).median()
            fr["sym"] = sym
            frames.append(fr)
    df = pd.concat(frames)
    df.index.name = "date"
    return df.reset_index(), stats


def build():
    df, stats = load_all()
    df["rank"] = df.groupby("date")["med_qv"].rank(ascending=False, method="first")
    df["meme"] = df["sym"].isin(MEMES)
    liquid = df["med_qv"] >= 1e6
    df["grandes"] = df["rank"] <= 10
    df["medias"] = (df["rank"] > 10) & (df["rank"] <= 50)
    df["pequenas"] = (df["rank"] > 50) & liquid
    df["memes"] = df["meme"] & liquid
    df = df[df[list(MARKETS)].any(axis=1) | (df["sym"] == "BTCUSDT")].copy()

    btc = pd.read_csv(DATA / "BTCUSDT.csv", usecols=["ts", "close"])
    btc.index = pd.to_datetime(btc.pop("ts"), utc=True, format="ISO8601").dt.tz_localize(None).dt.normalize()
    b = btc["close"]
    reg = pd.DataFrame({
        "acima50": b > b.rolling(50).mean(), "abaixo50": b <= b.rolling(50).mean(),
        "acima200": b > b.rolling(200).mean(), "abaixo200": b <= b.rolling(200).mean(),
        "btc_subiu": b.diff() > 0,
    })
    reg.loc[b.rolling(200).mean().isna(), ["acima200", "abaixo200"]] = False
    df = df.join(reg, on="date")
    df["todos"] = True

    # memes pagam custo de meme em qualquer grupo (conservador)
    side = np.select([df["meme"], df["grandes"], df["medias"]], [0.006, 0.0015, 0.0025], 0.006)
    for h in HORIZONS:
        df[f"r{h}"] = df.pop(f"bruto{h}") * (1 - side) / (1 + side) - 1

    liq = df[list(MARKETS)].any(axis=1)
    med30 = df[liq].groupby("date")["ret30"].median()
    md = df["date"].map(med30)
    df["forte"] = np.where(df["ret30"].isna(), np.nan, (df["ret30"] > md).astype(float))
    df = df[liq].sort_values(["date", "sym"]).reset_index(drop=True)
    return df, stats


# ------------------------------------------------------------------ estatística
def wilson(p: float, n: int, z: float = 1.96):
    if n == 0:
        return (np.nan, np.nan)
    den = 1 + z * z / n
    mid = (p + z * z / (2 * n)) / den
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / den
    return (mid - half, mid + half)


def day_t(values: np.ndarray, days: np.ndarray, ndays_total: int, lags: int):
    """values = retorno - referência, por sinal. Média por dia; t simples e t Newey-West."""
    cnt = np.bincount(days, minlength=ndays_total)
    tot = np.bincount(days, weights=values, minlength=ndays_total)
    has = cnt > 0
    n = int(has.sum())
    if n < 2:
        return (float(tot[has].sum()) if n else np.nan), np.nan, np.nan, n
    m = tot[has] / cnt[has]
    mean = float(m.mean())
    u = np.zeros(ndays_total)
    u[has] = m - mean
    s0 = float(u @ u)
    s = s0
    for lag in range(1, lags + 1):
        s += 2 * (1 - lag / (lags + 1)) * float(u[lag:] @ u[:-lag])
    s = max(s, s0)  # nunca deixar o ajuste por sobreposição encolher o erro
    if s0 == 0:
        return mean, np.nan, np.nan, n
    t_simple = mean / math.sqrt(s0 / (n * (n - 1)))
    t_hac = mean / math.sqrt(s / (n * (n - 1)))
    return mean, t_simple, t_hac, n


def pval(t):
    return math.erfc(abs(t) / math.sqrt(2)) if t == t else np.nan


def bh(p: pd.Series, q: float = FDR) -> pd.Series:
    ok = p.dropna().sort_values()
    m = len(ok)
    passed = pd.Series(False, index=p.index)
    if m:
        below = np.nonzero(ok.to_numpy() <= q * np.arange(1, m + 1) / m)[0]
        if below.size:
            passed.loc[ok.index[: below.max() + 1]] = True
    return passed


class Window:
    """Linhas de uma janela num horizonte: só sinais cuja saída cabe na janela."""

    def __init__(self, df: pd.DataFrame, name: str, h: int):
        start, end = (pd.Timestamp(x) for x in WINDOWS[name])
        m = (df["date"] >= start) & (df["date"] <= end - pd.Timedelta(days=h)) & df[f"r{h}"].notna()
        self.d = df[m]
        self.r = self.d[f"r{h}"].to_numpy()
        self.day = (self.d["date"] - start).dt.days.to_numpy()
        self.ndays = (end - start).days + 1
        self.col = {c: self.d[c].to_numpy() for c in (*MARKETS, *REGIMES)}

    def base(self, mask: np.ndarray) -> dict:
        r, day = self.r[mask], self.day[mask]
        cnt = np.bincount(day, minlength=self.ndays)
        tot = np.bincount(day, weights=r, minlength=self.ndays)
        return {"n": r.size, "p": (r > 0).mean() if r.size else np.nan,
                "mean": r.mean() if r.size else np.nan, "median": np.median(r) if r.size else np.nan,
                "daymean": np.divide(tot, cnt, out=np.full(self.ndays, np.nan), where=cnt > 0)}


def measure(w: Window, mask: np.ndarray, base: dict, h: int) -> dict:
    r, day = w.r[mask], w.day[mask]
    n = r.size
    row = {"n_sinais": n, "n_dias": 0, "base_n": base["n"], "base_prob_alta": base["p"],
           "base_ret_medio": base["mean"], "base_ret_mediano": base["median"]}
    if n == 0:
        return row
    p = float((r > 0).mean())
    lo, hi = wilson(p, n)
    exc_day, t, th, nd = day_t(r - base["mean"], day, w.ndays, h - 1)
    exc_same, _, th_same, _ = day_t(r - base["daymean"][day], day, w.ndays, h - 1)
    net_day, _, t_net, _ = day_t(r, day, w.ndays, h - 1)
    row.update({
        "ret_medio_por_dia": net_day, "t_ret_liquido": t_net,
        "n_dias": nd, "prob_alta": p, "prob_ic95_inf": lo, "prob_ic95_sup": hi,
        "ret_medio": r.mean(), "ret_mediano": np.median(r), "pior_p5": np.percentile(r, 5),
        "excesso_prob": p - base["p"], "excesso_medio": r.mean() - base["mean"],
        "excesso_por_dia": exc_day, "t_dia": t, "t_dia_sobreposicao": th,
        "p_valor": pval(th) if nd >= MIN_TEST_DAYS else np.nan,
        "excesso_vs_mesmo_dia": exc_same, "t_vs_mesmo_dia": th_same,
    })
    return row


def placebo(wins, patterns, sigs):
    """Desloca o calendário de cada padrão (ao acaso) e sorteia moedas do dia: mede quantos 'achados' o acaso dá."""
    rng = np.random.default_rng(7)
    res = []
    prep = {}
    for h in HORIZONS:
        w = wins[("descoberta", h)]
        for mkt in MARKETS:
            idx = np.nonzero(w.col[mkt])[0]
            days = w.day[idx]  # já ordenado
            start = np.searchsorted(days, np.arange(w.ndays), "left")
            count = np.searchsorted(days, np.arange(w.ndays), "right") - start
            bases = {g: w.base(w.col[mkt] & w.col[g]) for g in REGIMES}
            prep[(h, mkt)] = (idx, start, count, bases)
    for run in range(PLACEBO_RUNS):
        ps = []
        offs = {p: int(rng.integers(60, 1400)) for p in patterns}
        for (h, mkt), (idx, start, count, bases) in prep.items():
            w = wins[("descoberta", h)]
            for pat in patterns:
                real = np.nonzero(sigs[("descoberta", h)][pat] & w.col[mkt])[0]
                td = (w.day[real] + offs[pat]) % w.ndays
                td = td[count[td] > 0]
                rows = idx[start[td] + (rng.random(td.size) * count[td]).astype(int)]
                for g in REGIMES:
                    sel = rows[w.col[g][rows]]
                    _, _, th, nd = day_t(w.r[sel] - bases[g]["mean"], w.day[sel], w.ndays, h - 1)
                    ps.append(pval(th) if nd >= MIN_TEST_DAYS else np.nan)
        ps = pd.Series(ps).dropna()
        res.append({"rodada": run, "celulas": len(ps), "frac_p_menor_005": (ps < 0.05).mean(),
                    "passam_bh": int(bh(ps).sum())})
    return pd.DataFrame(res)


def main():
    OUT.mkdir(exist_ok=True)
    df, stats = build()
    patterns = [c[2:] for c in df.columns if c.startswith("s_")]
    wins = {(j, h): Window(df, j, h) for j in WINDOWS for h in HORIZONS}
    sigs = {k: {p: w.d["s_" + p].to_numpy() for p in patterns} for k, w in wins.items()}

    # ---------------- tabela principal
    rows = []
    for (j, h), w in wins.items():
        late = {p: w.d["a_" + p].to_numpy() for p in patterns}
        trunc = w.d[f"trunc{h}"].to_numpy()
        for mkt in MARKETS:
            for g in REGIMES:
                cell = w.col[mkt] & w.col[g]
                base = w.base(cell)
                for p in patterns:
                    m = sigs[(j, h)][p] & cell
                    row = {"padrao": p, "mercado": mkt, "regime_btc": g, "horizonte_dias": h, "janela": j}
                    row.update(measure(w, m, base, h))
                    row["n_saida_forcada_deslistagem"] = int((m & trunc).sum())
                    lm = late[p] & cell
                    row["excesso_medio_sinal_atrasado_1d"] = w.r[lm].mean() - base["mean"] if lm.any() else np.nan
                    rows.append(row)
    t = pd.DataFrame(rows)
    key = ["padrao", "mercado", "regime_btc", "horizonte_dias"]
    disc = t[t.janela == "descoberta"].set_index(key)
    val = t[t.janela == "validacao"].set_index(key).reindex(disc.index)
    passed = bh(disc["p_valor"])
    pos = lambda x: (x["excesso_medio"] > 0) & (x["excesso_por_dia"] > 0)
    neg = lambda x: (x["excesso_medio"] < 0) & (x["excesso_por_dia"] < 0)
    enough = val["n_dias"] >= 10
    buy = passed & pos(disc) & (disc["ret_medio"] > 0) & pos(val) & (val["ret_medio"] > 0) & enough
    avoid = passed & neg(disc) & neg(val) & enough
    trap = passed & pos(disc) & (disc["ret_medio"] > 0) & ~buy
    verdict = pd.Series("", index=disc.index)
    verdict[passed] = "passa_bh_descoberta"
    verdict[trap] = "armadilha"
    verdict[avoid] = "evitar_nas_duas"
    verdict[buy] = "compra_sustentada"
    t = t.set_index(key)
    t["passa_bh_descoberta"] = passed.reindex(t.index).to_numpy()
    t["veredito"] = verdict.reindex(t.index).to_numpy()
    t.reset_index().to_csv(OUT / "tabela.csv", index=False, float_format="%.6g")

    # ---------------- cruzamentos: padrões escolhidos SÓ pela descoberta
    family = lambda p: p.split("_")[0]
    cand = disc[(disc["excesso_medio"] > 0) & (disc["excesso_por_dia"] > 0) & (disc["ret_medio"] > 0)
                & (disc["n_dias"] >= MIN_TEST_DAYS)].reset_index()
    cand = cand[cand.regime_btc.isin(["todos", "acima50", "abaixo50"])].sort_values("t_dia_sobreposicao",
                                                                                   ascending=False)
    chosen, seen = [], set()
    for p in cand["padrao"]:
        if family(p) not in seen:
            seen.add(family(p))
            chosen.append(p)
        if len(chosen) == 5:
            break

    crows = []
    for (j, h), w in wins.items():
        d = w.d
        flt = {
            "volume": {"vol_alto": d.vol_alto.to_numpy() == 1, "vol_normal": d.vol_alto.to_numpy() == 0},
            "forca30d": {"forte": d.forte.to_numpy() == 1, "fraca": d.forte.to_numpy() == 0},
            "btc_no_dia": {"btc_subiu": d.btc_subiu.to_numpy(bool), "btc_caiu": ~d.btc_subiu.to_numpy(bool)},
        }
        for mkt in MARKETS:
            for g in ("acima50", "abaixo50"):
                cell = w.col[mkt] & w.col[g]
                base = w.base(cell)
                for dim, values in flt.items():
                    for name, f in values.items():
                        fbase = w.base(cell & f)
                        for p in chosen:
                            alone = sigs[(j, h)][p] & cell
                            m = alone & f
                            row = {"padrao": p, "mercado": mkt, "regime_btc": g, "filtro": dim, "valor": name,
                                   "horizonte_dias": h, "janela": j}
                            row.update(measure(w, m, base, h))
                            if m.any():
                                row["excesso_vs_base_filtrada"] = w.r[m].mean() - fbase["mean"]
                                row["melhora_sobre_padrao_sozinho"] = w.r[m].mean() - w.r[alone].mean()
                            crows.append(row)
    c = pd.DataFrame(crows)
    ckey = ["padrao", "mercado", "regime_btc", "filtro", "valor", "horizonte_dias"]
    cd = c[c.janela == "descoberta"].set_index(ckey)
    cv = c[c.janela == "validacao"].set_index(ckey).reindex(cd.index)
    cpass = bh(cd["p_valor"])
    better = (cpass & pos(cd) & (cd["ret_medio"] > 0) & (cd["melhora_sobre_padrao_sozinho"] > 0)
              & (cd["excesso_vs_base_filtrada"] > 0))
    holds = (better & pos(cv) & (cv["ret_medio"] > 0) & (cv["melhora_sobre_padrao_sozinho"] > 0)
             & (cv["excesso_vs_base_filtrada"] > 0) & (cv["n_dias"] >= 10))
    cver = pd.Series("", index=cd.index)
    cver[cpass] = "passa_bh_descoberta"
    cver[better] = "escolhida_na_descoberta"
    cver[holds] = "confirmou_na_validacao"
    c = c.set_index(ckey)
    c["passa_bh_descoberta"] = cpass.reindex(c.index).to_numpy()
    c["veredito"] = cver.reindex(c.index).to_numpy()
    c.reset_index().to_csv(OUT / "cruzamento.csv", index=False, float_format="%.6g")

    pl = placebo(wins, patterns, sigs)
    pl.to_csv(OUT / "placebo.csv", index=False)

    # ---------------- resumos
    s7 = t.reset_index()
    s7 = s7[(s7.horizonte_dias == 7) & (s7.regime_btc == "todos")]
    s7 = s7.pivot_table(index=["padrao", "mercado"], columns="janela",
                        values=["n_sinais", "n_dias", "ret_medio", "excesso_medio", "excesso_por_dia",
                                "t_dia_sobreposicao"], sort=False)
    s7.columns = [f"{a}_{b}" for a, b in s7.columns]
    s7.reset_index().to_csv(OUT / "resumo_7d.csv", index=False, float_format="%.6g")

    # por ano, para as células que passam em BH com excesso positivo ou se sustentam
    yrows = []
    for k in disc.index[(buy | avoid | trap).to_numpy()]:
        p, mkt, g, h = k
        for y in range(2020, 2026):
            j = "descoberta" if y < 2024 else "validacao"
            w = wins[(j, h)]
            cell = w.col[mkt] & w.col[g] & (w.d.date.dt.year.to_numpy() == y)
            m = sigs[(j, h)][p] & cell
            if m.any():
                yrows.append({"padrao": p, "mercado": mkt, "regime_btc": g, "horizonte_dias": h, "ano": y,
                              "n": int(m.sum()), "ret_medio": w.r[m].mean(),
                              "excesso_medio": w.r[m].mean() - w.r[cell].mean(), "veredito": verdict[k]})
    pd.DataFrame(yrows).to_csv(OUT / "por_ano.csv", index=False, float_format="%.6g")

    pd.set_option("display.width", 250)
    print("dados:", stats, "linhas moeda-dia:", len(df))
    print("moedas por mercado:", {m: df[df[m]].sym.nunique() for m in MARKETS})
    tested = int(disc["p_valor"].notna().sum())
    print(f"células: {len(disc)} por janela; testáveis {tested}; passam BH {int(passed.sum())} "
          f"(positivas {int((passed & pos(disc)).sum())}); compra {int(buy.sum())}; evitar {int(avoid.sum())}; "
          f"armadilha {int(trap.sum())}")
    cols = ["ret_medio_por_dia", "t_ret_liquido", "n_sinais", "n_dias", "prob_alta", "base_prob_alta", "ret_medio", "ret_mediano", "excesso_medio",
            "excesso_por_dia", "t_dia_sobreposicao", "pior_p5", "excesso_vs_mesmo_dia",
            "excesso_medio_sinal_atrasado_1d"]
    for label, mask in (("COMPRA", buy), ("EVITAR", avoid), ("ARMADILHA", trap)):
        print("=====", label)
        for k in disc.index[mask.to_numpy()]:
            print(k)
            print(pd.DataFrame([disc.loc[k, cols], val.loc[k, cols]], index=["D", "V"]).to_string())
    print("===== resumo 7d")
    print(s7[["n_dias_descoberta", "n_dias_validacao", "excesso_medio_descoberta", "excesso_medio_validacao",
              "excesso_por_dia_descoberta", "excesso_por_dia_validacao", "t_dia_sobreposicao_descoberta",
              "t_dia_sobreposicao_validacao"]].round(4).to_string())
    print("===== cruzamento; padrões escolhidos:", chosen)
    print(f"células {len(cd)} por janela, testáveis {int(cd.p_valor.notna().sum())}, passam BH {int(cpass.sum())}, "
          f"escolhidas {int(better.sum())}, confirmadas {int(holds.sum())}")
    cc = ["n_dias", "ret_medio", "excesso_medio", "excesso_por_dia", "t_dia_sobreposicao",
          "melhora_sobre_padrao_sozinho", "excesso_vs_base_filtrada"]
    for k in cd.index[better.to_numpy()]:
        print(k, "CONFIRMOU" if holds[k] else "falhou")
        print(pd.DataFrame([cd.loc[k, cc], cv.loc[k, cc]], index=["D", "V"]).to_string())
    both = cd.n_dias.ge(MIN_TEST_DAYS) & cv.n_dias.ge(MIN_TEST_DAYS)
    for dim in ("volume", "forca30d", "btc_no_dia"):
        x = both & (cd.index.get_level_values("filtro") == dim)
        a, b = cd.loc[x, "melhora_sobre_padrao_sozinho"], cv.loc[x, "melhora_sobre_padrao_sozinho"]
        print(f"{dim}: correlação da melhora D x V = {np.corrcoef(a, b)[0, 1]:.2f}; "
              f"mesmo sinal {((a > 0) == (b > 0)).mean():.0%} ({x.sum()} células)")
        print(pd.DataFrame({"D": a, "V": b}).groupby(level="valor").median().round(4).to_string())
    print("===== placebo (descoberta):")
    print(pl.mean(numeric_only=True).to_string(), "\nmax passam_bh:", pl.passam_bh.max())


if __name__ == "__main__":
    main()
