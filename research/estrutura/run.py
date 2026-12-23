"""Estrutura por tipo de mercado (descritivo e calibração). Uso: python research/estrutura/run.py
Lê só data/r2 (até 31/12/2025). Grava out/tabela.csv e tabelas auxiliares em out/."""
from pathlib import Path
import math
import numpy as np
import pandas as pd

AQUI = Path(__file__).resolve().parent
DADOS = AQUI.parents[1] / "data" / "r2"
OUT = AQUI / "out"
OUT.mkdir(exist_ok=True)

MEMES = set("DOGE SHIB PEPE FLOKI BONK WIF BOME MEME 1000SATS PEOPLE TURBO NEIRO DOGS PNUT 1000CAT "
            "1MBABYDOGE BABYDOGE MOG BRETT POPCAT TRUMP PENGU FARTCOIN ACT GOAT MOODENG SPX ELON LUNC".split())
# cópias de outro ativo, ouro ou quase-estável: fora de tudo
EXCLUIR = {"PAXG", "WBTC", "WBETH", "BETH", "BNSOL", "KGST"}
# trocas de ticker/migrações: fim da série NÃO é perda para quem segurava
RENOMEADAS = set("MATIC FTM EOS MKR RNDR AGIX OCEAN BCHABC BCHSV BCC VEN NPXS ERD MCO LEND STRAT XZC "
                 "BTT COCOS HC GXS NANO ORN AUTO TOMO KLAY STMX UNFI DAR GAL GFT ANY".split())
CUSTO_LADO = {"grandes": .0015, "medias": .0025, "pequenas": .006, "memes": .006, "iliquidas": .006}
GRUPOS = ["grandes", "medias", "pequenas", "memes", "iliquidas"]
JANELAS = {"descoberta": ("2020-01-01", "2023-12-31"), "validacao": ("2024-01-01", "2025-12-31")}
REGIMES = ["todos", "btc_acima_mm50", "btc_abaixo_mm50", "btc_acima_mm200", "btc_abaixo_mm200"]
FIM = pd.Timestamp("2025-12-31")
H = 30
KS = [0.5, 1, 1.5, 2, 3]
MS = [1, 2, 3]
HS = [1, 3, 7, 30]

LINHAS = []


def reg(secao, medida, mercado, regime, janela, valor, parametros="", ic_inf=np.nan, ic_sup=np.nan,
        referencia=np.nan, n_obs=np.nan, n_dias=np.nan):
    LINHAS.append(dict(secao=secao, medida=medida, parametros=parametros, mercado=mercado, regime_btc=regime,
                       janela=janela, valor=valor, ic95_inf=ic_inf, ic95_sup=ic_sup, referencia=referencia,
                       n_obs=n_obs, n_dias=n_dias))


def media_ic(y, grupo):
    """média e IC95 robusto a correlação dentro do bloco (mês civil)."""
    y = np.asarray(y, float)
    n = len(y)
    if n == 0:
        return np.nan, np.nan, np.nan, np.nan
    p = y.mean()
    s = np.bincount(grupo, weights=y - p)
    s = s[np.bincount(grupo) > 0]
    g = len(s)
    se = math.sqrt((s ** 2).sum() * g / (g - 1)) / n if g > 1 else np.nan
    return p, p - 1.96 * se, p + 1.96 * se, se


# ---------------------------------------------------------------- carga
def carregar():
    quadros = []
    for f in sorted((DADOS / "daily").glob("*.csv")):
        base = f.stem[:-4]
        if base in EXCLUIR:
            continue
        d = pd.read_csv(f, usecols=["ts", "open", "high", "low", "close", "quote_volume"])
        d["ts"] = pd.to_datetime(d.ts, utc=True).dt.tz_localize(None).dt.normalize()
        d = d[(d.ts <= FIM) & (d.open > 0) & (d.close > 0) & (d.low > 0)].sort_values("ts").drop_duplicates("ts")
        seg = (d.ts.diff().dt.days > 3).cumsum()
        for i, s in d.groupby(seg):
            s = s.reset_index(drop=True)
            s["moeda"] = base
            s["serie"] = f"{base}#{i}"
            s["ultimo_seg"] = i == seg.max()
            quadros.append(s)
    return quadros


def indicadores(s):
    c, pc = s.close, s.close.shift()
    tr = pd.concat([s.high - s.low, (s.high - pc).abs(), (s.low - pc).abs()], axis=1).max(axis=1)
    s["atr"] = tr.rolling(14).mean()
    r = np.log(c / pc)
    s["r"] = r
    s["sig"] = np.sqrt((r ** 2).ewm(alpha=0.06, adjust=False).mean())
    s.loc[r.notna().cumsum() < 30, "sig"] = np.nan
    s["med30"] = s.quote_volume.rolling(30).median()
    return s


