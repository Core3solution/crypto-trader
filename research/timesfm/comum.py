"""Períodos, leitura dos dados, alinhamento (sem olhar o futuro), regras atuais e métricas puras.

Convenção de tempo: nos klines, `t` é o horário de ABERTURA do candle (ms, UTC); o candle i
fecha em t[i] + duração. Para o experimento de 1 minuto:

    m = candle de sinal (as regras e as 9 features usam dados até o fechamento de m)
    e = m + 1 = candle de entrada (preço de entrada = c[e], como em lab.py)
    s = e + h = candle de vencimento (ganha "acima" se c[s] > c[e])
"""
import datetime as dt
import math
from pathlib import Path

import numpy as np
import pandas as pd

RAIZ = Path(__file__).parent
DADOS = RAIZ / "dados"
RESULTADOS = RAIZ / "resultados"
MIN_MS = 60_000


def ms(s):
    return int(dt.datetime.fromisoformat(s).replace(tzinfo=dt.timezone.utc).timestamp() * 1000)


LIMITE = ms("2026-07-01")  # holdout trancado: nada a partir daqui
TREINO = (ms("2023-01-01"), ms("2025-10-01"))
TESTE = (ms("2025-10-01"), LIMITE)
TESTE_A = (ms("2025-10-01"), ms("2026-03-01"))
TESTE_B = (ms("2026-03-01"), LIMITE)
PERIODOS = {"TESTE_A": TESTE_A, "TESTE_B": TESTE_B}
MOEDAS = "BTC ETH BNB SOL XRP ADA DOGE LINK LTC TRX AVAX DOT".split()
NIVEIS = np.arange(1, 10) / 10
BREAK_EVEN = 1 / 1.85


def carregar(moeda, intervalo):
    a = np.load(DADOS / f"{moeda}USDT_{intervalo}.npy")
    d = pd.DataFrame(a, columns="t o h l c v qv n tb".split())
    d["t"] = d.t.astype(np.int64)
    assert d.t.iloc[-1] < LIMITE, "arquivo contém dados do holdout"
    assert d.t.is_monotonic_increasing and d.t.is_unique
    return d


def no_periodo(t, per):
    return (t >= per[0]) & (t < per[1])


# ---------------------------------------------------------------- métricas puras
def wilson_lo(k, n, z=1.96):
    if n == 0:
        return 0.0
    p = k / n
    den = 1 + z * z / n
    c = (p + z * z / (2 * n)) / den
    return c - z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / den


def p_alta(quantis, referencia=0.0):
    """P(valor > referência) por interpolação linear da CDF nos 9 quantis [N,9].

    Fora do intervalo [q10, q90] a CDF vale 0,05 ou 0,95.
    """
    q = np.sort(np.atleast_2d(np.asarray(quantis, float)), axis=1)
    ref = np.broadcast_to(np.asarray(referencia, float), (len(q),))
    F = np.array([np.interp(r, linha, NIVEIS, left=0.05, right=0.95) for r, linha in zip(ref, q)])
    return 1 - F


def pinball(y, quantis):
    """Perda pinball média nos 9 quantis, por ponto. y [N], quantis [N,9]."""
    d = np.asarray(y, float)[:, None] - np.asarray(quantis, float)
    return np.maximum(NIVEIS * d, (NIVEIS - 1) * d).mean(axis=1)


def cobertura_largura(y, quantis):
    q10, q90 = quantis[:, 0], quantis[:, 8]
    return float(np.mean((y >= q10) & (y <= q90))), float(np.mean(q90 - q10))


def placar(direcao, movimento):
    """Acerto de apostas: direção (+1/-1; 0 = sem aposta) contra o movimento realizado.

    Empates (movimento 0) ficam de fora, como em lab.py. Retorna (n, acerto, wilson_inferior).
    """
    r = np.sign(movimento) * np.sign(direcao)
    g, p = int((r > 0).sum()), int((r < 0).sum())
    n = g + p
    return n, (g / n if n else float("nan")), wilson_lo(g, n)


# ---------------------------------------------------------------- alinhamento
def pontos_validos(t, m, h, atraso=1, passo_ms=MIN_MS):
    """Filtra candles de sinal m cujo vencimento m+atraso+h existe e não tem buraco."""
    m = np.asarray(m, np.int64)
    m = m[m + atraso + h < len(t)]
    return m[t[m + atraso + h] - t[m] == (atraso + h) * passo_ms]


def marcas_de_quarto(t):
    """Candles de sinal cujo FECHAMENTO cai num múltiplo de 15 minutos."""
    return np.flatnonzero((t + MIN_MS) % (15 * MIN_MS) == 0)


def contexto(c, fim, tamanho):
    """Fechamentos até o índice `fim` INCLUSIVE (nunca depois)."""
    return c[max(0, fim + 1 - tamanho): fim + 1]


def sem_sobreposicao(m, h, atraso=1):
    """Mesma regra de lab.py: nova aposta só a partir do candle em que a anterior vence."""
    livre, sai = -1, []
    for i in m:
        if i >= livre:
            sai.append(i)
            livre = i + atraso + h
    return np.array(sai, dtype=np.int64)


