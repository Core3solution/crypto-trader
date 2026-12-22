"""Gera as previsões do TimesFM e guarda em cache/ (npz em partes; retomável).

    TFM_PESOS=/caminho/pesos python rodar_timesfm.py            # tudo
    python rodar_timesfm.py --modelo aleatorio --max-pontos 500 # teste de fumaça
"""
import argparse, json, os, time
from pathlib import Path

import numpy as np
import torch

import avaliacao as A
import comum as C
from previsor import criar

CACHE = C.RAIZ / "cache"
LIMITE_CONTEXTO_DIARIO = 512


def etiqueta(a, ctx):
    nome = f"{a.modelo}_ctx{ctx}_{a.espaco}_{a.fim}_flip{a.flip}" + ("_volume" if a.covariaveis else "")
    if a.passo_quarto != 1 or a.passo_regras != 1:  # amostras diferentes não se misturam
        nome += f"_pq{a.passo_quarto}_pr{a.passo_regras}"
    return nome


def impressao_pesos(pesos):
    p = Path(pesos)
    if p.is_dir():
        p = p / "model.safetensors"
    if p.is_file():
        s = p.stat()
        return f"{p.resolve()}:{s.st_size}:{int(s.st_mtime)}"
    return str(pesos)


def carregar_previsao(pasta):
    """Junta as partes de um bloco: dict(ids ordenados, q, pontual) ou None."""
    partes = sorted(Path(pasta).glob("parte_*.npz"))
    if not partes:
        return None
    z = [np.load(p) for p in partes]
    ids, q, pt = (np.concatenate([x[k] for x in z]) for k in ("ids", "q", "pontual"))
    ids, i = np.unique(ids, return_index=True)
    return dict(ids=ids, q=q[i], pontual=pt[i])


def prever_bloco(modelo, nome, b, pasta, a):
    pasta.mkdir(parents=True, exist_ok=True)
    antes = carregar_previsao(pasta)
    falta = np.ones(len(b["ids"]), bool) if antes is None else ~np.isin(b["ids"], antes["ids"])
    idx = np.flatnonzero(falta)
    n_partes = len(list(pasta.glob("parte_*.npz")))
    print(f"  {nome}: {len(b['ids'])} pontos, {len(idx)} a prever", flush=True)
    if not len(idx):
        return
    series = [(d.c.values, d.v.values) for d in (A.dados(*s) for s in b["series"])]
    passos = np.array(b["passos"])
    t0, feito = time.time(), 0
    for ini in range(0, len(idx), a.parte):
        sel = idx[ini: ini + a.parte]
        ctxs, covs = [], []
        for i in sel:
            c, v = series[b["serie"][i]]
            ctxs.append(C.contexto(c, b["f"][i], modelo.contexto))
            covs.append(np.log1p(C.contexto(v, b["f"][i], modelo.contexto))[None, :])
        pt, q = modelo.prever(ctxs, int(passos.max()), covs if a.covariaveis else None)
        ultimo = np.array([x[-1] for x in ctxs])
        q = np.log(np.maximum(q[:, passos - 1], 1e-12) / ultimo[:, None, None])
        pt = np.log(np.maximum(pt[:, passos - 1], 1e-12) / ultimo[:, None])
        assert np.isfinite(q).all(), "previsão com NaN/inf"
        destino = pasta / f"parte_{n_partes:06d}.npz"
        tmp = pasta / "tmp.npz"
        np.savez(tmp, ids=b["ids"][sel], q=q.astype(np.float32), pontual=pt.astype(np.float32))
        tmp.rename(destino)
        n_partes += 1
        feito += len(sel)
        v = feito / (time.time() - t0)
        print(f"    {feito}/{len(idx)}  {v:.1f} séries/s  faltam {(len(idx) - feito) / v / 60:.1f} min", flush=True)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--modelo", default="tfm25", choices=["tfm25", "aleatorio", "tfm3", "tfm3-aleatorio"])
    ap.add_argument("--contextos", default="512,2048", help="contextos para 1m e 1h (diário usa até 512)")
    ap.add_argument("--blocos", default=",".join(A.BLOCOS))
    ap.add_argument("--lote", type=int, default=32)
    ap.add_argument("--espaco", default="log", choices=["log", "preco"])
    ap.add_argument("--fim", default="entrada", choices=["entrada", "sinal"], help="fim do contexto de 1m")
    ap.add_argument("--passo-quarto", type=int, default=1, help="usa 1 a cada N marcas de quarto de hora")
    ap.add_argument("--passo-regras", type=int, default=1, help="usa 1 a cada N disparos de regra")
    ap.add_argument("--max-pontos", type=int, default=0, help="amostra aleatória por bloco (fumaça)")
    ap.add_argument("--covariaveis", action="store_true", help="só tfm3: log do volume como covariável passada")
    ap.add_argument("--parte", type=int, default=512, help="pontos por arquivo de cache")
    a = ap.parse_args()
    if a.covariaveis and not a.modelo.startswith("tfm3"):
        ap.error("--covariaveis só vale para tfm3")
    a.flip = int(os.environ.get("TFM_FLIP", "1") == "1")
    torch.set_num_threads(4)
    blocos = a.blocos.split(",")
    contextos = [int(x) for x in a.contextos.split(",")]
    for ctx in contextos:
        modelos = {}
        for nome in blocos:
            if nome == "diario" and ctx > LIMITE_CONTEXTO_DIARIO and min(contextos) <= LIMITE_CONTEXTO_DIARIO:
                continue  # o diário para em 512 dias: não repete o mesmo cálculo
            tam = min(ctx, LIMITE_CONTEXTO_DIARIO) if nome == "diario" else ctx
            if tam not in modelos:
                modelos[tam] = criar(a.modelo, contexto=tam, lote=a.lote, espaco=a.espaco)
            modelo = modelos[tam]
            pasta = CACHE / etiqueta(a, ctx) / nome
            pasta.mkdir(parents=True, exist_ok=True)
            meta = pasta / "meta.json"
            info = dict(pesos=impressao_pesos(modelo.pesos), contexto=tam)
            if meta.exists() and json.loads(meta.read_text()) != info:
                raise SystemExit(f"{pasta}: cache feito com outros pesos; apague a pasta para refazer")
            meta.write_text(json.dumps(info))
            b = A.bloco(nome, a.fim, a.passo_quarto, a.passo_regras)
            if a.max_pontos and len(b["ids"]) > a.max_pontos:
                s = np.sort(np.random.default_rng(0).choice(len(b["ids"]), a.max_pontos, replace=False))
                b = dict(b, ids=b["ids"][s], f=b["f"][s], serie=b["serie"][s])
            print(f"[{etiqueta(a, ctx)}]", flush=True)
            prever_bloco(modelo, nome, b, pasta, a)
    print("pronto. Agora: python comparar.py", flush=True)


if __name__ == "__main__":
    main()
