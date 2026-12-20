"""Máquina do Tempo para opções binárias de cripto (porte do trader-timemachine).

Origem: vendor/day-trader-skill/trader-timemachine (MIT), feita para ações dos EUA em candles
de 5 min, com stop e alvo. Aqui o mesmo método foi adaptado para binárias de 1 min:

1. O pool: retornos log de cada candle de 1 min dos últimos `dias` dias ANTES do dia da aposta,
   organizados por minuto do dia (0..1439). Cripto negocia 24 h, então o minuto dá a volta na
   meia-noite em vez de parar no fechamento da bolsa.
2. Uma sessão simulada: parte do preço de entrada e, para cada minuto até o vencimento, sorteia
   um candle passado do mesmo minuto do dia (mais ou menos `janela` minutos) de um dia qualquer
   do pool. Binária não tem stop nem alvo: só conta o lado do preço no vencimento.
3. 10.000 sessões dão a chance de ganhar, perder ou empatar, a mediana e a faixa de 5 a 95 % do
   movimento, e a chance de ganhar com folga de `margem_bp` (a cotação da corretora pode ficar
   alguns bp contra a da Binance).
4. O histórico: a mesma regra em todas as vezes que disparou nos últimos `dias` dias, contando só
   apostas que já tinham vencido no momento da consulta (sem olhar o futuro).
5. O veredito compara a chance de ganhar com o empate do payout: 1 / (1 + payout).

Simulação feita com os próprios candles recentes do ativo, não é previsão. Nada aqui envia ordem.
"""
from __future__ import annotations

import math

import numpy as np

MIN_MS = 60_000
DIA_MS = 1440 * MIN_MS
QUARTO_MS = 15 * MIN_MS
MIN_DIAS_POOL = 20
PERTO = 0.05   # limites do veredito, iguais aos da skill original
FORTE = 0.15


class MTErro(Exception):
    pass


def empate(payout: float) -> float:
    """Acerto mínimo para não perder dinheiro com esse payout."""
    return 1.0 / (1.0 + payout)