# ---------------------------------------------------------------- regras atuais (vigia_comb.py)
def features_mod(d):
    """As 9 features de `prob_modelo`, vetorizadas. Linha i usa só dados até o candle i."""
    t, h, l, c, v = (d[k].values for k in "t h l c v".split())
    lc = np.log(c)
    r1 = np.diff(lc, prepend=lc[0])
    sd = pd.Series(r1).rolling(60).std().shift(1).values

    def z(L):
        return (lc - pd.Series(lc).shift(L).values) / np.maximum(sd * np.sqrt(L), 1e-9)

    S = pd.Series(c)
    ema = S.ewm(span=100, adjust=False).mean().values
    pc = np.r_[c[0], c[:-1]]  # sem np.roll: ele traria o último candle para o índice 0
    tr = np.fmax(h - l, np.fmax(abs(h - pc), abs(l - pc)))
    atr = pd.Series(tr).ewm(alpha=1 / 50, adjust=False).mean().values
    kel = (c - ema) / np.maximum(2 * atr, 1e-9)
    hh = pd.Series(h).rolling(240).max().shift(1).values
    ll = pd.Series(l).rolling(240).min().shift(1).values
    pos = (c - ll) / np.maximum(hh - ll, 1e-9)
    dd = S.diff()
    up = dd.clip(lower=0).ewm(alpha=1 / 14, adjust=False).mean()
    dn = (-dd.clip(upper=0)).ewm(alpha=1 / 14, adjust=False).mean()
    rsi = (100 - 100 / (1 + up / dn.replace(0, 1e-12))).values
    vr = np.log(np.maximum(v, 1e-9) / np.maximum(pd.Series(v).rolling(60).mean().shift(1).values, 1e-9))
    hora = (t // 3600000) % 24
    return np.column_stack([z(5), z(15), z(60), kel, pos, (rsi - 50) / 50, vr,
                            np.sin(2 * np.pi * hora / 24), np.cos(2 * np.pi * hora / 24)])


def z15(c):
    """z do retorno de 15 min sobre o desvio dos 60 retornos ANTERIORES ao atual (ao vivo)."""
    lc = np.log(c)
    r1 = np.diff(lc, prepend=np.nan)
    sd = pd.Series(r1).rolling(60).std().shift(1).values
    r15 = lc - pd.Series(lc).shift(15).values
    with np.errstate(divide="ignore", invalid="ignore"):  # sd = 0 na pane de 2023
        return r15 / (sd * np.sqrt(15))


def regra_z15(c, limiar=2.5):
    """Direção da aposta (fade): -sinal(z15) quando |z15| > limiar."""
    z = np.nan_to_num(z15(c))
    return np.where(np.abs(z) > limiar, -np.sign(z), 0).astype(int)


def regra_f1(h, l, c, N=240):
    """Fade do rompimento de N candles, igual a `rompe` (já é a direção da aposta)."""
    H = pd.Series(h).rolling(N).max().shift(1)
    L = pd.Series(l).rolling(N).min().shift(1)
    S = pd.Series(c)
    rompeu_cima = (S > H) & ~(S.shift(1) > H.shift(1))
    rompeu_baixo = (S < L) & ~(S.shift(1) < L.shift(1))
    d = np.where(rompeu_cima, -1, np.where(rompeu_baixo, 1, 0))
    d[: N + 1] = 0
    return d.astype(int)


def direcao_mod(p, alto=0.56, baixo=0.44):
    return np.where(p >= alto, 1, np.where(p <= baixo, -1, 0))


def ajustar_logistica(X, y):
    from sklearn.linear_model import LogisticRegression
    from sklearn.pipeline import make_pipeline
    from sklearn.preprocessing import StandardScaler
    return make_pipeline(StandardScaler(), LogisticRegression(max_iter=1000)).fit(X, y)


def amostra_treino_mod(d, h=15, passo=5):
    """Candles de sinal do TREINO, um a cada `passo` minutos, com vencimento ainda no TREINO."""
    t = d.t.values
    m = np.flatnonzero((t // MIN_MS) % passo == 0)
    m = pontos_validos(t, m[m >= 300], h)
    return m[(t[m] >= TREINO[0]) & (t[m + 1 + h] < TREINO[1])]


def treinar_mod(d, X=None, limpar=True):
    """MOD recriado. limpar=True tira do treino as linhas com desvio ~0 (bolsa parada).

    Na pane de 24/03/2023 os candles ficam sem variação, o desvio de 60 min zera e z5/z15/z60
    chegam a -1,45e7. Um único valor assim, na padronização, achata essas 3 features.
    """
    X = features_mod(d) if X is None else X
    c = d.c.values
    m = amostra_treino_mod(d)
    if limpar:
        m = m[np.abs(X[m, :3]).max(axis=1) < 50]
    return ajustar_logistica(X[m], (c[m + 16] > c[m + 1]).astype(int))


# ---------------------------------------------------------------- linhas de base de quantis
def sigma_movel(c, janela=60):
    r = pd.Series(np.log(c)).diff()
    return r.rolling(janela).std().values


def sigma_ewma(c, lam=0.94):
    r = pd.Series(np.log(c)).diff()
    return np.sqrt((r ** 2).ewm(alpha=1 - lam, adjust=False).mean().values)


def quantis_gauss(sigma, fins, h):
    from scipy.stats import norm
    return norm.ppf(NIVEIS)[None, :] * (sigma[fins] * math.sqrt(h))[:, None]


def quantis_empiricos(c, fins, h, n=1440):
    """Quantis dos últimos n retornos de h passos já conhecidos no fim do contexto."""
    lc = np.log(c)
    rh = np.full(len(c), np.nan)
    rh[h:] = lc[h:] - lc[:-h]
    out = np.empty((len(fins), 9))
    for k, e in enumerate(fins):
        j = rh[max(h, e + 1 - n): e + 1]
        out[k] = np.quantile(j, NIVEIS) if len(j) else np.nan
    return out


def tres_bases(c, fins, h):
    """As três linhas de base, em retorno logarítmico: {nome: quantis [N,9]}."""
    return {
        "gauss_60": quantis_gauss(sigma_movel(c), fins, h),
        "gauss_ewma": quantis_gauss(sigma_ewma(c), fins, h),
        "empirico_1440": quantis_empiricos(c, fins, h),
    }
