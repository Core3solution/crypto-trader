"""Frente carry de funding neutro. Uso:
    python research/carry/run.py            # tudo (descoberta + validação das candidatas fixas)
    python research/carry/run.py descoberta # só a janela 2020-2023 (exploração)
Saída: texto em stdout e CSVs em research/carry/out/.
"""
from __future__ import annotations
import sys, itertools
from pathlib import Path
import numpy as np
import pandas as pd
import lib
from lib import c

OUT = Path(__file__).parent / "out"; OUT.mkdir(exist_ok=True)
pd.set_option("display.width", 250); pd.set_option("display.max_columns", 40); pd.set_option("display.max_rows", 400)
DISC, VAL = c.DISCOVERY, c.VALIDATION
ONLY_DISC = len(sys.argv) > 1 and sys.argv[1].startswith("desc")
S_SPLIT, BAND = 0.60, 0.25          # divisão spot/margem e banda de rebalanceamento (fixadas na descoberta)

NO_MEME = [x for x in lib.SYMS if x not in c.MEMES]
# Candidatas FIXAS (escolhidas só com 2020-2023). Só estas (+ passivo de referência) veem a validação.
CANDS = {
    "A_seletivo": dict(L=30, N=3, enter=0.0, exit_=-0.05, universe=NO_MEME),
    "B_passivo_BTC_ETH": dict(passive=["BTCUSDT", "ETHUSDT"]),
}


def avail(pan):
    return pan["S0"].notna() & pan["P0"].notna() & pan["F"].notna().rolling(3, min_periods=1).max().shift(1).fillna(0).astype(bool)


def run_variant(pan, span, L=14, N=3, enter=0.1, exit_=0.0, s=S_SPLIT, band=BAND, delay=0, passive=None,
                universe=None, H=None, **kw):
    i0, i1 = lib.span_idx(pan, span)
    av = avail(pan)
    if universe is not None:
        av = av & pd.Series([x in universe for x in lib.SYMS], index=lib.SYMS)
    if H is None:
        if passive is not None:
            H = (av & pd.Series([x in passive for x in lib.SYMS], index=lib.SYMS)).to_numpy()
            slots = None
        else:
            sig = lib.signal(pan, L).shift(delay)
            H = lib.select(sig.iloc[i0:i1 + 1], av.iloc[i0:i1 + 1], N, enter, exit_)
            H = np.vstack([np.zeros((i0, H.shape[1]), bool), H, np.zeros((len(av) - i1 - 1, H.shape[1]), bool)])
            slots = N
    else:
        slots = N
    res = lib.account(pan, H, s=s, band=band, slots=slots, i0=i0, i1=i1, **kw)
    res["H"] = H[i0:i1]
    return res


def trades_from_H(H):
    """Lista (entrada, saída, moeda) a partir da matriz de posições."""
    out = []
    for j in range(H.shape[1]):
        x = np.r_[0, H[:, j].astype(int), 0]; d = np.diff(x)
        for a, b in zip(np.where(d == 1)[0], np.where(d == -1)[0]):
            out.append((a, b, j))
    return out


def shuffle_H(H, av, rng):
    """Mesmas datas de entrada/saída, moeda aleatória (disponível e livre)."""
    H2 = np.zeros_like(H)
    for a, b, _ in sorted(trades_from_H(H)):
        free = np.where(av[a] & ~H2[a:b].any(axis=0))[0]
        if len(free):
            H2[a:b, rng.choice(free)] = True
    return H2


