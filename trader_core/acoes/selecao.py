"""Seleção objetiva de gestores e carteira composta, usando só o que era público na data.

Regra fixada antes de ver resultado (ver docs/ACOES_13F.md):
- carteira de 10 a 40 ações e pelo menos US$ 1 bilhão em ações;
- giro médio baixo nas últimas 3 trocas de trimestre (sobreposição de pesos);
- pelo menos 8 trimestres de histórico;
- o 13F do trimestre precisa ter saído até a data de rebalanceamento
  (fim do trimestre + 46 dias, prazo legal de 45 dias mais um).
"""
from __future__ import annotations

from dataclasses import dataclass

import pandas as pd
from pandas.tseries.offsets import BDay

PRAZO_DIAS = 46


@dataclass(frozen=True)
class Regra:
    min_aum_usd: float = 1e9
    min_posicoes: int = 10
    max_posicoes: int = 40
    max_giro: float = 0.2
    min_trimestres: int = 8
    janela_giro: int = 3


def data_rebalanceamento(periodo: pd.Timestamp) -> pd.Timestamp:
    d = pd.Timestamp(periodo) + pd.Timedelta(days=PRAZO_DIAS)
    return d if d.dayofweek < 5 else d + BDay(1)


def pesos(carteira: pd.DataFrame) -> pd.Series:
    v = carteira.groupby("cusip")["valor_usd"].sum()
    v = v[v > 0]
    return (v / v.sum()).sort_values(ascending=False)


def giro(antes: pd.Series, depois: pd.Series) -> float:
    idx = antes.index.union(depois.index)
    a = antes.reindex(idx, fill_value=0.0)
    d = depois.reindex(idx, fill_value=0.0)
    return float(1.0 - pd.concat([a, d], axis=1).min(axis=1).sum())


def visiveis(hist: pd.DataFrame, periodo: pd.Timestamp) -> pd.DataFrame:
    """Último arquivo de cada (gestor, trimestre) publicado até a data de rebalanceamento."""
    corte = data_rebalanceamento(periodo)
    h = hist[(hist["data_arquivo"] <= corte) & (hist["periodo"] <= periodo)]
    ult = (h[["cik", "periodo", "accession", "data_arquivo"]].drop_duplicates()
             .sort_values("data_arquivo").groupby(["cik", "periodo"]).tail(1))
    return h[h["accession"].isin(ult["accession"])]


def selecionar_gestores(hist: pd.DataFrame, periodo: pd.Timestamp, regra: Regra) -> list[str]:
    periodo = pd.Timestamp(periodo)
    h = visiveis(hist, periodo)
    escolhidos = []
    for cik, g in h.groupby("cik"):
        periodos = sorted(g["periodo"].unique())
        if not periodos or periodos[-1] != periodo or len(periodos) < regra.min_trimestres:
            continue
        atual = g[g["periodo"] == periodo]
        n = atual["cusip"].nunique()
        if not (regra.min_posicoes <= n <= regra.max_posicoes):
            continue
        if atual["valor_usd"].sum() < regra.min_aum_usd:
            continue
        ultimos = periodos[-(regra.janela_giro + 1):]
        ws = [pesos(g[g["periodo"] == p]) for p in ultimos]
        giros = [giro(a, b) for a, b in zip(ws, ws[1:])]
        if giros and sum(giros) / len(giros) <= regra.max_giro:
            escolhidos.append(str(cik))
    return sorted(escolhidos)


def carteira_composta(pesos_por_gestor: dict[str, pd.Series], top_por_gestor: int = 10,
                      n_acoes: int = 20) -> pd.Series:
    """Consenso: soma dos pesos (renormalizados no top de cada gestor); pesos iguais no fim."""
    placar: dict[str, float] = {}
    for w in pesos_por_gestor.values():
        top = w.sort_values(ascending=False).head(top_por_gestor)
        top = top / top.sum()
        for k, v in top.items():
            placar[k] = placar.get(k, 0.0) + float(v)
    if not placar:
        return pd.Series(dtype=float)
    s = pd.Series(placar).sort_values(ascending=False).head(n_acoes)
    return pd.Series(1.0 / len(s), index=s.index)


def planos_trimestrais(hist: pd.DataFrame, regra: Regra, top_por_gestor: int = 10,
                       n_acoes: int = 20) -> dict[pd.Timestamp, dict]:
    """Para cada trimestre: data de rebalanceamento, gestores escolhidos e carteira por CUSIP."""
    saida = {}
    for periodo in sorted(hist["periodo"].dropna().unique()):
        periodo = pd.Timestamp(periodo)
        gest = selecionar_gestores(hist, periodo, regra)
        if not gest:
            continue
        h = visiveis(hist, periodo)
        h = h[(h["periodo"] == periodo) & (h["cik"].isin(gest))]
        ws = {c: pesos(g) for c, g in h.groupby("cik")}
        saida[data_rebalanceamento(periodo)] = {
            "periodo": periodo, "gestores": gest,
            "carteira": carteira_composta(ws, top_por_gestor, n_acoes),
        }
    return saida
