"""Definição dos pontos de decisão e métricas dos experimentos E1, E2 e E3.

Usado por rodar_baselines.py (sem previsões), rodar_timesfm.py (só os pontos) e comparar.py
(linhas de base e TimesFM exatamente nos MESMOS pontos).

Uma "previsão" é um dict: ids (ordenados), q [n, len(passos), 9] e pontual [n, len(passos)],
ambos em retorno log em relação ao último fechamento do contexto (índice f).
"""
from functools import lru_cache

import numpy as np
import pandas as pd
from sklearn.metrics import roc_auc_score

import comum as C

HS_1M = (5, 15)
HS_D = (1, 5, 10)
H_1H = 24
HORA_MS = 3_600_000
DIA_MS = 86_400_000


# ------------------------------------------------------------------ preparação
@lru_cache(maxsize=None)
def dados(moeda, intervalo):
    return C.carregar(moeda, intervalo)


@lru_cache(maxsize=None)
def eth():
    """Tudo do ETH 1m: features, modelo MOD (ajustado só no TREINO), regras e pontos."""
    d = dados("ETH", "1m")
    t, h, l, c = (d[k].values for k in "t h l c".split())
    X = C.features_mod(d)
    mod = C.treinar_mod(d, X)
    ok = np.isfinite(X).all(axis=1)
    p = np.full(len(c), np.nan)
    p[ok] = mod.predict_proba(X[ok])[:, 1]
    p_bruto = np.full(len(c), np.nan)  # variante com a pane de 2023 dentro do treino
    p_bruto[ok] = C.treinar_mod(d, X, limpar=False).predict_proba(X[ok])[:, 1]
    dirs = {"z15": C.regra_z15(c), "F1": C.regra_f1(h, l, c),
            "MOD": C.direcao_mod(np.nan_to_num(p, nan=0.5))}
    # probabilidade de cada regra ganhar, medida no TREINO (para Brier/AUC das regras)
    acerto_treino = {}
    for nome, dr in dirs.items():
        m = np.flatnonzero((dr != 0) & C.no_periodo(t, C.TREINO))
        m = C.pontos_validos(t, m[m >= 300], 15)
        m = m[t[m + 16] < C.TREINO[1]]
        for hz in HS_1M:
            acerto_treino[nome, hz] = C.placar(dr[m], c[m + 1 + hz] - c[m + 1])[1]
    return dict(t=t, c=c, X=X, p=p, p_bruto=p_bruto, mod=mod, dirs=dirs, z=np.nan_to_num(C.z15(c)),
                acerto_treino=acerto_treino)


def _validos_1m(t, m):
    """Sinal no TESTE com vencimento de 15 min existente e contíguo."""
    m = m[C.no_periodo(t[m], C.TESTE)]
    return C.pontos_validos(t, m, 15)