def q1_passivo(pan, span, tag):
    print(f"\n=== Q1 carry passivo por moeda e ano [{tag}] (% do NOCIONAL, sempre montado; custo 2 lados/ano descontado) ===")
    S0, P0, FP = pan["S0"], pan["P0"], pan["FP"]
    fund = (FP / S0)
    basis = ((S0.shift(-1) - S0) - (P0.shift(-1) - P0)) / S0
    ok = S0.notna() & P0.notna() & S0.shift(-1).notna()
    tot = (fund.fillna(0) + basis).where(ok)
    w = c.window(tot, span)
    yr = w.groupby(w.index.year).sum(min_count=200) * 100
    net = yr.sub(2 * pan["cost"] * 100, axis=1)
    f_y = c.window(fund.where(ok), span); f_y = f_y.groupby(f_y.index.year).sum(min_count=200) * 100
    b_y = c.window(basis.where(ok), span); b_y = b_y.groupby(b_y.index.year).sum(min_count=200) * 100
    t = net.T.round(1); t["media"] = t.mean(axis=1).round(1)
    print("Líquido (funding + variação da base - custo de montar e desmontar uma vez no ano):")
    print(t.to_string())
    print("Média entre moedas por ano: líquido", net.mean(axis=1).round(1).to_dict(), "| funding bruto", f_y.mean(axis=1).round(1).to_dict(),
          "| base", b_y.mean(axis=1).round(2).to_dict())
    print("Fração de dias com funding diário negativo, por ano (média entre moedas):",
          (c.window(pan["F"], span) < 0).where(c.window(pan["F"], span).notna()).groupby(c.window(pan["F"], span).index.year).mean().mean(axis=1).round(2).to_dict())
    t.to_csv(OUT / f"q1_passivo_{tag}.csv")
    # pior mês e drawdown por moeda (por nocional, com base marcada a mercado)
    m = w.resample("ME").sum(min_count=20)
    eq = w.fillna(0).cumsum()
    dd = (eq - eq.cummax()).min()
    print("Pior mês por moeda (% nocional):", (m.min() * 100).round(1).to_dict())
    print("Pior drawdown por moeda (% nocional, soma simples):", (dd * 100).round(1).to_dict())


def q2_persistencia(pan, span, tag):
    print(f"\n=== Q2a persistência do funding [{tag}]: correlação de postos (Spearman) entre funding médio passado (L dias) e futuro (H dias) ===")
    F = pan["F"]
    rows = []
    for L in (3, 7, 14, 30):
        past = c.window(lib.signal(pan, L), span)
        for Hh in (7, 14, 30):
            fut = c.window((F.rolling(Hh, min_periods=Hh).mean() * 365).shift(-(Hh - 1)), span)
            ok = past.notna() & fut.notna()
            cs = past.where(ok).rank(axis=1).corrwith(fut.where(ok).rank(axis=1), axis=1)  # transversal por dia
            ts = past.where(ok).rank().corrwith(fut.where(ok).rank())                       # temporal por moeda
            pm = past.where(ok).mean(axis=1); fm = fut.where(ok).mean(axis=1)
            # previsão vale o custo? funding futuro realizado (H dias, não anualizado) quando sinal > 15% a.a.
            hi = past > 0.15
            real = (fut.where(hi & ok) * Hh / 365).stack()
            rows.append(dict(L=L, H=Hh, corr_transversal=cs.mean(), corr_temporal=ts.mean(),
                             corr_mercado=pm.rank().corr(fm.rank()),
                             fut_aa_se_sinal_gt15=fut.where(hi & ok).stack().mean(),
                             pct_fut_cobre_custo=(real > 0.005).mean(), n=int(hi.sum().sum())))
    t = pd.DataFrame(rows).round(3); print(t.to_string(index=False)); t.to_csv(OUT / f"q2_persistencia_{tag}.csv", index=False)


GRID = [dict(L=L, N=N, enter=e, exit_=x) for L in (3, 7, 14, 30) for N in (2, 3, 5)
        for e in (0.0, 0.10, 0.15, 0.25) for x in (-0.05, 0.0, 0.05) if x < e or (e == 0 and x <= 0)]


