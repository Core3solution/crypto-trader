"""Painéis, universo e construção dos alvos das três hipóteses."""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd
from numpy.lib.stride_tricks import sliding_window_view

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import common  # noqa: E402
import dados  # noqa: E402

INICIO = "2020-01-01"
MIN_HIST = 90
ORIGEM = pd.Timestamp("2019-12-30", tz="UTC")  # uma segunda-feira


class Painel:
    """Painel diário de um mercado ('spot' ou 'perp') restrito a uma lista de moedas."""

    def __init__(self, kind: str, excluir=("SHIBUSDT", "PEPEUSDT"), apenas=None):
        d = dados.get()
        o, c = d[f"{kind}_open"], d[f"{kind}_close"]
        cols = [s for s in o.columns if s not in excluir]
        if apenas is not None:
            cols = [s for s in cols if s in apenas]
        o, c = o[cols], c[cols]
        first = c.apply(lambda s: s.first_valid_index()); last = c.apply(lambda s: s.last_valid_index())
        vivo = pd.DataFrame({s: (c.index >= first[s]) & (c.index <= last[s]) for s in cols}, index=c.index)
        o = o.ffill().where(vivo); c = c.ffill().where(vivo)   # buracos internos (perp, 5 dias em 2022)
        self.kind, self.cols = kind, cols
        self.close_full = c
        nxt = o.shift(-1)
        nxt.iloc[-1] = c.iloc[-1]                      # último dia: fecha no último fechamento
        for s in cols:                                 # moeda que sai da lista: liquida no último fechamento
            if last[s] < c.index[-1]:
                nxt.loc[last[s], s] = c.loc[last[s], s]
        r = (nxt / o - 1)
        hist = c.notna().cumsum().shift(1)             # nº de fechamentos conhecidos antes do dia d
        elig = (hist >= MIN_HIST) & c.shift(1).notna() & o.notna()
        sl = slice(INICIO, None)
        self.idx = c.loc[sl].index
        self.R = r.loc[sl].fillna(0.0).values
        self.elig = elig.loc[sl].values
        self.C = np.array([common.side_cost(s, perp=(kind == "perp")) for s in cols])
        if kind == "perp":
            self.F = d["funding"][cols].loc[sl].fillna(0.0).values
        else:
            self.F = np.zeros_like(self.R)
        self.cc = c.pct_change(fill_method=None)       # retornos fechamento-fechamento (para sinais)
        self.dia = ((self.idx - ORIGEM).days).values   # 0 = segunda-feira

    # --- indicadores: valor conhecido na abertura do dia d (usa fechamentos até d-1, + atraso extra) ---
    def _al(self, df, atraso=0):
        return df.shift(1 + atraso).loc[INICIO:].values

    def mom(self, L, atraso=0):
        c = self.close_full
        return self._al(c / c.shift(L) - 1, atraso)

    def vol(self, n=30, atraso=0):
        return self._al(self.cc.rolling(n, min_periods=n).std(), atraso)

    def acima_ma(self, n, atraso=0):
        c = self.close_full
        ma = c.rolling(n, min_periods=n).mean()
        return self._al((c > ma).astype(float).where(ma.notna()), atraso)

    def reb(self, R, off=0):
        return (self.dia - off) % R == 0


def btc_regime(n, atraso=0):
    """True quando o fechamento do BTC spot (d-1) está acima da média simples de n dias."""
    c = dados.get()["spot_close"]["BTCUSDT"]
    ok = (c > c.rolling(n, min_periods=n).mean())
    return ok.shift(1 + atraso).loc[INICIO:].fillna(False).values.astype(bool)


def topk(score, elig, K, menor=False):
    """Máscara (D,N) das K moedas elegíveis com maior (ou menor) score."""
    s = np.where(elig & np.isfinite(score), score, np.nan)
    key = np.where(np.isnan(s), -np.inf, -s if menor else s)
    order = np.argsort(-key, axis=1, kind="stable")
    rank = np.empty_like(order); np.put_along_axis(rank, order, np.arange(s.shape[1])[None, :], axis=1)
    return (rank < K) & ~np.isnan(s)