def montar():
    series = [indicadores(s) for s in carregar()]
    d = pd.concat(series, ignore_index=True)
    # classificação na data t usando só dados até t (30 dias até o fechamento t)
    d["rank"] = d.groupby("ts").med30.rank(ascending=False, method="first")
    d["grupo"] = np.select([d["rank"] <= 10, (d["rank"] <= 50), d.med30 >= 1e6, d.med30 < 1e6],
                           ["grandes", "medias", "pequenas", "iliquidas"], default="")
    d.loc[d.med30.isna(), "grupo"] = ""
    d.loc[(d.med30 < 1e6), "grupo"] = "iliquidas"
    d["meme"] = d.moeda.isin(MEMES) & (d.med30 >= 1e6)
    tam = d.groupby("serie").ts.transform("size")
    btc = d[d.moeda == "BTC"].set_index("ts").close
    reg50 = btc > btc.rolling(50).mean()
    reg200 = btc > btc.rolling(200).mean()
    d["acima50"] = d.ts.map(reg50)
    d["acima200"] = d.ts.map(reg200)
    rb = d.ts.map(np.log(btc / btc.shift()))
    d["rbtc"] = rb
    d = d[tam >= 120].reset_index(drop=True)

    # caminho futuro: coluna j = dia t+1+j da mesma série
    n = len(d)
    fut = {k: np.full((n, H), np.nan, np.float32) for k in ("open", "high", "low", "close")}
    ini = 0
    for _, idx in d.groupby("serie", sort=False).indices.items():
        for k, m in fut.items():
            v = np.concatenate([d[k].values[idx].astype(np.float32), np.full(H + 1, np.nan, np.float32)])
            janela = np.lib.stride_tricks.sliding_window_view(v[1:], H)
            m[idx] = janela[:len(idx)]
    # beta e correlação de 60 dias
    beta = np.full(n, np.nan)
    corr = np.full(n, np.nan)
    for _, idx in d.groupby("serie", sort=False).indices.items():
        x, y = d.rbtc.iloc[idx], d.r.iloc[idx]
        cov = y.rolling(60).cov(x)
        beta[idx] = cov / x.rolling(60).var()
        corr[idx] = cov / (x.rolling(60).std() * y.rolling(60).std())
    d["beta60"], d["corr60"] = beta, corr
    d["data_entrada"] = d.ts + pd.Timedelta(days=1)
    d["bloco"] = d.data_entrada.dt.year * 12 + d.data_entrada.dt.month - 2017 * 12
    return d, fut


def celulas(d, extra=None, regimes=REGIMES, horizonte=1):
    """(mercado, regime, janela, máscara). A janela exige o horizonte inteiro dentro dela."""
    a50 = d.acima50.astype(float).values
    a200 = d.acima200.astype(float).values
    mreg = {"todos": np.ones(len(d), bool), "btc_acima_mm50": a50 == 1, "btc_abaixo_mm50": a50 == 0,
            "btc_acima_mm200": a200 == 1, "btc_abaixo_mm200": a200 == 0}
    for jn, (i, f) in JANELAS.items():
        mj = ((d.data_entrada >= i) & (d.data_entrada + pd.Timedelta(days=horizonte - 1) <= f)).values
        if extra is not None:
            mj = mj & extra
        for g in GRUPOS:
            mg = (d.meme.values if g == "memes" else (d.grupo.values == g))
            for r in regimes:
                yield g, r, jn, mj & mg & mreg[r]