def q2_grade(pan):
    print(f"\n=== Q2b grade do carry seletivo [descoberta], s={S_SPLIT}, banda={BAND} ({len(GRID)} variantes) ===")
    rows = []
    for g in GRID:
        r = run_variant(pan, DISC, **g)
        st = lib.summarize(r); by = (c.by_year(r["ret"]) * 100).round(1)
        rows.append({**g, **st, **{f"y{y}": v for y, v in by.items()}})
    t = pd.DataFrame(rows).round(2)
    t.to_csv(OUT / "q2_grade_descoberta.csv", index=False)
    print(t.sort_values("sharpe", ascending=False).to_string(index=False))
    print("\nMédia de CAGR% por parâmetro (robustez):")
    for p in ("L", "N", "enter", "exit_"):
        print(p, t.groupby(p)[["cagr%", "sharpe", "mdd%", "giro/ano", "custo%/ano"]].mean().round(2).to_dict("index"))
    return t


def q3_margem(pan, span, tag):
    print(f"\n=== Q3 risco de margem [{tag}] ===")
    P0, PH = c.window(pan["S0"], span), c.window(pan["SH"], span)   # spot = proxy do preço de marcação
    mm = 0.025
    print("Limite de liquidação SEM rebalancear: P/P_entrada > (1/s)/(1+mm), mm=2,5% (conservador):",
          {s: round((1 / s) / (1 + mm) - 1, 3) for s in (0.5, 0.6, 0.667, 0.75, 0.8, 0.9)})
    rows = []
    for Hd in (7, 30, 90, 365):
        runup = (PH[::-1].rolling(Hd, min_periods=1).max()[::-1] / P0 - 1)   # alta máxima nos próximos Hd dias
        for s in (0.5, 0.6, 0.667, 0.75, 0.8, 0.9):
            thr = (1 / s) / (1 + mm) - 1
            hit = (runup > thr).where(runup.notna())
            rows.append(dict(dias=Hd, s=s, alta_limite=thr, pct_entradas_liquidadas=hit.stack().mean(),
                             pior_moeda=hit.mean().idxmax(), pct_pior=hit.mean().max(), btc=hit["BTCUSDT"].mean(), eth=hit["ETHUSDT"].mean()))
    t = pd.DataFrame(rows).round(3); print(t.to_string(index=False)); t.to_csv(OUT / f"q3_margem_{tag}.csv", index=False)
    d1 = (PH / P0 - 1)
    print("Pavios do PERP (último preço, não liquida mas aciona stop): maior máx/abertura do dia:", (c.window(pan["PHraw"] / pan["P0"] - 1, span).max() * 100).round(0).to_dict())
    print("Maior alta em 1 dia (máx/abertura 01:00), por moeda:", (d1.max() * 100).round(0).to_dict())
    print("Maior alta dentro de UMA barra de 1h do perp, por moeda:", (c.window(pan["S1h"], span).max() * 100).round(0).to_dict())
    print("Dias com alta intradiária > 25% (todas as moedas):", int((d1 > 0.25).sum().sum()), "| > 40%:", int((d1 > 0.40).sum().sum()),
          "| barras de 1h > 20% (dias):", int((c.window(pan["S1h"], span) > 0.20).sum().sum()))


def q3_split(pan, span, tag, base):
    print(f"\n=== Q3b divisão s e banda no portfólio candidato [{tag}] ({base}) ===")
    rows = []
    for s, band in itertools.product((0.5, 0.6, 0.667, 0.75, 0.8), (0.10, 0.25, 0.40, np.inf)):
        r = run_variant(pan, span, s=s, band=band, **base); st = lib.summarize(r)
        rows.append(dict(s=s, banda=band, **{k: st[k] for k in ("cagr%", "sharpe", "mdd%", "pior_mes%", "giro/ano", "custo%/ano", "expo", "mr_min")},
                         dias_mr_lt_10=int((r["mr"] < 0.10).sum()), dias_liq=int((r["mr"] < 0.025).sum())))
    t = pd.DataFrame(rows).round(3); print(t.to_string(index=False)); t.to_csv(OUT / f"q3_split_{tag}.csv", index=False)


