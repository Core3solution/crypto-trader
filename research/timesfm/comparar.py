"""Junta linhas de base e TimesFM nos MESMOS pontos -> resultados/COMPARACAO.md.

Por padrão ignora caches de pesos aleatórios. Com --fumaca usa só eles e grava em
resultados/fumaca/, com aviso: aqueles números NÃO são resultado.
"""
import argparse, re

import pandas as pd

import avaliacao as A
import comum as C
from rodar_timesfm import CACHE, carregar_previsao

AVISO = ("> **TESTE DE FUMAÇA COM PESOS ALEATÓRIOS. Os números 'TFM'/'TimesFM' abaixo são ruído e "
         "não medem nada.**\n\n")


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--fumaca", action="store_true")
    a = ap.parse_args()
    pastas = sorted(p for p in CACHE.glob("*") if p.is_dir() and ("aleatorio" in p.name) == a.fumaca)
    if not pastas:
        raise SystemExit("nenhuma previsão em cache/. Rode rodar_timesfm.py antes.")
    saida = C.RESULTADOS / "fumaca" if a.fumaca else C.RESULTADOS
    saida.mkdir(parents=True, exist_ok=True)
    texto = "# Comparação TimesFM x linhas de base\n\n" + (AVISO if a.fumaca else "")
    texto += (f"Break-even: {100 * C.BREAK_EVEN:.2f}%. Todas as linhas de uma seção usam os mesmos pontos.\n"
              "`top10%/top20%` = maior |P-0,5| dentro do próprio período (seleção ex-post do limiar).\n\n")
    for pasta in pastas:
        m = re.match(r"(.+)_ctx(\d+)_(log|preco)_(entrada|sinal)_flip(\d)", pasta.name)
        fim = m.group(4)
        sub = re.search(r"_pq(\d+)_pr(\d+)", pasta.name)
        pq, pr = (int(sub.group(1)), int(sub.group(2))) if sub else (1, 1)
        prev = {n: carregar_previsao(pasta / n) for n in A.BLOCOS}
        prev = {n: p for n, p in prev.items() if p is not None}
        texto += f"## {pasta.name}\n\n"
        cob = []
        for n, p in prev.items():
            total = A.bloco(n, fim, pq, pr)["ids"]
            cob.append(f"{n} {A.alinhar(p, total)[0].sum()}/{len(total)}")
        texto += "Pontos previstos / total do bloco: " + ", ".join(cob) + "\n\n"
        tabelas = {}
        if "eth1m" in prev:
            tabelas["e1"] = A.e1(prev["eth1m"], fim=fim, passo_quarto=pq, passo_regras=pr)
        if any(n in prev for n in ("eth1m", "btc1m", "eth1h", "btc1h")):
            tabelas["e2"] = A.e2(prev, fim=fim, passo_quarto=pq)
        if "diario" in prev:
            tabelas["e3"] = A.e3(prev["diario"])
        for nome, df in tabelas.items():
            df.to_csv(saida / f"{nome}_{pasta.name}.csv", index=False)
            if nome == "e1":
                df = df.sort_values(["h", "conjunto", "metodo", "periodo"])
            titulo = {"e1": "E1: direção ETH 1m", "e2": "E2: quantis", "e3": "E3: diário"}[nome]
            texto += f"### {titulo}\n\n{A.md(df)}\n"
    destino = saida / "COMPARACAO.md"
    destino.write_text(texto)
    print("gravado em", destino)


if __name__ == "__main__":
    main()