# ---------------------------------------------------------------- 1. faixa e EWMA
def faixa_e_ewma(d, fut):
    o, h, l, c = (fut[k][:, 0].astype(float) for k in ("open", "high", "low", "close"))
    atrp = (d.atr / d.close).values
    amp = (h - l) / o
    r1 = np.log(c / d.close.values)
    z = r1 / d.sig.values
    base = np.isfinite(amp) & np.isfinite(atrp) & np.isfinite(z) & (d.sig.values > 0)
    for g, rg, jn, m in celulas(d, base):
        if m.sum() < 100:
            continue
        nd, nm = d.ts.values[m], int(m.sum())
        ndias = len(np.unique(nd))
        for med, v in (("retorno_abs_dia_pct", np.abs(np.expm1(r1[m])) * 100), ("atr14_pct", atrp[m] * 100),
                       ("amplitude_dia_pct", amp[m] * 100), ("vol_ewma_pct", d.sig.values[m] * 100)):
            for q in (10, 25, 50, 75, 90, 95):
                reg("1_faixa", med, g, rg, jn, np.percentile(v, q), f"percentil={q}", n_obs=nm, n_dias=ndias)
        reg("1_faixa", "amplitude_sobre_atr_mediana", g, rg, jn, np.median(amp[m] / atrp[m]), n_obs=nm, n_dias=ndias)
        bl = d.bloco.values[m]
        for nivel, zg in ((80, 1.28155), (95, 1.95996), (99, 2.57583)):
            p, a, b, _ = media_ic(np.abs(z[m]) <= zg, bl)
            reg("1_ewma", "cobertura_banda", g, rg, jn, p, f"nivel={nivel}", a, b, nivel / 100, nm, ndias)
            reg("1_ewma", "furo_abaixo", g, rg, jn, (z[m] < -zg).mean(), f"nivel={nivel}",
                referencia=(1 - nivel / 100) / 2, n_obs=nm, n_dias=ndias)
            reg("1_ewma", "furo_acima", g, rg, jn, (z[m] > zg).mean(), f"nivel={nivel}",
                referencia=(1 - nivel / 100) / 2, n_obs=nm, n_dias=ndias)
            reg("1_ewma", "z_empirico_necessario", g, rg, jn, np.quantile(np.abs(z[m]), nivel / 100),
                f"nivel={nivel}", referencia=zg, n_obs=nm, n_dias=ndias)


# ---------------------------------------------------------------- 2. stops e alvos
def primeiro_toque(cond):
    return np.where(cond.any(1), cond.argmax(1), H + 1)


def resultado(o, fo, fh, fl, fc, atr, k, m, h, ultimo):
    """devolve (alvo_antes, stop, retorno_bruto); stop no mesmo dia do alvo vence."""
    sp, ap = o - k * atr, o + m * atr
    ts = primeiro_toque(fl[:, :h] <= sp[:, None])
    ta = primeiro_toque(fh[:, :h] >= ap[:, None])
    stop = (ts < h) & (ts <= ta)
    alvo = (ta < h) & (ta < ts)
    ret = fc[np.arange(len(o)), np.minimum(ultimo, h - 1)] / o - 1
    i = np.where(stop)[0]
    ret[i] = np.minimum(sp[i], fo[i, ts[i]]) / o[i] - 1          # gap abaixo do stop executa na abertura
    i = np.where(alvo)[0]
    ret[i] = ap[i] / o[i] - 1
    return alvo, stop, ret


def nulo_passeio(n=120_000, passos=96, semente=1):
    """passeio aritmético sem tendência; ATR = amplitude média de um dia."""
    rng = np.random.default_rng(semente)
    hs, ls, cs = [], [], []
    for _ in range(12):
        nb = n // 12
        nivel = np.zeros(nb, np.float32)
        hh, ll, cc = (np.empty((nb, H), np.float32) for _ in range(3))
        for dia in range(H):
            p = rng.standard_normal((nb, passos), dtype=np.float32) / math.sqrt(passos)
            p = p.cumsum(1) + nivel[:, None]
            hh[:, dia] = np.maximum(p.max(1), nivel)
            ll[:, dia] = np.minimum(p.min(1), nivel)
            nivel = p[:, -1]
            cc[:, dia] = nivel
        hs.append(hh), ls.append(ll), cs.append(cc)
    hh, ll, cc = map(np.concatenate, (hs, ls, cs))
    atr = float((hh[:, 0] - ll[:, 0]).mean())
    return hh / atr, ll / atr, cc / atr