def q5_direcional(pan, span, tag):
    print(f"\n=== Q5 funding extremo como sinal contrário [{tag}] (retorno spot futuro, abertura 01:00; excesso = menos a média das moedas no mesmo dia) ===")
    S0 = pan["S0"]
    rows = []
    for L in (1, 3, 7):
        sig = c.window(lib.signal(pan, L), span)
        for Hd in (1, 3, 7):
            fwd = c.window(S0.shift(-Hd) / S0 - 1, span)
            exc = fwd.sub(fwd.mean(axis=1), axis=0)
            for name, m in (("<-30%aa", sig < -0.30), ("-30..0", (sig >= -0.30) & (sig < 0)), ("0..15", (sig >= 0) & (sig < 0.15)),
                            ("15..50", (sig >= 0.15) & (sig < 0.5)), ("50..100", (sig >= 0.5) & (sig < 1.0)), (">100%aa", sig >= 1.0)):
                x = fwd.where(m).stack().dropna(); e = exc.where(m).stack().dropna()
                ndays = int(m.any(axis=1).sum())
                # t aproximado por dia (média transversal diária) para não inflar com moedas correlacionadas
                dm = exc.where(m).mean(axis=1).dropna()[::Hd]
                rows.append(dict(L=L, H=Hd, faixa=name, n=len(x), dias=ndays, ret_medio=x.mean() * 100, mediana=x.median() * 100,
                                 excesso=e.mean() * 100, t_excesso=dm.mean() / dm.std() * np.sqrt(len(dm)) if len(dm) > 5 else np.nan,
                                 pct_pos=(x > 0).mean()))
    t = pd.DataFrame(rows).round(2); print(t.to_string(index=False)); t.to_csv(OUT / f"q5_direcional_{tag}.csv", index=False)


def sanidade(pan, span, tag, base, nshuf=200):
    print(f"\n=== Sanidade [{tag}] {base} ===")
    r0 = run_variant(pan, span, **base); print("base      ", {k: round(v, 2) for k, v in lib.summarize(r0).items()})
    if "passive" in base:
        return
    r1 = run_variant(pan, span, delay=1, **base); print("atraso +1d", {k: round(v, 2) for k, v in lib.summarize(r1).items()})
    i0, i1 = lib.span_idx(pan, span); av = avail(pan).to_numpy()
    rng = np.random.default_rng(7); out = []
    Hfull = np.zeros_like(av); Hfull[i0:i1] = r0["H"]
    for _ in range(nshuf):
        H2 = shuffle_H(Hfull, av, rng)
        rr = lib.account(pan, H2, s=S_SPLIT, band=BAND, slots=base["N"], i0=i0, i1=i1)
        st = c.equity_stats(rr["ret"]); out.append((st["cagr"] * 100, st["sharpe"]))
    out = np.array(out); b = c.equity_stats(r0["ret"])
    print(f"embaralhado ({nshuf}x, mesmas datas, moeda aleatória): CAGR% média {out[:,0].mean():.2f} (p5 {np.percentile(out[:,0],5):.2f}, p95 {np.percentile(out[:,0],95):.2f});"
          f" Sharpe médio {out[:,1].mean():.2f}; fração de embaralhados >= base (CAGR): {(out[:,0] >= b['cagr']*100).mean():.2f}")
    print("vizinhança +-25% (CAGR%, Sharpe):")
    for p in ("L", "N", "enter", "exit_"):
        for f in (0.75, 1.25):
            g = dict(base); g[p] = max(1, round(base[p] * f)) if p in ("L", "N") else base[p] * f
            if g[p] == base[p]:
                g[p] = base[p] + ((1 if f > 1 else -1) if p in ("L", "N") else (0.05 if f > 1 else -0.05))
            st = lib.summarize(run_variant(pan, span, **g)); print(f"   {p}={g[p]:.3g}: {st['cagr%']:.2f}, {st['sharpe']:.2f}", end=" |")
        print()


def bench(pan, span):
    S = c.window(pan["S0"]["BTCUSDT"], span).dropna()
    return S.pct_change().dropna()


