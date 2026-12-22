"""Mede séries/segundo na CPU (pesos aleatórios têm o mesmo custo dos reais)."""
import sys, time, csv
import numpy as np, torch
from previsor import criar
from comum import RESULTADOS

torch.set_num_threads(4)
nome = sys.argv[1] if len(sys.argv) > 1 else "aleatorio"
rng = np.random.default_rng(0)
linhas = []
for ctx in (512, 2048):
    m = criar(nome, contexto=ctx, lote=32)
    for lote in (32, 128):
        if nome.startswith("tfm3"):
            m.fc.config = __import__("dataclasses").replace(m.fc.config, per_core_batch_size=lote)
        else:
            m.lote, m._compilado = lote, None
        series = [2000 * np.exp(np.cumsum(rng.normal(0, 5e-4, ctx))) for _ in range(lote)]
        m.prever(series[:lote], 16)  # aquecimento
        t0, n = time.time(), 0
        while time.time() - t0 < 15 or n < 2 * lote:
            p, q = m.prever(series, 16)
            assert np.isfinite(q).all()
            n += lote
        v = n / (time.time() - t0)
        linhas.append((nome, ctx, lote, int(m.flip), round(v, 2)))
        print(linhas[-1], flush=True)
with open(RESULTADOS / f"velocidade_{nome}.csv", "w") as f:
    w = csv.writer(f)
    w.writerow(["modelo", "contexto", "lote", "flip", "series_por_s"])
    w.writerows(linhas)