def pesos(mask, K, vol=None, total=1.0):
    """Pesos iguais (total/K por moeda; vagas faltantes ficam em caixa) ou inversos à volatilidade."""
    if vol is None:
        return mask * (total / K)
    iv = np.where(mask & np.isfinite(vol) & (vol > 0), 1 / np.where(vol > 0, vol, 1), 0.0)
    s = iv.sum(1, keepdims=True)
    frac = mask.sum(1, keepdims=True) / K
    return np.where(s > 0, iv / np.where(s > 0, s, 1), 0.0) * total * frac


def h1_alvo(P: Painel, L, K, pond, filtro, atraso=0):
    """Rotação comprada. filtro: 'nenhum', 'btc50/100/200', 'dual', 'btc100+dual'.
    Retorna (T (D,N), regime (D,) bool ou None)."""
    m = P.mom(L, atraso)
    mask = topk(m, P.elig, K)
    w = pesos(mask, K, P.vol(30, atraso) if pond == "ivol" else None)
    reg = None
    if "dual" in filtro:
        w = np.where(m > 0, w, 0.0)
    if "btc" in filtro:
        n = int(filtro.split("+")[0][3:])
        reg = btc_regime(n, atraso)
        w = w * reg[:, None]
    return w, reg


def flips(reg):
    f = np.zeros(len(reg), bool)
    f[1:] = reg[1:] != reg[:-1]
    return f


def h2_alvo(P: Painel, L, K, pond, atraso=0):
    """Long-short neutro em dólar: +50% nas K mais fortes, -50% nas K mais fracas (perp)."""
    m = P.mom(L, atraso)
    ok = (P.elig & np.isfinite(m)).sum(1) >= 2 * K
    top = topk(m, P.elig, K); bot = topk(m, P.elig, K, menor=True)
    v = P.vol(30, atraso) if pond == "ivol" else None
    w = pesos(top, K, v, 0.5) - pesos(bot, K, v, 0.5)
    return w * ok[:, None]


def h3_sinal(P: Painel, nome, atraso=0):
    if nome.startswith("mom"):
        return np.sign(P.mom(int(nome[3:]), atraso))
    if nome.startswith("ma"):
        return 2 * P.acima_ma(int(nome[2:]), atraso) - 1
    if nome == "blend":
        return np.nanmean(np.stack([2 * P.acima_ma(n, atraso) - 1 for n in (20, 50, 100, 200)]), axis=0)
    raise ValueError(nome)


def h3_alvo(P: Painel, nome, vendido, alvo_vol, atraso=0, jan=60):
    """Tendência por moeda com alvo de volatilidade da carteira; bruto <= 1."""
    s = h3_sinal(P, nome, atraso)
    if not vendido:
        s = np.clip(s, 0, None)
    vol = P.vol(jan, atraso)
    ok = P.elig & np.isfinite(s) & np.isfinite(vol) & (vol > 0)
    raw = np.where(ok, s / np.where(ok, vol, 1), 0.0)
    g = np.abs(raw).sum(1, keepdims=True)
    p = np.where(g > 0, raw / np.where(g > 0, g, 1), 0.0)
    # vol estimada da carteira p com os últimos `jan` retornos fechamento-fechamento conhecidos
    cc = P.cc.fillna(0.0).shift(1 + atraso)
    full = cc.values
    i0 = cc.index.get_loc(P.idx[0])
    X = sliding_window_view(full, jan, axis=0)          # (Dtot-jan+1, N, jan); janela termina na linha i
    Xd = X[i0 - jan + 1: i0 - jan + 1 + len(P.idx)]
    pr = np.einsum("dn,dnw->dw", p, Xd)
    sp = pr.std(1, ddof=1) * np.sqrt(365)
    expo = np.where(sp > 0, np.minimum(1.0, alvo_vol / np.where(sp > 0, sp, 1)), 0.0)
    return p * expo[:, None]