def stops_alvos(d, fut):
    nh, nl, nc = nulo_passeio()
    nulo = {}
    nn = len(nh)
    for h in HS:
        for k in KS:
            ts = primeiro_toque(nl[:, :h] <= -k)
            nulo[("toque", h, k)] = (ts < h).mean()
            for m in MS:
                ta = primeiro_toque(nh[:, :h] >= m)
                nulo[("alvo", h, k, m)] = ((ta < h) & (ta < ts)).mean()
                nulo[("stop", h, k, m)] = ((ts < h) & (ts <= ta)).mean()

    o = fut["open"][:, 0].astype(float)
    atr = d.atr.values.astype(float)
    ndisp = np.isfinite(fut["close"]).sum(1)
    # série cortada pelo fim dos dados: descarta; cortada por retirada: mantém o observado
    ultima_data = d.groupby("serie").ts.transform("max").values
    cortada_dados = ultima_data >= np.datetime64("2025-12-28")
    base = np.isfinite(o) & np.isfinite(atr) & (atr > 0)
    for h in HS:
        valido = base & ((ndisp >= h) | ~cortada_dados)
        for g, rg, jn, m_ in celulas(d, valido, horizonte=h):
            idx = np.where(m_)[0]
            if len(idx) < 100:
                continue
            oo, at = o[idx], atr[idx]
            fo, fh, fl, fc = (fut[x][idx, :h].astype(float) for x in ("open", "high", "low", "close"))
            ult = np.maximum(ndisp[idx], 1) - 1
            bl = d.bloco.values[idx]
            ndias = len(np.unique(d.ts.values[idx]))
            cus = 2 * CUSTO_LADO[g]
            a = at / oo
            mae = (oo - np.nanmin(fl, 1)) / at
            mfe = (np.nanmax(fh, 1) - oo) / at
            for q in (50, 75, 90):
                reg("2_excursao", "queda_maxima_em_atr", g, rg, jn, np.percentile(mae, q), f"h={h};percentil={q}", n_obs=len(idx), n_dias=ndias)
                reg("2_excursao", "alta_maxima_em_atr", g, rg, jn, np.percentile(mfe, q), f"h={h};percentil={q}", n_obs=len(idx), n_dias=ndias)
            for k in KS:
                p, lo, hi, _ = media_ic(mae >= k, bl)
                reg("2_stop", "prob_tocar_stop", g, rg, jn, p, f"k={k};h={h}", lo, hi, nulo[("toque", h, k)], len(idx), ndias)
                p2, lo, hi, _ = media_ic(mfe >= k, bl)
                reg("2_stop", "prob_tocar_espelho_acima", g, rg, jn, p2, f"k={k};h={h}", lo, hi, nulo[("toque", h, k)], len(idx), ndias)
                for m in MS:
                    alvo, stop, ret = resultado(oo, fo, fh, fl, fc, at, k, m, h, ult)
                    prm = f"k={k};m={m};h={h}"
                    p, lo, hi, _ = media_ic(alvo, bl)
                    reg("2_alvo", "prob_alvo_antes_do_stop", g, rg, jn, p, prm, lo, hi, nulo[("alvo", h, k, m)], len(idx), ndias)
                    reg("2_alvo", "prob_stop_antes", g, rg, jn, stop.mean(), prm, referencia=nulo[("stop", h, k, m)], n_obs=len(idx), n_dias=ndias)
                    res = alvo | stop
                    if res.sum() > 50:
                        p, lo, hi, _ = media_ic(alvo[res], bl[res])
                        den = nulo[("alvo", h, k, m)] + nulo[("stop", h, k, m)]
                        pn = nulo[("alvo", h, k, m)] / den if den else np.nan
                        reg("2_alvo", "acerto_entre_resolvidos", g, rg, jn, p, prm, lo, hi, pn, int(res.sum()), ndias)
                        med = np.median(a)
                        emp = (k * med + cus) / ((k + m) * med)
                        reg("2_alvo", "acerto_minimo_empate", g, rg, jn, emp, prm, referencia=k / (k + m), n_obs=len(idx), n_dias=ndias)
                    liq = ret - cus
                    e, lo, hi, se = media_ic(liq, bl)
                    reg("2_expectativa", "retorno_liquido_medio_pct", g, rg, jn, e * 100, prm, lo * 100, hi * 100, -cus * 100, len(idx), ndias)
                    r_ = liq / (k * a)
                    e, lo, hi, _ = media_ic(np.clip(r_, -20, 20), bl)
                    reg("2_expectativa", "resultado_medio_em_R", g, rg, jn, e, prm, lo, hi, n_obs=len(idx), n_dias=ndias)


