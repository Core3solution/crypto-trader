"""Frente PARES: roda tudo e grava as tabelas em research/pares/out/.

Uso: python research/pares/run.py            (descoberta de todas as variantes + validação da lista curta)
     python research/pares/run.py --so-descoberta
A validação (2024-2025) só é calculada para VALIDATION_SHORTLIST, fixada depois de olhar apenas a descoberta.
"""
from __future__ import annotations

import sys
import warnings
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
import h12  # noqa: E402
import lib  # noqa: E402
import pairs  # noqa: E402
import xs  # noqa: E402
from lib import c  # noqa: E402

warnings.filterwarnings("ignore")
OUT = Path(__file__).resolve().parent / "out"
D, V = c.DISCOVERY, c.VALIDATION
CAND = ("trend", (336, 168))          # candidata escolhida na descoberta
NEIGH = [(252, 168), (420, 168), (336, 126), (336, 210)]  # +-25% em cada parâmetro
ALL16 = pairs.PAIRS + pairs.EXTRA


def emit(title: str, rows: list[dict] | pd.DataFrame, cols=None, fname: str | None = None):
    print(f"\n== {title} ==")
    if isinstance(rows, pd.DataFrame):
        print(rows.to_string(index=False))
        df = rows
    else:
        print(lib.fmt(rows, cols))
        df = pd.DataFrame(rows)
    if fname:
        OUT.mkdir(exist_ok=True)
        df.to_csv(OUT / fname, index=False)


def benchmark(span) -> list[dict]:
    p = lib.panel()
    d = p["spot_close"]["BTCUSDT"].resample("1D").last().pct_change()
    d = c.window(d, span)
    es = c.equity_stats(d)
    by = c.by_year(d)
    return [{"variante": "BTC comprar e segurar", "sharpe": es["sharpe"], "cagr": es["cagr"], "maxdd": es["max_drawdown"],
             "por_ano": " ".join(f"{y}:{v*100:+.1f}%" for y, v in by.items())},
            {"variante": "caixa", "sharpe": 0.0, "cagr": 0.0, "maxdd": 0.0, "por_ano": ""}]


def stationarity():
    rows = []
    for a, b in ALL16:
        s = c.window(pairs.log_ratio(a, b), D)
        hl, t = pairs.half_life(s)
        d = s.resample("1D").last().dropna()
        rows.append({"par": f"{a[:-4]}/{b[:-4]}", "dias": len(d), "deriva_log": round(d.iloc[-1] - d.iloc[0], 2),
                     "meia_vida_d": round(hl), "t_DF": round(t, 2),
                     "VR5": round(d.diff(5).var() / (5 * d.diff().var()), 2),
                     "VR20": round(d.diff(20).var() / (20 * d.diff().var()), 2)})
    emit("Estacionariedade do log da razão (descoberta; t_DF < -2,86 rejeitaria raiz unitária a 5%)",
         pd.DataFrame(rows), fname="estacionariedade.csv")


def sanity(kind, prm, plist, span, tag):
    rows = [h12.row("base (atraso 1 barra = regra)", h12.run_variant(kind, prm, plist)[0], span)]
    for dl in (2, 3, 6, 24):
        rows.append(h12.row(f"sinal atrasado +{dl-1} barra(s)", h12.run_variant(kind, prm, plist, delay=dl)[0], span))
    sh = [h12.row("s", h12.run_variant(kind, prm, plist, shuffle_seed=7919 * i)[0], span) for i in range(30)]
    shd = pd.DataFrame(sh)
    base = rows[0]
    rows.append({"variante": "embaralhado: média de 30", "sharpe": shd["sharpe"].mean(), "cagr": shd["cagr"].mean(),
                 "pf": shd["pf"].mean(), "maxdd": shd["maxdd"].mean(), "trades": int(shd["trades"].mean())})
    rows.append({"variante": "embaralhado: máximo de 30", "sharpe": shd["sharpe"].max(), "cagr": shd["cagr"].max(),
                 "pf": shd["pf"].max()})
    rows.append({"variante": f"embaralhados com Sharpe >= base: {(shd['sharpe'] >= base['sharpe']).sum()}/30"})
    emit(f"Sanidade {tag}", rows, ["variante", "trades", "pf", "sharpe", "cagr", "maxdd", "por_ano"], f"sanidade_{tag}.csv")


