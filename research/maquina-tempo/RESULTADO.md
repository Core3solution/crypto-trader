# Máquina do Tempo nas binárias de ETH: resultado (2026-12-20)

Pergunta: usar a Máquina do Tempo (trader-timemachine portada em `trader_core/maquina_tempo.py`) como filtro antes de cada
aposta aumenta o acerto das regras de ETH? Payout 85%, empate 54,05%. Protocolo fixado antes: `PROTOCOLO.md`.

**Resposta: não.** O Monte Carlo puro piora as duas regras e o histórico da regra melhora ~1 pp na descoberta mas zero na
validação. Holdout (2026-07..12) não foi aberto. Continue operando as regras sem esse filtro.

## Como foi adaptada
- Pool: retornos de cada candle de 1 min dos 60 dias anteriores, por minuto do dia (24 h, dá a volta na meia-noite).
- 10.000 sessões simuladas da entrada até o vencimento da Binária (marca de 15 min com >= 5 min), sorteando candles do mesmo
  minuto do dia +-2. Binária não tem stop/alvo: conta só o lado do preço no vencimento.
- Histórico: acerto da própria regra nas apostas já vencidas dos últimos 30/60 dias (o "todas as vezes que o setup disparou").
- 14 testes em `tests/test_maquina_tempo.py` (sem olhar o futuro, semente repetível, meia-noite, folga de 2 bp).

## Descoberta 2023-01..2024-12 (14 variantes)
| regra | filtro | acerto | apostas/dia |
|---|---|---|---|
| R1 ETH 1m rompe 240 (F1) | sem filtro | 56,71% | 13,4 |
| | MC >= 50% | 56,47% | 7,4 |
| | MC >= 52% | 56,50% | 5,1 |
| | histórico 60d >= 54,05% | **57,78%** | 10,5 |
| | histórico 60d >= 56% | 57,84% | 8,8 |
| | histórico 30d | 57,57% | 10,1 |
| | histórico 60d mesma direção | 57,59% | 10,2 |
| | MC + histórico | 57,76% | 5,7 |
| R2 ETH z15 > 2,5 | sem filtro | 57,05% | 7,6 |
| | MC >= 50% | 56,25% | 4,5 |
| | MC >= 52% | 54,40% | 3,1 |
| | histórico 60d | 57,09% | 6,1 |
| | histórico 60d >= 56% | 57,65% | 4,4 |
| | histórico 30d | **58,06%** | 5,6 |
| | histórico 60d mesma direção | 57,72% | 5,4 |
| | MC + histórico | 56,43% | 3,6 |

## Validação 2025-01..2026-06 (só as 2 finalistas)
| | sem filtro | com filtro | ganho | apostas/dia |
|---|---|---|---|---|
| R1 + histórico 60d | 57,18% (n 7.613) | 57,21% (n 7.188) | +0,03 pp | 13,9 -> 13,2 |
| R2 + histórico 30d | 57,34% (n 3.929) | 57,38% (n 3.311) | +0,04 pp | 7,2 -> 6,1 |

Por quê: o Monte Carlo sorteia candles independentes, então não "sabe" que o preço acabou de esticar; ele só mede a deriva do
horário, que é ruído. A vantagem das regras é justamente a reversão depois da esticada, que o sorteio apaga. O histórico ajudou em
2023-24 porque houve meses em que a reversão sumiu; em 2025-26 a regra ficou acima do empate quase o tempo todo e o filtro quase
não cortou nada.

Alerta que apareceu de novo: exigindo movimento a favor > 2 bp (cotação da IQ diferente da Binance), R1 cai para 53,6% e R2 para
54,1% na validação, abaixo ou no empate. Comparar as cotações da IQ com as da Binance continua sendo o teste mais importante.

## As outras skills do day-trader-skill para operar mais (validação 2025-01..2026-06)
Regras já aprovadas antes (F1, F2, F3, F6, F9 e z15), rodando juntas: `carteira.py`, saída em `carteira.txt`.

| regra | apostas/dia | acerto | > 2 bp |
|---|---|---|---|
| F1 ETH 1m rompe240 Binária | 13,9 | 57,2% | 53,6% |
| F2 ETH 1m rompe240 Blitz 5 min | 16,7 | 56,5% | 51,6% |
| F3 ETH 5m Keltner Binária | 11,7 | 55,6% | 52,3% |
| F6 BTC 15m rompe20 Binária | 6,9 | 56,6% | 51,3% |
| F9 SOL 5m rompe240 Binária | 4,3 | 56,5% | 54,5% |
| z15 ETH Binária | 7,2 | 57,3% | 54,1% |
| **Uma por vez por ativo (ETH+BTC+SOL)** | **31,1** | **56,6%** | |

- Juntando tudo, uma aposta por vez em cada ativo: 31 apostas/dia (contra 14 só com F1), mesmo acerto de 56,6%, até 3 abertas
  juntas. Com US$1 por aposta: média +US$1,47/dia, pior dia -US$13,65, 40% dos dias negativos.
- Mas 70% das apostas abertas ao mesmo tempo em ativos diferentes ganham ou perdem juntas (cripto anda junto). São mais apostas,
  não apostas independentes: o risco do dia cresce quase na mesma proporção.

Skill por skill:
- **trader-scanner** (vale): rodar as 6 regras em ETH, BTC e SOL ao mesmo tempo é o que dobra o número de apostas.
- **trader-entry** (vale): vigiar candle a candle e disparar no fechamento é exatamente como os sinais funcionam; é a base de um
  vigia ao vivo para a demo.
- **trader-alerts** (vale): avisar na hora em que um sinal dispara, para quem estiver operando a demo entrar no minuto seguinte.
- **trader-risk e trader-budget** (obrigatórias com mais apostas): aposta fixa pequena, no máximo 3 abertas (tratar as simultâneas
  como uma só no risco), limite de apostas e de perda por dia, pausa após sequência de perdas.
- **trader-exit** (não se aplica): binária não tem stop nem alvo. O análogo é o vencimento; Blitz 5 min dá mais apostas, mas com
  margem menor e reprova no teste de 2 bp.
- **trader-timemachine**: testada acima, não melhora.
- **trader-news, trader-analyst, trader-pelosi, trader-broker**: feitas para ações dos EUA, SEC e Alpaca; não servem para binárias
  de cripto (a IQ não tem API oficial).

Arquivos: `rodar.py` (filtro), `carteira.py` (regras em paralelo), `resultado_desc.csv`, `resultado_val.csv`, `carteira.txt`.
Dados: candles 1m da Binance (espelho S3 do data.binance.vision), 2022-10..2026-12-19.