# ---------------------------------------------------------------- 3. custo relativo
def custo(d, fut):
    o = fut["open"][:, 0].astype(float)
    atrp = (d.atr / d.close).values
    for g, rg, jn, m in celulas(d, np.isfinite(atrp) & (atrp > 0) & np.isfinite(o)):
        if m.sum() < 100:
            continue
        cus = 2 * CUSTO_LADO[g]
        reg("3_custo", "custo_ida_volta_sobre_atr", g, rg, jn, np.median(cus / atrp[m]), n_obs=int(m.sum()))
        reg("3_custo", "custo_sobre_atr_p90", g, rg, jn, np.percentile(cus / atrp[m], 90), n_obs=int(m.sum()))
    movs = {}
    for h in range(1, H + 1):
        mv = np.abs(fut["close"][:, h - 1].astype(float) / o - 1)
        for g, rg, jn, m in celulas(d, np.isfinite(mv), horizonte=h):
            if m.sum() < 100:
                continue
            x = np.median(mv[m])
            movs.setdefault((g, rg, jn), {})[h] = x
            reg("3_custo", "movimento_abs_mediano_pct", g, rg, jn, x * 100, f"h={h}", n_obs=int(m.sum()))
    for (g, rg, jn), v in movs.items():
        cus = 2 * CUSTO_LADO[g]
        for lim in (.10, .20):
            ok = [h for h, x in v.items() if cus / x < lim]
            reg("3_custo", "horizonte_minimo_dias", g, rg, jn, min(ok) if ok else np.nan,
                f"custo<{int(lim*100)}%_do_movimento (vazio = mais de 30 dias)")


# ---------------------------------------------------------------- 4. BTC
def ligacao_btc(d, fut):
    base = np.isfinite(d.beta60.values) & np.isfinite(d.corr60.values)
    for jn, (i, f) in JANELAS.items():
        for g in GRUPOS:
            mg = d.meme if g == "memes" else d.grupo == g
            for rg in REGIMES[:3]:
                m = base & mg.values & ((d.ts >= i) & (d.ts <= f)).values & (d.moeda != "BTC").values
                if rg != "todos":
                    m &= d.acima50.astype(float).values == (1 if rg == "btc_acima_mm50" else 0)
                if m.sum() < 100:
                    continue
                x = d[m]
                for med, v in (("beta60_mediano", x.beta60), ("correlacao60_mediana", x.corr60),
                               ("fracao_risco_de_mercado_R2", x.corr60 ** 2)):
                    reg("4_btc", med, g, rg, jn, v.median(), n_obs=int(m.sum()))
    # dias de queda do BTC > 5%
    btc = d[d.moeda == "BTC"].set_index("ts").close
    rbtc = btc / btc.shift() - 1
    prox = d.groupby("serie")
    ant = prox[["grupo", "meme"]].shift()                 # classificação conhecida antes da queda
    r_dia = d.close / prox.close.shift() - 1
    o = fut["open"][:, 0].astype(float)
    r7 = fut["close"][:, 6].astype(float) / o - 1          # compra na abertura seguinte, 7 dias
    crash = d.ts.isin(rbtc[rbtc < -.05].index).values
    for jn, (i, f) in JANELAS.items():
        mj = ((d.ts >= i) & (d.ts <= f)).values
        dias = rbtc[(rbtc < -.05) & (rbtc.index >= i) & (rbtc.index <= f)]
        reg("4_btc", "dias_btc_cai_mais_5pct", "btc", "todos", jn, len(dias))
        reg("4_btc", "retorno_btc_medio_nesses_dias_pct", "btc", "todos", jn, dias.mean() * 100)
        for g in GRUPOS:
            mg = (ant.meme == True).values if g == "memes" else (ant.grupo == g).values
            m = mj & mg & (d.moeda != "BTC").values
            mc = m & crash & r_dia.notna().values
            if mc.sum() < 20:
                continue
            for med, y, mm, mb in (("retorno_no_dia_da_queda_pct", r_dia.values, mc, m & r_dia.notna().values),
                                   ("retorno_7d_seguintes_pct", r7, mc & np.isfinite(r7), m & np.isfinite(r7))):
                bl = d.bloco.values[mm]
                e, lo, hi, _ = media_ic(y[mm] * 100, bl)
                reg("4_btc", med, g, "todos", jn, e, "media", lo, hi, y[mb].mean() * 100, int(mm.sum()), len(np.unique(d.ts.values[mm])))
                reg("4_btc", med, g, "todos", jn, np.median(y[mm]) * 100, "mediana", referencia=np.median(y[mb]) * 100, n_obs=int(mm.sum()))
            reg("4_btc", "fracao_cai_mais_que_btc_no_dia", g, "todos", jn,
                (r_dia.values[mc] < d.ts[mc].map(rbtc).values).mean(), n_obs=int(mc.sum()))
    # drawdown do índice de pesos iguais (rebalanceado por dia)
    for g in GRUPOS + ["btc"]:
        if g == "btc":
            serie = rbtc
        else:
            mg = (ant.meme == True) if g == "memes" else (ant.grupo == g)
            serie = r_dia[mg].groupby(d.ts[mg]).mean()
        for jn, (i, f) in JANELAS.items():
            s = serie[(serie.index >= i) & (serie.index <= f)].dropna()
            eq = (1 + s).cumprod()
            pico = np.maximum(eq.cummax(), 1)
            dd = eq / pico - 1
            fundo = dd.idxmin()
            alvo = pico[fundo]
            rec = eq[fundo:][eq[fundo:] >= alvo]
            reg("4_dd", "drawdown_max_indice_pct", g, "todos", jn, dd.min() * 100)
            reg("4_dd", "dias_fundo_ate_recuperar", g, "todos", jn, (rec.index[0] - fundo).days if len(rec) else np.nan,
                f"fundo={fundo.date()} (vazio = não recuperou na janela)")
            reg("4_dd", "retorno_total_indice_pct", g, "todos", jn, (eq.iloc[-1] - 1) * 100)


