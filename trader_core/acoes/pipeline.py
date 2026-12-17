"""Pipeline da pesquisa "clone de gestores" (13F). Roda no computador do Gustavo.

    python -m trader_core.acoes.pipeline baixar      # ZIPs 13F da SEC -> data/acoes/13f/*.csv.gz
    python -m trader_core.acoes.pipeline rodar       # seleção, tickers, preços, backtest, relatório

Protocolo (docs/ACOES_13F.md): descoberta até 2021, validação 2022-2025, 2026 travado.
`--abrir-2026` só uma vez, depois que a configuração principal passar na validação.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import pandas as pd

from . import backtest, dados, selecao

RAIZ = Path(__file__).resolve().parents[2]
DADOS = RAIZ / "data" / "acoes"
SAIDA = RAIZ / "reports" / "acoes"
CUSTO_LADO = 0.001          # 0,10% por lado (spread + taxas de corretora barata)
IMPOSTO = 0.15              # Lei 14.754: 15% sobre o ganho anual
REFERENCIAS = ["SPY", "QQQ", "RSP"]
PRINCIPAL = dict(max_giro=0.2, n_acoes=20)
SENSIBILIDADE = [dict(max_giro=g, n_acoes=n) for g in (0.1, 0.2, 0.3) for n in (10, 20, 30)]
PERIODOS = {"descoberta": ("2013-01-01", "2021-12-31"), "validacao": ("2022-01-01", "2025-12-31"),
            "travado_2026": ("2026-01-01", "2026-12-31")}


def _carregar_env() -> None:
    env = RAIZ / ".env"
    if env.exists():
        import os
        for linha in env.read_text(encoding="utf-8").splitlines():
            if "=" in linha and not linha.lstrip().startswith("#"):
                k, v = linha.split("=", 1)
                os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))


def baixar(_: argparse.Namespace) -> None:
    dados.baixar_zips_13f(DADOS / "13f")


def _planos_por_ticker(planos: dict, mapa: dict) -> tuple[dict, dict]:
    saida, sem_ticker = {}, {}
    for d, p in planos.items():
        c = p["carteira"]
        tick = {}
        for cusip, w in c.items():
            t = mapa.get(cusip)
            if t:
                t = dados.ticker_yahoo(t)
                tick[t] = tick.get(t, 0.0) + w
        saida[d] = pd.Series(tick, dtype=float)
        sem_ticker[d] = float(1.0 - sum(tick.values()))
    return saida, sem_ticker


def _metricas_periodos(curva: pd.Series, abrir_2026: bool) -> dict:
    m = {}
    for nome, (a, b) in PERIODOS.items():
        if nome == "travado_2026" and not abrir_2026:
            continue
        m[nome] = backtest.metricas(curva.loc[a:b])
    return m


def rodar(args: argparse.Namespace) -> None:
    hist = dados.carregar_historico(DADOS / "13f")
    print(f"histórico: {hist['accession'].nunique()} carteiras, {hist['cik'].nunique()} gestores")
    fim = "2026-12-31" if args.abrir_2026 else "2025-12-31"

    configs = SENSIBILIDADE if args.sensibilidade else [PRINCIPAL]
    todos_planos = {}
    for cfg in configs:
        regra = selecao.Regra(max_giro=cfg["max_giro"])
        planos = selecao.planos_trimestrais(hist, regra, n_acoes=cfg["n_acoes"])
        planos = {d: p for d, p in planos.items() if d <= pd.Timestamp(fim)}
        todos_planos[(cfg["max_giro"], cfg["n_acoes"])] = planos

    cusips = sorted({c for ps in todos_planos.values() for p in ps.values() for c in p["carteira"].index})
    mapa = dados.mapear_cusips(cusips, DADOS / "cusip_ticker.json")
    tickers = sorted({dados.ticker_yahoo(t) for t in mapa.values() if t}) + REFERENCIAS
    precos = dados.precos_yahoo(tickers, DADOS / "precos").loc[:fim]

    SAIDA.mkdir(parents=True, exist_ok=True)
    linhas, resumo = [], {}
    nomes = hist.drop_duplicates("cik").set_index("cik")["gestor"].to_dict()
    for (g, n), planos in todos_planos.items():
        if not planos:
            print(f"giro {g} n {n}: nenhum trimestre com gestor selecionado")
            continue
        por_ticker, sem_ticker = _planos_por_ticker(planos, mapa)
        chave = f"giro{g}_n{n}"
        resumo[chave] = {}
        for choque in (0.0, -0.5):
            r = backtest.rodar(precos, por_ticker, CUSTO_LADO, retorno_deslistada=choque)
            resumo[chave][f"deslistada_{choque}"] = {
                "metricas": _metricas_periodos(r.curva, args.abrir_2026),
                "deslistadas": r.deslistadas,
                "peso_sem_preco_medio": float(pd.Series(r.peso_sem_preco).mean()),
                "peso_sem_ticker_medio": float(pd.Series(sem_ticker).mean()),
                "giro_anual": r.giro_total / max(1, len(planos)) * 4,
            }
            if (g, n) == (PRINCIPAL["max_giro"], PRINCIPAL["n_acoes"]) and choque == 0.0:
                r.curva.rename("clone").to_frame().join(precos[REFERENCIAS]).to_csv(SAIDA / "curva.csv")
        if (g, n) == (PRINCIPAL["max_giro"], PRINCIPAL["n_acoes"]):
            for d, p in planos.items():
                linhas.append({"rebalanceamento": d.date(), "trimestre": p["periodo"].date(),
                               "gestores": "; ".join(nomes.get(c, c) for c in p["gestores"]),
                               "acoes": " ".join(sorted(por_ticker[d].index)),
                               "peso_sem_ticker": round(sem_ticker[d], 3)})
    pd.DataFrame(linhas).to_csv(SAIDA / "carteiras.csv", index=False)

    inicio = min(min(p) for p in todos_planos.values() if p)
    ref = {}
    for t in REFERENCIAS:
        s = precos[t].loc[inicio:].dropna()
        ref[t] = _metricas_periodos(s / s.iloc[0], args.abrir_2026)
    (SAIDA / "resultado.json").write_text(json.dumps({"clone": resumo, "referencias": ref,
                                                      "custo_lado": CUSTO_LADO}, indent=1, default=str))
    _imprimir(resumo, ref)


def _imprimir(resumo: dict, ref: dict) -> None:
    def f(m, k):
        return f"{m.get(k, float('nan')) * 100:6.1f}%" if m else "   -  "
    print("\nconfig                 período       anual   max_dd  sharpe")
    for chave, v in resumo.items():
        for per, m in v["deslistada_0.0"]["metricas"].items():
            print(f"{chave:22s} {per:12s} {f(m, 'retorno_anual')} {f(m, 'max_dd')}  {m.get('sharpe', 0):5.2f}")
    for t, v in ref.items():
        for per, m in v.items():
            print(f"{t:22s} {per:12s} {f(m, 'retorno_anual')} {f(m, 'max_dd')}  {m.get('sharpe', 0):5.2f}")


def main() -> None:
    _carregar_env()
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("baixar").set_defaults(func=baixar)
    r = sub.add_parser("rodar")
    r.add_argument("--sensibilidade", action="store_true", help="roda também a grade de 9 variações")
    r.add_argument("--abrir-2026", action="store_true", help="usa o período travado (uma única vez)")
    r.set_defaults(func=rodar)
    a = p.parse_args()
    a.func(a)


if __name__ == "__main__":
    main()
