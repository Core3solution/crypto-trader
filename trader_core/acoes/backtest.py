"""Backtest de carteira rebalanceada por data (compra e segura entre rebalanceamentos)."""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
import pandas as pd

CAIXA = "_CAIXA"


@dataclass
class Resultado:
    curva: pd.Series
    deslistadas: list[str] = field(default_factory=list)
    peso_sem_preco: dict = field(default_factory=dict)
    giro_total: float = 0.0


def rodar(precos: pd.DataFrame, planos: dict[pd.Timestamp, pd.Series], custo_lado: float = 0.001,
          retorno_deslistada: float = 0.0) -> Resultado:
    """precos: fechamento ajustado diário (colunas = tickers). planos: data -> pesos-alvo.

    Ação sem preço na data do plano sai e os pesos são renormalizados.
    Ação cujo preço some no meio do período (deslistada) vira caixa no último preço,
    com o choque `retorno_deslistada` (0 = otimista, negativo = pessimista).
    """
    idx = precos.index
    datas = []
    for d in sorted(planos):
        pos = idx.searchsorted(pd.Timestamp(d))
        if pos < len(idx):
            datas.append((idx[pos], planos[d], d))
    fim_dados = {c: precos[c].last_valid_index() for c in precos.columns}

    res = Resultado(curva=pd.Series(dtype=float))
    valor = 1.0
    atuais = pd.Series({CAIXA: 1.0})
    pedacos = []
    for j, (d, alvo, d_plano) in enumerate(datas):
        fim = datas[j + 1][0] if j + 1 < len(datas) else idx[-1]
        alvo = alvo[alvo > 0]
        com_preco = [t for t in alvo.index if t in precos.columns and pd.notna(precos.at[d, t])]
        res.peso_sem_preco[d_plano] = float(alvo.drop(com_preco).sum())
        alvo = alvo[com_preco]
        alvo = alvo / alvo.sum() if len(alvo) else pd.Series({CAIXA: 1.0})
        u = alvo.index.union(atuais.index)
        troca = float((alvo.reindex(u, fill_value=0.0) - atuais.reindex(u, fill_value=0.0)).abs()
                      .drop(CAIXA, errors="ignore").sum())
        res.giro_total += troca
        valor *= 1.0 - custo_lado * troca

        janela = precos.loc[d:fim]
        rel = pd.DataFrame(index=janela.index)
        for t in alvo.index:
            if t == CAIXA:
                rel[t] = 1.0
                continue
            s = janela[t] / precos.at[d, t]
            ultimo = s.last_valid_index()
            if ultimo < janela.index[-1] and fim_dados[t] is not None and fim_dados[t] < idx[-1]:
                s = s.copy()
                s[s.index > ultimo] = s[ultimo] * (1.0 + retorno_deslistada)
                if t not in res.deslistadas:
                    res.deslistadas.append(t)
            rel[t] = s.ffill()
        curva = valor * (rel * alvo).sum(axis=1)
        pedacos.append(curva if j == 0 else curva.iloc[1:])
        valor = float(curva.iloc[-1])
        final = rel.iloc[-1] * alvo
        sumidas = [t for t in res.deslistadas if t in final.index]
        if sumidas:
            final[CAIXA] = final.get(CAIXA, 0.0) + final[sumidas].sum()
            final = final.drop(sumidas)
        atuais = final / final.sum()
    res.curva = pd.concat(pedacos) if pedacos else pd.Series(dtype=float)
    return res


def metricas(curva: pd.Series) -> dict:
    curva = curva.dropna()
    if len(curva) < 2:
        return {}
    r = curva.pct_change().dropna()
    anos = (curva.index[-1] - curva.index[0]).days / 365.25
    total = float(curva.iloc[-1] / curva.iloc[0] - 1)
    vol = float(r.std() * np.sqrt(252))
    return {
        "retorno_total": total,
        "retorno_anual": float((1 + total) ** (1 / anos) - 1) if anos > 0 else np.nan,
        "vol_anual": vol,
        "sharpe": float(r.mean() / r.std() * np.sqrt(252)) if r.std() > 0 else np.nan,
        "max_dd": float(-(curva / curva.cummax() - 1).min()),
    }