# ---------------------------------------------------------------- 5. sobrevivência e drawdown por moeda
def sobrevivencia(d):
    info = {}
    for s, x in d.groupby("serie", sort=False):
        info[s] = (x.ts.values, x.close.values.astype(float), x.moeda.iat[0])
    mensal = d[d.ts.dt.day == 1]
    for tipo in ("primeira_entrada", "foto_mensal"):
        for g in GRUPOS:
            mg = d.meme if g == "memes" else d.grupo == g
            if tipo == "primeira_entrada":
                coorte = d[mg].drop_duplicates("moeda")
            else:
                coorte = mensal[mg.loc[mensal.index]]
            res = []
            for serie, t0, p0 in zip(coorte.serie, coorte.ts.values, coorte.close.values):
                ts, c, moeda = info[serie]
                i0 = np.searchsorted(ts, t0)
                for anos in (1, 2):
                    fim = t0 + np.timedelta64(365 * anos, "D")
                    if fim > np.datetime64(FIM):
                        continue
                    i1 = np.searchsorted(ts, fim, "right")
                    cam = c[i0:i1]
                    saiu = ts[-1] < fim and ts[-1] < np.datetime64("2025-12-28")
                    retirada = bool(saiu and moeda not in RENOMEADAS)
                    troca = bool(saiu and moeda in RENOMEADAS)
                    perdeu = bool(cam.min() <= .1 * p0)
                    pico = np.maximum.accumulate(cam)
                    dd = cam / pico - 1
                    j = dd.argmin()
                    depois = c[i0 + j:]
                    rec = np.where(depois >= pico[j])[0]
                    res.append((t0, anos, moeda, retirada, perdeu, retirada or perdeu, cam[-1] / p0 <= .1,
                                cam[-1] / p0 - 1, dd.min(), rec[0] if len(rec) else np.nan, troca))
            r = pd.DataFrame(res, columns="t0 anos moeda retirada tocou90 ruina fim90 ret dd rec troca".split())
            for jn, (i, f) in JANELAS.items():
                for anos in (1, 2):
                    x = r[(r.anos == anos) & (r.t0 >= i) & (r.t0 <= f)]
                    if tipo == "foto_mensal":
                        x = x[~x.troca]
                    if len(x) < 5:
                        continue
                    prm = f"anos={anos};coorte={tipo}"
                    n, nm = len(x), x.moeda.nunique()
                    for med, v in (("frac_retirada", x.retirada.mean()), ("frac_tocou_queda_90pct", x.tocou90.mean()),
                                   ("frac_retirada_ou_queda_90pct", x.ruina.mean()), ("frac_termina_com_perda_90pct", x.fim90.mean()),
                                   ("retorno_mediano_pct", x.ret.median() * 100), ("drawdown_mediano_pct", x.dd.median() * 100),
                                   ("frac_recuperou_pico_ate_2025", x.rec.notna().mean()),
                                   ("dias_mediano_recuperacao_dos_que_recuperaram", x.rec.median())):
                        ci = (np.nan, np.nan)
                        if med.startswith("frac"):           # Wilson sobre moedas distintas (conservador)
                            den = 1 + 3.8416 / nm
                            c_ = (v + 1.9208 / nm) / den
                            w = 1.96 * math.sqrt(v * (1 - v) / nm + .9604 / nm ** 2) / den
                            ci = (c_ - w, c_ + w)
                        reg("5_sobrevivencia", med, g, "todos", jn, v, prm, *ci, n_obs=n, n_dias=nm)