def quartos(moeda, passo=1):
    t = dados(moeda, "1m").t.values
    m = C.marcas_de_quarto(t)
    m = m[((t[m] + C.MIN_MS) // (15 * C.MIN_MS)) % passo == 0]
    return _validos_1m(t, m)


def disparos(regra, passo=1):
    e = eth()
    return _validos_1m(e["t"], np.flatnonzero(e["dirs"][regra] != 0))[::passo]


# ------------------------------------------------------------------ blocos a prever
def bloco(nome, fim="entrada", passo_quarto=1, passo_regras=1):
    """Pontos de um bloco: ids, moeda, intervalo, fim do contexto (f) e passos à frente.

    fim="entrada": contexto de 1m termina no fechamento de e=m+1 (preço de entrada).
    fim="sinal":   termina em m (só o que a regra ao vivo conhece); o alvo vira h+1 passos.
    """
    if nome in ("eth1m", "btc1m"):
        moeda = nome[:3].upper()
        m = quartos(moeda, passo_quarto)
        if moeda == "ETH":
            m = np.unique(np.concatenate([m] + [disparos(r, passo_regras) for r in ("z15", "F1", "MOD")]))
        atraso = 1 if fim == "entrada" else 0
        passos = tuple(h + 1 - atraso for h in (HS_1M if moeda == "ETH" else (15,)))
        return dict(ids=m, f=m + atraso, passos=passos, series=[(moeda, "1m")], serie=np.zeros(len(m), int))
    if nome in ("eth1h", "btc1h"):
        moeda = nome[:3].upper()
        t = dados(moeda, "1h").t.values
        i = np.flatnonzero(C.no_periodo(t + HORA_MS, C.TESTE))
        i = C.pontos_validos(t, i, H_1H, atraso=0, passo_ms=HORA_MS)
        return dict(ids=i, f=i, passos=(H_1H,), series=[(moeda, "1h")], serie=np.zeros(len(i), int))
    if nome == "diario":
        ids, f, serie = [], [], []
        for k, moeda in enumerate(C.MOEDAS):
            t = dados(moeda, "1d").t.values
            i = np.flatnonzero(C.no_periodo(t, C.TESTE))
            i = C.pontos_validos(t, i, max(HS_D), atraso=0, passo_ms=DIA_MS)
            ids.append(k * 100_000 + i), f.append(i), serie.append(np.full(len(i), k))
        return dict(ids=np.concatenate(ids), f=np.concatenate(f), passos=HS_D,
                    series=[(m, "1d") for m in C.MOEDAS], serie=np.concatenate(serie))
    raise ValueError(nome)


BLOCOS = ("eth1m", "btc1m", "eth1h", "btc1h", "diario")


def alinhar(previsao, ids):
    """(máscara dos ids presentes na previsão, posições correspondentes)."""
    if previsao is None:
        return np.ones(len(ids), bool), None
    pos = np.clip(np.searchsorted(previsao["ids"], ids), 0, len(previsao["ids"]) - 1)
    tem = previsao["ids"][pos] == ids
    return tem, pos[tem]


# ------------------------------------------------------------------ E1: direção 1m
def _linha(periodo, h, conjunto, metodo, direcao, mov, p=None):
    n, acerto, wl = C.placar(direcao, mov)
    r = dict(periodo=periodo, h=h, conjunto=conjunto, metodo=metodo, n=n, acerto=acerto,
             wilson=wl, auc=np.nan, brier=np.nan)
    if p is not None and len(p):
        ok = mov != 0
        y = (mov[ok] > 0).astype(int)
        if len(y):
            r["brier"] = float(np.mean((p[ok] - y) ** 2))
            if 0 < y.sum() < len(y):
                r["auc"] = float(roc_auc_score(y, p[ok]))
    return r


def _mais_confiantes(p, frac):
    sel = np.zeros(len(p), bool)  # exatamente a fração pedida, mesmo com empates
    sel[np.argsort(-np.abs(p - 0.5), kind="stable")[: int(round(frac * len(p)))]] = True
    return sel


def e1(previsao=None, fim="entrada", passo_quarto=1, passo_regras=1):
    """previsao: previsão do bloco eth1m. Sem ela, só as linhas de base."""
    e = eth()
    t, c, X, pm = e["t"], e["c"], e["X"], e["p"]
    linhas = []
    atraso = 1 if fim == "entrada" else 0

    def tfm_p(m, k):
        """(máscara dos pontos previstos, P(alta), largura q10-q90)."""
        tem, pos = alinhar(previsao, m)
        q = previsao["q"][pos, k]
        return tem, C.p_alta(q), q[:, 8] - q[:, 0]

    for k, h in enumerate(HS_1M):
        mov_de = lambda m: c[m + 1 + h] - c[m + 1]
        for periodo, per in C.PERIODOS.items():
            # ---- pontos de quarto de hora
            m = quartos("ETH", passo_quarto)
            m = m[C.no_periodo(t[m], per)]
            m = m[alinhar(previsao, m)[0]]
            mov = mov_de(m)

            def add(metodo, direcao, p=None, sel=slice(None), conj="quarto"):
                linhas.append(_linha(periodo, h, conj, metodo, direcao[sel], mov[sel],
                                     None if p is None else p[sel]))

            moeda = np.random.default_rng(1).choice([-1, 1], len(m))
            add("cara_ou_coroa", moeda, np.full(len(m), 0.5))
            add("MOD_todos", np.sign(pm[m] - 0.5), pm[m])
            for frac in (0.1, 0.2):
                add(f"MOD_top{int(frac * 100)}%", np.sign(pm[m] - 0.5), pm[m], _mais_confiantes(pm[m], frac))
            pb = e["p_bruto"]
            add("MOD_sem_filtro_treino_todos", np.sign(pb[m] - 0.5), pb[m])
            z = e["z"][m]
            add("z15_continuo", -np.sign(z), 1 / (1 + np.exp(z)))
            f1 = e["dirs"]["F1"][m]
            a = e["acerto_treino"]["F1", h]
            add("F1", f1, np.where(f1 > 0, a, np.where(f1 < 0, 1 - a, 0.5)))
            ret1 = c[m + 1] - c[m]  # controle: fade do último minuto (o que o contexto em e conhece a mais)
            add("controle_fade_1min", -np.sign(ret1))
            if previsao is not None and len(m):
                _, p, _ = tfm_p(m, k)
                add("TFM_todos", np.sign(p - 0.5), p)
                for frac in (0.1, 0.2):
                    add(f"TFM_top{int(frac * 100)}%", np.sign(p - 0.5), p, _mais_confiantes(p, frac))
            # ---- variante do MOD treinada sem tirar a pane (nos disparos dela mesma)
            pb = e["p_bruto"]
            mb = _validos_1m(t, np.flatnonzero(C.direcao_mod(np.nan_to_num(pb, nan=0.5)) != 0))[::passo_regras]
            mb = mb[C.no_periodo(t[mb], per)]
            mb = mb[alinhar(previsao, mb)[0]]
            linhas.append(_linha(periodo, h, "disparos_MOD_sem_filtro", "MOD_sem_filtro_treino",
                                 C.direcao_mod(pb[mb]), mov_de(mb), pb[mb]))
            # ---- minutos em que cada regra dispara
            for regra in ("z15", "F1", "MOD"):
                mr = disparos(regra, passo_regras)
                mr = mr[C.no_periodo(t[mr], per)]
                mr = mr[alinhar(previsao, mr)[0]]
                if not len(mr):
                    continue
                dr = e["dirs"][regra][mr]
                a = e["acerto_treino"][regra, h]
                pr = pm[mr] if regra == "MOD" else np.where(dr > 0, a, 1 - a)
                mov = mov_de(mr)
                conj = f"disparos_{regra}"
                add(regra, dr, pr, conj=conj)
                sel = np.isin(mr, C.sem_sobreposicao(mr, h))
                add(f"{regra}_sem_sobreposicao", dr, pr, sel, conj=conj)
                ret1 = c[mr + 1] - c[mr]
                add(f"{regra}+filtro_controle_1min", np.where(np.sign(-ret1) == dr, dr, 0), conj=conj)
                if previsao is not None:
                    _, p, _ = tfm_p(mr, k)
                    add("TFM_nos_disparos", np.sign(p - 0.5), p, conj=conj)
                    concorda = np.where(np.sign(p - 0.5) == dr, dr, 0)
                    add(f"{regra}+TFM_concorda", concorda, conj=conj)
                    add(f"{regra}+TFM_concorda_sem_sobrep", np.where(sel, concorda, 0), conj=conj)
                    add(f"{regra}+TFM_discorda", np.where(np.sign(p - 0.5) == -dr, dr, 0), conj=conj)
        # ---- empilhados: ajusta no TESTE_A, mede no TESTE_B
        linhas += _empilhados(previsao, k, h, fim, passo_quarto, passo_regras)
    return pd.DataFrame(linhas).drop_duplicates(["periodo", "h", "conjunto", "metodo"])


def _empilhados(previsao, k, h, fim, passo_quarto, passo_regras):
    e = eth()
    t, c, X = e["t"], e["c"], e["X"]
    m = quartos("ETH", passo_quarto)
    m = m[alinhar(previsao, m)[0]]
    a = m[C.no_periodo(t[m], C.TESTE_A) & (t[m + 1 + h] < C.TESTE_B[0])]
    b = m[C.no_periodo(t[m], C.TESTE_B)]
    if len(a) < 100 or len(b) < 30:
        return []

    def montar(mm, extras):
        cols = [X[mm]]
        if "ret1" in extras:
            cols.append(np.log(c[mm + 1] / c[mm])[:, None])
        if "tfm" in extras:
            _, pos = alinhar(previsao, mm)
            q = previsao["q"][pos, k]
            cols.append(np.column_stack([C.p_alta(q), q[:, 8] - q[:, 0]]))
        return np.hstack(cols)

    variantes = {"9feat_refit_A": (), "9feat+ret1_refit_A": ("ret1",)}
    if previsao is not None:
        variantes.update({"9feat+TFM_refit_A": ("tfm",), "9feat+ret1+TFM_refit_A": ("ret1", "tfm")})
    linhas = []
    alvos = [("quarto", b)]
    for regra in ("z15", "F1", "MOD"):
        mr = disparos(regra, passo_regras)
        mr = mr[C.no_periodo(t[mr], C.TESTE_B)]
        alvos.append((f"disparos_{regra}", mr[alinhar(previsao, mr)[0]]))
    for nome, extras in variantes.items():
        modelo = C.ajustar_logistica(montar(a, extras), (c[a + 1 + h] > c[a + 1]).astype(int))
        for conj, mm in alvos:
            if not len(mm):
                continue
            p = modelo.predict_proba(montar(mm, extras))[:, 1]
            mov = c[mm + 1 + h] - c[mm + 1]
            if conj == "quarto":
                linhas.append(_linha("TESTE_B", h, conj, nome, np.sign(p - 0.5), mov, p))
                linhas.append(_linha("TESTE_B", h, conj, nome + "_p>=0.56", C.direcao_mod(p), mov, p))
            else:  # filtro: só aposta a regra quando o empilhado concorda
                dr = e["dirs"][conj.split("_")[1]][mm]
                filtro = np.where(np.sign(p - 0.5) == dr, dr, 0)
                linhas.append(_linha("TESTE_B", h, conj, nome + "_concorda", filtro, mov))
    return linhas


# ------------------------------------------------------------------ E2: quantis
def _linha_q(ativo, intervalo, periodo, metodo, y, q):
    cob, larg = C.cobertura_largura(y, q)
    return dict(ativo=ativo, intervalo=intervalo, periodo=periodo, metodo=metodo, n=len(y),
                pinball_bps=1e4 * float(C.pinball(y, q).mean()), cobertura_80=cob, largura_bps=1e4 * larg)


def e2(previsoes=None, fim="entrada", passo_quarto=1):
    """previsoes: {bloco: previsão} para eth1m, btc1m, eth1h, btc1h (ou None)."""
    linhas = []
    for nome, intervalo, h in (("eth1m", "1m", 15), ("btc1m", "1m", 15), ("eth1h", "1h", 24), ("btc1h", "1h", 24)):
        previsao = None if previsoes is None else previsoes.get(nome)
        if previsoes is not None and previsao is None:
            continue
        moeda = nome[:3].upper()
        d = dados(moeda, intervalo)
        t, c = d.t.values, d.c.values
        if intervalo == "1m":
            m = quartos(moeda, passo_quarto)
            atraso = 1 if fim == "entrada" else 0
            f, passo = m + atraso, h + 1 - atraso
        else:
            b = bloco(nome)
            m, f, passo = b["ids"], b["f"], h
        tem, pos = alinhar(previsao, m)
        m, f = m[tem], f[tem]
        y = np.log(c[f + passo] / c[f])
        bases = C.tres_bases(c, f, passo)
        if previsao is not None:
            k = list(bloco(nome, fim)["passos"]).index(passo) if intervalo == "1m" else 0
            bases["TimesFM"] = previsao["q"][pos, k]
        for periodo, per in C.PERIODOS.items():
            s = C.no_periodo(t[m], per)
            if s.any():
                linhas += [_linha_q(moeda, intervalo, periodo, n, y[s], q[s]) for n, q in bases.items()]
    return pd.DataFrame(linhas)


# ------------------------------------------------------------------ E3: diário, 12 moedas
def _spearman(score, ret, dia):
    df = pd.DataFrame(dict(s=score, r=ret, d=dia))
    if df.s.nunique() < 2:
        return np.nan, np.nan
    por_dia = [g.s.rank().corr(g.r.rank()) for _, g in df.groupby("d") if len(g) >= 3 and g.s.nunique() > 1]
    return (float(np.nanmean(por_dia)) if por_dia else np.nan), float(df.s.rank().corr(df.r.rank()))


def e3(previsao=None):
    b = bloco("diario")
    tem, pos = alinhar(previsao, b["ids"])
    ids, f, serie = b["ids"][tem], b["f"][tem], b["serie"][tem]
    linhas = []
    for k, h in enumerate(HS_D):
        y, dia, mom = np.empty(len(ids)), np.empty(len(ids), np.int64), np.empty(len(ids))
        bases = {n: np.empty((len(ids), 9)) for n in ("gauss_60", "gauss_ewma", "empirico_1440")}
        for s, moeda in enumerate(C.MOEDAS):
            sel = serie == s
            if not sel.any():
                continue
            d = dados(moeda, "1d")
            t, c, i = d.t.values, d.c.values, f[sel]
            y[sel], dia[sel] = np.log(c[i + h] / c[i]), t[i]
            mom[sel] = np.log(c[i] / c[i - 20])
            for n, q in C.tres_bases(c, i, h).items():
                bases[n][sel] = q
        if previsao is not None:
            bases["TimesFM"] = previsao["q"][pos, k]
        for periodo, per in C.PERIODOS.items():
            s = C.no_periodo(dia, per)
            if not s.any():
                continue

            def add(metodo, score=None, direcao=None, q=None):
                r = dict(periodo=periodo, h=h, metodo=metodo, n=int(s.sum()), acerto=np.nan, wilson=np.nan,
                         spearman_dia=np.nan, spearman_pool=np.nan, pinball_bps=np.nan,
                         cobertura_80=np.nan, largura_bps=np.nan)
                if direcao is not None:
                    r["n"], r["acerto"], r["wilson"] = C.placar(direcao[s], y[s])
                if score is not None:
                    r["spearman_dia"], r["spearman_pool"] = _spearman(score[s], y[s], dia[s])
                if q is not None:
                    r["pinball_bps"] = 1e4 * float(C.pinball(y[s], q[s]).mean())
                    cob, larg = C.cobertura_largura(y[s], q[s])
                    r["cobertura_80"], r["largura_bps"] = cob, 1e4 * larg
                linhas.append(r)

            add("sempre_alta", direcao=np.ones(len(y)))
            add("mesmo_sinal_20d", score=mom, direcao=np.sign(mom))
            for n, q in bases.items():
                if n.startswith("gauss"):  # mediana zero: sem direção nem ordenação
                    add(n, q=q)
                elif n == "TimesFM":
                    add(n, score=q[:, 4], direcao=np.sign(C.p_alta(q) - 0.5), q=q)
                else:
                    add(n, score=q[:, 4], direcao=np.sign(q[:, 4]), q=q)
    return pd.DataFrame(linhas)


# ------------------------------------------------------------------ saída
def md(df):
    def fmt(col, v):
        if isinstance(v, float):
            if np.isnan(v):
                return "-"
            if col in ("acerto", "wilson", "cobertura_80"):
                return f"{100 * v:.2f}%"
            if col in ("auc", "brier", "spearman_dia", "spearman_pool"):
                return f"{v:.4f}"
            return f"{v:.3f}" if abs(v) < 100 else f"{v:.1f}"
        return str(v)
    cab = "| " + " | ".join(df.columns) + " |\n|" + "---|" * len(df.columns) + "\n"
    return cab + "".join("| " + " | ".join(fmt(c, v) for c, v in zip(df.columns, r)) + " |\n"
                         for r in df.itertuples(index=False))