def final_table(pan):
    print("\n=== TABELA FINAL descoberta x validação (retorno sobre o CAPITAL TOTAL, s=%.2f, banda=%.2f) ===" % (S_SPLIT, BAND))
    rows = []
    spans = [("descoberta", DISC)] + ([] if ONLY_DISC else [("validacao", VAL)])
    for name, base in CANDS.items():
        for tag, span in spans:
            r = run_variant(pan, span, **base); st = lib.summarize(r)
            by = (c.by_year(r["ret"]) * 100).round(1).to_dict()
            m = (1 + r["ret"]).resample("ME").prod() - 1
            i0, i1 = lib.span_idx(pan, span)
            up = (pan["SH"] / pan["S0"] - 1).to_numpy()[i0:i1]
            print(f"{name} [{tag}]: dias com moeda em carteira subindo >20% no dia: {int(((up > 0.20) & r['H']).any(axis=1).sum())}; >30%: {int(((up > 0.30) & r['H']).any(axis=1).sum())};"
                  f" tempo médio em carteira por posição: {r['H'].sum() / max(len(trades_from_H(r['H'])), 1):.0f} dias; posições: {len(trades_from_H(r['H']))};"
                  f" moedas mais usadas: {pd.Series(r['H'].sum(axis=0), index=lib.SYMS).sort_values(ascending=False).head(6).to_dict()}")
            rows.append(dict(variante=name, janela=tag, **{k: round(v, 2) for k, v in st.items()}, meses_pos=f"{int((m > 0).sum())}/{len(m)}",
                             dias_mr_lt_10=int((r["mr"] < 0.10).sum()), por_ano=by))
            r["ret"].to_csv(OUT / f"ret_{name}_{tag}.csv")
            # versão com conta real: ordem mínima de 5 USDT
            r2 = run_variant(pan, span, min_order=c.MIN_ORDER_USDT, **base); st2 = lib.summarize(r2)
            rows.append(dict(variante=name + "+min5", janela=tag, **{k: round(v, 2) for k, v in st2.items()}, meses_pos="", dias_mr_lt_10=int((r2["mr"] < 0.10).sum()),
                             por_ano=(c.by_year(r2["ret"]) * 100).round(1).to_dict()))
    for tag, span in spans:
        b = bench(pan, span); st = c.equity_stats(b)
        rows.append(dict(variante="BTC comprar e segurar", janela=tag, **{"cagr%": round(st["cagr"] * 100, 1), "sharpe": round(st["sharpe"], 2),
                    "mdd%": round(st["max_drawdown"] * 100, 1), "pior_mes%": round(st["worst_month"] * 100, 1)}, por_ano=(c.by_year(b) * 100).round(0).to_dict()))
    t = pd.DataFrame(rows); print(t.to_string(index=False)); t.to_csv(OUT / "final.csv", index=False)


def main():
    pan = lib.build_panel()
    q1_passivo(pan, DISC, "descoberta")
    q2_persistencia(pan, DISC, "descoberta")
    q2_grade(pan)
    q3_margem(pan, DISC, "descoberta")
    q3_split(pan, DISC, "descoberta", CANDS["A_seletivo"])
    q5_direcional(pan, DISC, "descoberta")
    for name, base in CANDS.items():
        sanidade(pan, DISC, "descoberta", base)
    print("\n=== Referências só na descoberta (não vão à validação) ===")
    for nm, g in (("A com DOGE", dict(L=30, N=3, enter=0.0, exit_=-0.05)), ("passivo 18 moedas sem meme", dict(passive=NO_MEME)),
                  ("passivo só BTC", dict(passive=["BTCUSDT"])), ("passivo só ETH", dict(passive=["ETHUSDT"]))):
        r = run_variant(pan, DISC, **g); print(nm, {k: round(float(v), 2) for k, v in lib.summarize(r).items()}, (c.by_year(r["ret"]) * 100).round(1).to_dict())
    if not ONLY_DISC:
        q1_passivo(pan, VAL, "validacao")
        q2_persistencia(pan, VAL, "validacao")
        q3_margem(pan, VAL, "validacao")
        q5_direcional(pan, VAL, "validacao")
        sanidade(pan, VAL, "validacao", CANDS["A_seletivo"])
    final_table(pan)


if __name__ == "__main__":
    main()