# ---------------------------------------------------------------- 6. intradiário
def intradia(d):
    cls = d[["ts", "moeda", "grupo", "meme", "atr", "close", "acima50"]].copy()
    cls["dia"] = cls.ts + pd.Timedelta(days=1)          # o que se sabia antes de o dia começar
    cls = cls.rename(columns={"close": "close_d"})
    partes = []
    for f in sorted((DADOS / "flow").glob("*_1h.csv")):
        moeda = f.name.split("USDT")[0]
        x = pd.read_csv(f, usecols=["ts", "open", "high", "low", "close", "quote_volume"])
        x["ts"] = pd.to_datetime(x.ts, utc=True, format="ISO8601").dt.tz_localize(None).dt.floor("h")
        x = x.drop_duplicates("ts")
        x = x[(x.ts >= "2020-01-01") & (x.ts < "2026-01-01")].copy()
        x["dia"] = x.ts.dt.normalize()
        x["hora"] = x.ts.dt.hour
        x["moeda"] = moeda
        g = x.groupby("dia")
        tot = g.quote_volume.transform("sum")
        x["pvol"] = (x.quote_volume / tot).where(g.ts.transform("size") == 24)
        for h in (1, 4, 8, 12):
            x[f"mov{h}"] = (x.close.shift(1 - h) / x.open - 1).abs().where(x.ts.shift(1 - h) - x.ts == pd.Timedelta(hours=h - 1))
        x["min4"] = x.low[::-1].rolling(4).min()[::-1]
        partes.append(x)
    x = pd.concat(partes, ignore_index=True)
    x = x.merge(cls.drop(columns=["ts"]), on=["dia", "moeda"], how="inner")
    x["amp"] = (x.high - x.low) / x.open * 100
    x["ret_abs"] = (x.close / x.open - 1).abs() * 100
    x["pavio"] = (x.open - x.low) / x.open * 100
    atrp = x.atr / x.close_d * 100
    x["pavio_atr"] = x.pavio / atrp
    x["pavio4_atr"] = (x.open - x.min4) / x.open * 100 / atrp
    x["bloco"] = x.dia.dt.year * 12 + x.dia.dt.month - 2017 * 12
    for jn, (i, f) in JANELAS.items():
        xj = x[(x.dia >= i) & (x.dia <= f)]
        conj = {"grandes": xj[xj.grupo == "grandes"], "medias": xj[xj.grupo == "medias"], "memes": xj[xj.meme],
                "pequenas": xj[xj.grupo == "pequenas"], "23_moedas": xj, "btc": xj[xj.moeda == "BTC"]}
        for g, y in conj.items():
            if len(y) < 1000:
                continue
            for rg, yy in (("todos", y), ("btc_acima_mm50", y[y.acima50 == True]), ("btc_abaixo_mm50", y[y.acima50 == False])):
                por = yy.groupby("hora")
                for h, v in por.amp.median().items():
                    brt = f"hora_utc={h:02d};hora_brasilia={(h - 3) % 24:02d}"
                    reg("6_hora", "amplitude_mediana_pct", g, rg, jn, v, brt)
                for h, v in por.ret_abs.median().items():
                    reg("6_hora", "retorno_abs_mediano_pct", g, rg, jn, v, f"hora_utc={h:02d};hora_brasilia={(h - 3) % 24:02d}")
                for h, v in por.pvol.mean().items():
                    reg("6_hora", "fracao_volume_do_dia", g, rg, jn, v, f"hora_utc={h:02d};hora_brasilia={(h - 3) % 24:02d}", referencia=1 / 24)
                z = yy[(yy.hora == 0) & np.isfinite(yy.pavio_atr)]
                if len(z) < 100:
                    continue
                for med, col in (("pavio_1a_hora_pct", "pavio"), ("pavio_1a_hora_em_atr", "pavio_atr"), ("pavio_4h_em_atr", "pavio4_atr")):
                    for q in (50, 75, 90, 95, 99):
                        reg("6_pavio", med, g, rg, jn, z[col].quantile(q / 100), f"percentil={q}", n_obs=len(z), n_dias=z.dia.nunique())
                for k in (0.5, 1, 1.5, 2):
                    p, lo, hi, _ = media_ic(z.pavio_atr >= k, z.bloco.values)
                    reg("6_pavio", "prob_stop_tocado_na_1a_hora", g, rg, jn, p, f"k={k}", lo, hi, n_obs=len(z), n_dias=z.dia.nunique())
            for h in (1, 4, 8, 12):
                v = y[f"mov{h}"].median()
                cus = 2 * CUSTO_LADO.get(g, .0015)
                reg("3_custo", "movimento_abs_mediano_pct_intradia", g, "todos", jn, v * 100, f"horas={h}")
                reg("3_custo", "custo_sobre_movimento_intradia", g, "todos", jn, cus / v, f"horas={h}")