def matriz_retornos(t: np.ndarray, c: np.ndarray) -> tuple[np.ndarray, int]:
    """Candles de 1 min -> (matriz dias x 1440 de retornos log, número do primeiro dia UTC).

    m[d, k] é o retorno do candle que abre no minuto k do dia d contra o fechamento do candle
    anterior. NaN quando falta o candle ou o anterior (buraco nos dados)."""
    t = np.asarray(t, dtype=np.int64)
    c = np.asarray(c, dtype=float)
    dia0 = int(t[0] // DIA_MS)
    ndias = int(t[-1] // DIA_MS) - dia0 + 1
    m = np.full(ndias * 1440, np.nan)
    pos = (t // MIN_MS) - dia0 * 1440
    r = np.full(len(c), np.nan)
    seguido = np.diff(t) == MIN_MS
    r[1:] = np.where(seguido, np.diff(np.log(c)), np.nan)
    m[pos] = r
    return m.reshape(ndias, 1440), dia0


def simular_binaria(m: np.ndarray, dia: int, minuto_entrada: int, minutos: int, direcao: int,
                    dias: int = 60, replays: int = 10_000, seed: int = 19, janela: int = 2,
                    margem_bp: float = 2.0, payout: float = 0.85) -> dict:
    """Sessões simuladas de uma binária.

    dia: linha de `m` do dia da aposta (o pool usa só as `dias` linhas antes dela).
    minuto_entrada: minuto do dia (UTC) em que a entrada é feita; o primeiro candle sorteado é o
    que abre nesse minuto. minutos: tempo até o vencimento. direcao: 1 = CALL, -1 = PUT."""
    if direcao not in (1, -1):
        raise MTErro("direção deve ser 1 (CALL) ou -1 (PUT)")
    if minutos < 1:
        raise MTErro("vencimento precisa ser de pelo menos 1 minuto")
    pool = m[max(0, dia - dias):dia]
    if len(pool) < MIN_DIAS_POOL:
        raise MTErro(f"só {len(pool)} dias antes da aposta; preciso de {MIN_DIAS_POOL} para um pool honesto")
    pool = np.nan_to_num(pool, nan=0.0)
    rng = np.random.default_rng(seed)
    d = rng.integers(0, len(pool), size=(replays, minutos))
    base = minuto_entrada + np.arange(minutos)
    if janela:
        base = base + rng.integers(-janela, janela + 1, size=(replays, minutos))
    mov = pool[d, base % 1440].sum(axis=1) * direcao
    ganho = float(np.mean(mov > 0))
    perda = float(np.mean(mov < 0))
    bp = np.sort(mov) * 1e4
    return {
        "replays": replays, "seed": seed, "janela": janela, "dias_pool": len(pool), "minutos": minutos,
        "p_ganho": round(ganho, 4), "p_perda": round(perda, 4), "p_empate": round(1 - ganho - perda, 4),
        "p_ganho_margem": round(float(np.mean(mov > margem_bp * 1e-4)), 4), "margem_bp": margem_bp,
        "mediana_bp": round(float(bp[replays // 2]), 2),
        "p5_bp": round(float(bp[int(0.05 * replays)]), 2), "p95_bp": round(float(bp[int(0.95 * replays)]), 2),
        "veredito": veredito(ganho / (ganho + perda) if ganho + perda else 0.5, payout),
    }


def historico_regra(sinal_ms, venc_ms, resultado, direcao, consulta_ms, dias: int = 60,
                    direcao_consulta=None) -> dict:
    """Acerto da regra nas apostas dos últimos `dias` dias antes de cada consulta.

    Entra uma aposta se o sinal foi em [consulta - dias, consulta) e já venceu até a consulta.
    Empates ficam fora. Com `direcao_consulta`, conta só as apostas da mesma direção.
    Vetorizado: supõe que nenhuma aposta dura mais que a janela (minutos contra dias)."""
    sinal_ms = np.asarray(sinal_ms, dtype=np.int64)
    venc_ms = np.asarray(venc_ms, dtype=np.int64)
    resultado = np.asarray(resultado)
    direcao = np.asarray(direcao)
    consulta_ms = np.asarray(consulta_ms, dtype=np.int64)
    inicio = consulta_ms - dias * DIA_MS

    def contar(mascara):
        dec = mascara & (resultado != 0)
        gan = mascara & (resultado > 0)
        ov = np.argsort(venc_ms, kind="stable")
        os_ = np.argsort(sinal_ms, kind="stable")
        cv_n = np.concatenate([[0], np.cumsum(dec[ov])])
        cv_g = np.concatenate([[0], np.cumsum(gan[ov])])
        cs_n = np.concatenate([[0], np.cumsum(dec[os_])])
        cs_g = np.concatenate([[0], np.cumsum(gan[os_])])
        a = np.searchsorted(venc_ms[ov], consulta_ms, side="right")
        b = np.searchsorted(sinal_ms[os_], inicio, side="left")
        return cv_n[a] - cs_n[b], cv_g[a] - cs_g[b]

    if direcao_consulta is None:
        n, g = contar(np.ones(len(sinal_ms), dtype=bool))
    else:
        direcao_consulta = np.asarray(direcao_consulta)
        n = np.zeros(len(consulta_ms), dtype=np.int64)
        g = np.zeros(len(consulta_ms), dtype=np.int64)
        for lado in (1, -1):
            nl, gl = contar(direcao == lado)
            sel = direcao_consulta == lado
            n[sel], g[sel] = nl[sel], gl[sel]
    with np.errstate(invalid="ignore", divide="ignore"):
        acerto = np.where(n > 0, g / np.maximum(n, 1), np.nan)
    return {"n": n, "ganhos": g, "acerto": acerto}


def minutos_ate_vencimento(entrada_ms: int, folga_min: int = 5) -> int:
    """Produto "Binária" da IQ: vence na próxima marca de 15 min com pelo menos `folga_min` de folga."""
    q = (entrada_ms // QUARTO_MS + 1) * QUARTO_MS
    while q - entrada_ms < folga_min * MIN_MS:
        q += QUARTO_MS
    return int((q - entrada_ms) // MIN_MS)


def veredito(p_ganho: float, payout: float = 0.85) -> str:
    """Uma linha comparando a chance de ganhar (entre apostas decididas) com o empate do payout."""
    be = empate(payout)
    gap = p_ganho - be
    txt = f"ganha {p_ganho:.1%} contra empate de {be:.1%}"
    if abs(gap) < PERTO:
        return f"Perto do empate: {txt}"
    lado = "a favor" if gap > 0 else "contra"
    forca = "Forte" if abs(gap) >= FORTE else "Inclina"
    return f"{forca} {lado}: {txt}"


def wilson_inf(k: int, n: int, z: float = 1.96) -> float:
    if n == 0:
        return 0.0
    p = k / n
    den = 1 + z * z / n
    centro = (p + z * z / (2 * n)) / den
    return centro - z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / den