def discovery():
    stationarity()
    emit("Referências (descoberta)", benchmark(D), ["variante", "sharpe", "cagr", "maxdd", "por_ano"])
    rows = [h12.row(f"H1 rev W={w}h k={k} (saída z=0 ou {w}h)", h12.run_variant("rev", (w, k))[0], D) for w, k in h12.H1_GRID]
    rows += [h12.row(f"H1 rev W={w}h k=2.0 stop |z|>=4", h12.run_variant("rev", (w, 2.0, w, 4.0))[0], D) for w in (168, 720)]
    emit("H1 reversão do spread, carteira 8 pares (descoberta)", rows, h12.COLS, "h1_descoberta.csv")
    rows = [h12.row(f"H2 trend N={n}h out={m}h", h12.run_variant("trend", (n, m))[0], D) for n, m in h12.H2_GRID]
    rows += [h12.row(f"H2 viz N={n}h out={m}h", h12.run_variant("trend", (n, m))[0], D) for n, m in NEIGH]
    rows.append(h12.row("H2 trend N=336h out=168h 16 pares", h12.run_variant(*CAND, plist=ALL16)[0], D))
    rows.append(h12.row("H2 trend N=336h out=168h 8 extras", h12.run_variant(*CAND, plist=pairs.EXTRA)[0], D))
    rows.append(h12.row("H2 trend N=336h out=168h tudo em perp", h12.run_variant(*CAND, impl="perp")[0], D))
    emit("H2 tendência do spread, carteira 8 pares (descoberta)", rows, h12.COLS, "h2_descoberta.csv")
    _, per = h12.run_variant(*CAND, plist=ALL16)
    emit("H2 candidata por par (descoberta; capital inteiro no par)",
         [h12.row(f"{a[:-4]}/{b[:-4]}", r, D) for (a, b), r in per.items()], h12.COLS, "h2_por_par_descoberta.csv")
    sanity(*CAND, pairs.PAIRS, D, "h2_descoberta")
    rows = []
    for look, hold, k in xs.XS_GRID:
        for sign, nm in ((-1, "rev"), (1, "mom")):
            for impl in ("spot_perp", "perp"):
                rows.append(xs.row(f"H3 xs-{nm} L={look}h H={hold}h k={k} {impl}", xs.run_xs(look, hold, k, sign, impl), D))
    emit("H3 reversão/momento cross-sectional (descoberta)", rows, xs.COLS, "h3_descoberta.csv")
    emit("H4 previsibilidade bruta BTC(t) -> alt(t+1), em bps por sinal (descoberta)",
         xs.leadlag_stats(D).round(3), fname="h4_stats_descoberta.csv")
    rows = [xs.row(f"H4 thr={thr:.1%} hold={h}h dir={d:+d}", xs.run_leadlag(thr, h, True, direction=d), D)
            for thr in (0.005, 0.01, 0.02) for h in (1, 4) for d in (1, -1)]
    emit("H4 líder-seguidor, cesta de 8 alts x BTC, tudo perp (descoberta)", rows, xs.COLS, "h4_descoberta.csv")


def validation():
    """LISTA CURTA: cada linha abaixo é uma variante que viu a validação."""
    emit("Referências (validação)", benchmark(V), ["variante", "sharpe", "cagr", "maxdd", "por_ano"])
    rows = []
    a_res, a_per = h12.run_variant(*CAND)
    for span, tag in ((D, "desc"), (V, "VALID")):
        rows.append(h12.row(f"[1] H2 trend 336/168, 8 pares [{tag}]", a_res, span))
    b_res, b_per = h12.run_variant(*CAND, plist=ALL16)
    for span, tag in ((D, "desc"), (V, "VALID")):
        rows.append(h12.row(f"[2] H2 trend 336/168, 16 pares [{tag}]", b_res, span))
    emit("VALIDAÇÃO H2", rows, h12.COLS, "validacao_h2.csv")
    x = xs.run_xs(720, 168, 5, 1, "spot_perp")
    emit("VALIDAÇÃO H3 (controle: momento cross-sectional)",
         [xs.row(f"[3] xs-mom L=720h H=168h k=5 [{tag}]", x, span) for span, tag in ((D, "desc"), (V, "VALID"))],
         xs.COLS, "validacao_h3.csv")
    emit("H2 [2] por par (validação)", [h12.row(f"{a[:-4]}/{b[:-4]}", r, V) for (a, b), r in b_per.items()],
         h12.COLS, "h2_por_par_validacao.csv")
    return a_res


if __name__ == "__main__":
    if "--so-validacao" not in sys.argv:
        discovery()
    if "--so-descoberta" not in sys.argv:
        validation()