# ---------------------------------------------------------------- descobertas falsas
def benjamini_hochberg(tab, q=0.10):
    """testa retorno BRUTO (antes de custo) != 0 em todas as células de expectativa; BH a 10%."""
    e = tab[(tab.medida == "retorno_liquido_medio_pct")].dropna(subset=["ic95_inf", "ic95_sup"]).copy()
    e["se"] = (e.ic95_sup - e.ic95_inf) / 3.92
    e = e[e.se > 0]
    bruto = e.valor - e.referencia
    e["p"] = [math.erfc(abs(v / s) / math.sqrt(2)) for v, s in zip(bruto, e.se)]
    p = np.sort(e.p.values)
    ok = np.where(p <= q * np.arange(1, len(p) + 1) / len(p))[0]
    corte = p[ok[-1]] if len(ok) else 0.0
    sig = e.p <= corte
    w = e.assign(sig=sig).pivot_table(index=["mercado", "regime_btc", "parametros"], columns="janela",
                                      values=["valor", "sig"], aggfunc="first")
    pos = (w[("valor", "descoberta")] > 0) & (w[("valor", "validacao")] > 0)
    pos_sig = pos & (w[("sig", "descoberta")] == True) & (w[("sig", "validacao")] == True)
    res = {"celulas_testadas": len(e), "significativas_desc_positivas": int((sig & (e.janela == "descoberta") & (bruto > 0)).sum()),
           "significativas_desc_negativas": int((sig & (e.janela == "descoberta") & (bruto < 0)).sum()),
           "significativas_val_positivas": int((sig & (e.janela == "validacao") & (bruto > 0)).sum()),
           "significativas_val_negativas": int((sig & (e.janela == "validacao") & (bruto < 0)).sum()),
           "combinacoes_nas_duas_janelas": len(w), "liquido_positivo_nas_duas": int(pos.sum()),
           "positivo_e_significativo_nas_duas": int(pos_sig.sum())}
    pd.Series(res).to_csv(OUT / "descobertas_falsas.csv", header=["valor"], index_label="item")


# ---------------------------------------------------------------- tamanho de posição
def tamanho(tab):
    f = tab[(tab.medida == "atr14_pct") & (tab.regime_btc == "todos")]
    linhas = []
    risco = {"grandes": [1.0], "medias": [1.0, 0.5], "pequenas": [0.5], "memes": [0.5]}
    for g, rs in risco.items():
        for jn in JANELAS:
            for q in (10, 50, 90):
                a = f[(f.mercado == g) & (f.janela == jn) & (f.parametros == f"percentil={q}")].valor
                if a.empty:
                    continue
                for k in (1, 1.5, 2, 3):
                    perda = k * a.iat[0] / 100 + 2 * CUSTO_LADO[g]
                    for r in rs:
                        for cap in (87.6, 265.0, 5000.0):
                            pos = r / 100 * cap / perda
                            frac = pos / cap
                            linhas.append(dict(mercado=g, janela=jn, percentil_atr=q, atr_pct=round(a.iat[0], 2), stop_atr=k,
                                               distancia_stop_pct=round(k * a.iat[0], 2), risco_pct=r, capital_usdt=cap,
                                               posicao_usdt=round(pos, 2), fracao_capital=round(frac, 3),
                                               abaixo_minimo_5=pos < 5, acima_30pct=frac > .30, acima_10pct_meme=(g == "memes") and frac > .10))
    pd.DataFrame(linhas).to_csv(OUT / "tamanho_posicao.csv", index=False)


def main():
    d, fut = montar()
    print("linhas", len(d), "series", d.serie.nunique(), "moedas", d.moeda.nunique())
    for jn, (i, f) in JANELAS.items():
        x = d[(d.ts >= i) & (d.ts <= f)]
        for g in GRUPOS:
            y = x[x.meme] if g == "memes" else x[x.grupo == g]
            reg("0_amostra", "moedas_distintas", g, "todos", jn, y.moeda.nunique(), n_obs=len(y), n_dias=y.ts.nunique())
    for fn in (faixa_e_ewma, stops_alvos, custo, ligacao_btc):
        fn(d, fut)
        print(fn.__name__, len(LINHAS), flush=True)
    sobrevivencia(d)
    intradia(d)
    tab = pd.DataFrame(LINHAS)
    tab.to_csv(OUT / "tabela.csv", index=False, float_format="%.6g")
    tamanho(tab)
    benjamini_hochberg(tab)
    print("total", len(tab))


if __name__ == "__main__":
    main()
