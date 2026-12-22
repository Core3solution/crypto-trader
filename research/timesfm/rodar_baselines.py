"""Roda todas as linhas de base (sem TimesFM) e salva CSVs + resultados/BASELINES.md."""
import avaliacao as A
import comum as C


def main():
    C.RESULTADOS.mkdir(exist_ok=True)
    r1, r2, r3 = A.e1(), A.e2(), A.e3()
    for nome, df in (("e1", r1), ("e2", r2), ("e3", r3)):
        df.to_csv(C.RESULTADOS / f"baselines_{nome}.csv", index=False)
    mod = A.eth()["mod"]
    nomes = ["z5", "z15", "z60", "keltner", "pos240", "rsi", "vol_rel", "hora_sin", "hora_cos"]
    coefs = ", ".join(f"{n}={v:+.4f}" for n, v in zip(nomes, mod[-1].coef_[0]))
    principais = r1[r1.metodo.isin(["MOD", "z15", "F1", "cara_ou_coroa", "MOD_todos", "z15_continuo",
                                    "MOD_sem_sobreposicao", "MOD_sem_filtro_treino",
                                    "MOD_sem_filtro_treino_todos", "z15_sem_sobreposicao", "F1_sem_sobreposicao"])]
    principais = principais.sort_values(["h", "conjunto", "metodo", "periodo"])
    texto = f"""# Linhas de base (sem TimesFM)

Break-even com payout de 85%: {100 * C.BREAK_EVEN:.2f}%. `wilson` = limite inferior de 95%.
Empates ficam fora de n. Disparos em minutos seguidos se sobrepõem: o Wilson de "todos os
disparos" é otimista; use as linhas `_sem_sobreposicao` (regra do lab.py).
Coeficientes do MOD recriado (features padronizadas, ajuste só no TREINO): {coefs}

**Atenção:** a pane da Binance de 24/03/2023 (candles parados) gera z5/z15/z60 da ordem de -1e7.
O `MOD` principal tira essas linhas do treino; `MOD_sem_filtro_treino` mantém a fórmula sem filtro.
O modelo usado ao vivo (`modelo_eth.pkl`) não estava disponível para conferir qual caso é o dele.

## E1: direção ETH 1m

{A.md(principais)}
(Tabela completa, com controles e empilhados de 9 features: `baselines_e1.csv`.)

## E2: quantis (pinball médio dos 9 quantis, em pontos-base de retorno log)

{A.md(r2)}
## E3: diário, 12 moedas

Moedas no mesmo dia são correlacionadas e os horizontes de 5/10 dias se sobrepõem: o n efetivo
é muito menor que o n da tabela.

{A.md(r3)}"""
    (C.RESULTADOS / "BASELINES.md").write_text(texto)
    print(texto)


if __name__ == "__main__":
    main()
