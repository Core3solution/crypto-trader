# Pesquisa: clone de gestores (13F) em ações dos EUA

Estudo que originou esta frente: https://claude.ai/artifact/7xcNkUuKNwAntfVYc461wz

## Hipótese

Uma carteira com as maiores apostas de vários gestores **concentrados e de baixo giro**,
montada só com o que estava público na data (13F, com até 45 dias de atraso) e
rebalanceada a cada trimestre, bate o S&P 500 depois de custos e do imposto.

## Regra principal (fixada antes de ver resultado)

- Fonte: "Form 13F Data Sets" da SEC (todos os 13F-HR originais, sem emendas, só ações, sem opções).
- Gestor elegível no trimestre: 10 a 40 ações, pelo menos US$ 1 bi em ações, pelo menos 8
  trimestres de histórico, giro médio (1 − sobreposição de pesos) de até 20% nas últimas 3 trocas.
- Só conta o 13F publicado até a data de rebalanceamento: fim do trimestre + 46 dias (dia útil seguinte).
- Carteira: top 10 de cada gestor (pesos renormalizados), soma de pesos entre gestores,
  20 ações de maior consenso, **pesos iguais**. Compra e segura até o próximo rebalanceamento.
- Custo: 0,10% por lado sobre o giro. Imposto de 15% sobre o ganho anual entra na comparação final.
- Ação que some da base no meio do trimestre (deslistada): dois cenários, vira caixa no último
  preço (otimista) e com −50% (pessimista). O relatório mostra também o peso sem ticker/preço.

Grade de sensibilidade (só para ver se o resultado é frágil, nunca para escolher a melhor):
giro máximo 10/20/30% × 10/20/30 ações.

## Protocolo

| período | uso |
| --- | --- |
| 2013 a 2021 | descoberta |
| 2022 a 2025 | validação (configuração principal precisa bater SPY e RSP) |
| 2026 | travado: `--abrir-2026` uma única vez, só se passar na validação |

Critério para ir à simulação em conta paper: na validação, retorno anual acima do SPY
depois de custos e com o cenário pessimista de deslistadas ainda acima do RSP (S&P com pesos iguais),
e a grade de sensibilidade sem sinal trocado na maioria das 9 variações.

## Limitações conhecidas

- Viés de sobrevivência: o Yahoo não tem preços de ações deslistadas; CUSIPs antigos podem não
  ter ticker na OpenFIGI. Por isso os dois cenários e o peso sem preço no relatório.
- 13F não mostra vendas a descoberto nem caixa do gestor.
- Pesos iguais em 20 ações dos EUA exigem frações de ação com R$ 500 a R$ 1.500.

## Como rodar (no computador do Gustavo)

Os endereços da SEC, OpenFIGI e Yahoo são bloqueados na nuvem do projeto.

```bash
git pull                                   # branch claude/project-thread-0dn12x
pip install -e .                           # pandas e numpy
# no .env: SEC_USER_AGENT=Seu Nome seu@email   (exigência da SEC)
python -m trader_core.acoes.pipeline baixar        # ~50 ZIPs trimestrais; guarda só o resumo (data/acoes/13f)
python -m trader_core.acoes.pipeline rodar --sensibilidade
```

Saída em `reports/acoes/`: `resultado.json`, `carteiras.csv` (gestores e ações de cada
trimestre) e `curva.csv` (clone contra SPY, QQQ e RSP).
