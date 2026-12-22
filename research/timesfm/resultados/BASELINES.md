# Linhas de base (sem TimesFM)

Break-even com payout de 85%: 54.05%. `wilson` = limite inferior de 95%.
Empates ficam fora de n. Disparos em minutos seguidos se sobrepõem: o Wilson de "todos os
disparos" é otimista; use as linhas `_sem_sobreposicao` (regra do lab.py).
Coeficientes do MOD recriado (features padronizadas, ajuste só no TREINO): z5=+0.0034, z15=-0.0059, z60=+0.0068, keltner=-0.0893, pos240=-0.0359, rsi=-0.0150, vol_rel=+0.0059, hora_sin=-0.0079, hora_cos=+0.0151

**Atenção:** a pane da Binance de 24/03/2023 (candles parados) gera z5/z15/z60 da ordem de -1e7.
O `MOD` principal tira essas linhas do treino; `MOD_sem_filtro_treino` mantém a fórmula sem filtro.
O modelo usado ao vivo (`modelo_eth.pkl`) não estava disponível para conferir qual caso é o dele.

## E1: direção ETH 1m

| periodo | h | conjunto | metodo | n | acerto | wilson | auc | brier |
|---|---|---|---|---|---|---|---|---|
| TESTE_A | 5 | disparos_F1 | F1 | 3245 | 55.01% | 53.29% | 0.5520 | 0.2475 |
| TESTE_B | 5 | disparos_F1 | F1 | 2323 | 58.76% | 56.75% | 0.5873 | 0.2433 |
| TESTE_A | 5 | disparos_F1 | F1_sem_sobreposicao | 2473 | 55.20% | 53.23% | 0.5532 | 0.2473 |
| TESTE_B | 5 | disparos_F1 | F1_sem_sobreposicao | 1838 | 59.14% | 56.88% | 0.5909 | 0.2428 |
| TESTE_A | 5 | disparos_MOD | MOD | 12382 | 54.19% | 53.31% | 0.5350 | 0.2495 |
| TESTE_B | 5 | disparos_MOD | MOD | 10746 | 56.95% | 56.01% | 0.5562 | 0.2455 |
| TESTE_A | 5 | disparos_MOD | MOD_sem_sobreposicao | 3456 | 54.46% | 52.79% | 0.5393 | 0.2491 |
| TESTE_B | 5 | disparos_MOD | MOD_sem_sobreposicao | 2982 | 58.05% | 56.27% | 0.5621 | 0.2441 |
| TESTE_A | 5 | disparos_MOD_sem_filtro | MOD_sem_filtro_treino | 12502 | 54.29% | 53.41% | 0.5338 | 0.2494 |
| TESTE_B | 5 | disparos_MOD_sem_filtro | MOD_sem_filtro_treino | 10749 | 56.64% | 55.70% | 0.5564 | 0.2459 |
| TESTE_A | 5 | disparos_z15 | z15 | 3850 | 54.42% | 52.84% | 0.5450 | 0.2481 |
| TESTE_B | 5 | disparos_z15 | z15 | 3194 | 57.58% | 55.85% | 0.5759 | 0.2448 |
| TESTE_A | 5 | disparos_z15 | z15_sem_sobreposicao | 1376 | 55.52% | 52.89% | 0.5550 | 0.2470 |
| TESTE_B | 5 | disparos_z15 | z15_sem_sobreposicao | 1158 | 58.98% | 56.12% | 0.5907 | 0.2433 |
| TESTE_A | 5 | quarto | F1 | 184 | 51.09% | 43.92% | 0.5003 | 0.2500 |
| TESTE_B | 5 | quarto | F1 | 118 | 60.17% | 51.15% | 0.5021 | 0.2499 |
| TESTE_A | 5 | quarto | MOD_sem_filtro_treino_todos | 14474 | 52.94% | 52.13% | 0.5380 | 0.2489 |
| TESTE_B | 5 | quarto | MOD_sem_filtro_treino_todos | 11684 | 53.00% | 52.10% | 0.5427 | 0.2488 |
| TESTE_A | 5 | quarto | MOD_todos | 14474 | 52.76% | 51.94% | 0.5386 | 0.2489 |
| TESTE_B | 5 | quarto | MOD_todos | 11684 | 53.00% | 52.09% | 0.5432 | 0.2487 |
| TESTE_A | 5 | quarto | cara_ou_coroa | 14474 | 49.78% | 48.96% | 0.5000 | 0.2500 |
| TESTE_B | 5 | quarto | cara_ou_coroa | 11684 | 49.38% | 48.48% | 0.5000 | 0.2500 |
| TESTE_A | 5 | quarto | z15_continuo | 14462 | 53.35% | 52.53% | 0.5414 | 0.2749 |
| TESTE_B | 5 | quarto | z15_continuo | 11674 | 51.94% | 51.03% | 0.5338 | 0.2765 |
| TESTE_A | 15 | disparos_F1 | F1 | 3247 | 55.81% | 54.09% | 0.5602 | 0.2467 |
| TESTE_B | 15 | disparos_F1 | F1 | 2326 | 58.25% | 56.24% | 0.5832 | 0.2435 |
| TESTE_A | 15 | disparos_F1 | F1_sem_sobreposicao | 1878 | 56.44% | 54.19% | 0.5648 | 0.2458 |
| TESTE_B | 15 | disparos_F1 | F1_sem_sobreposicao | 1420 | 58.24% | 55.66% | 0.5832 | 0.2436 |
| TESTE_A | 15 | disparos_MOD | MOD | 12394 | 54.65% | 53.77% | 0.5384 | 0.2488 |
| TESTE_B | 15 | disparos_MOD | MOD | 10754 | 58.30% | 57.37% | 0.5701 | 0.2432 |
| TESTE_A | 15 | disparos_MOD | MOD_sem_sobreposicao | 2034 | 55.60% | 53.44% | 0.5574 | 0.2469 |
| TESTE_B | 15 | disparos_MOD | MOD_sem_sobreposicao | 1770 | 59.21% | 56.90% | 0.5871 | 0.2422 |
| TESTE_A | 15 | disparos_MOD_sem_filtro | MOD_sem_filtro_treino | 12515 | 54.62% | 53.75% | 0.5356 | 0.2489 |
| TESTE_B | 15 | disparos_MOD_sem_filtro | MOD_sem_filtro_treino | 10756 | 58.00% | 57.06% | 0.5705 | 0.2436 |
| TESTE_A | 15 | disparos_z15 | z15 | 3851 | 56.43% | 54.86% | 0.5669 | 0.2459 |
| TESTE_B | 15 | disparos_z15 | z15 | 3198 | 57.97% | 56.25% | 0.5760 | 0.2439 |
| TESTE_A | 15 | disparos_z15 | z15_sem_sobreposicao | 1007 | 57.50% | 54.42% | 0.5756 | 0.2445 |
| TESTE_B | 15 | disparos_z15 | z15_sem_sobreposicao | 841 | 59.81% | 56.46% | 0.5966 | 0.2415 |
| TESTE_A | 15 | quarto | F1 | 185 | 50.27% | 43.13% | 0.5001 | 0.2500 |
| TESTE_B | 15 | quarto | F1 | 118 | 58.47% | 49.45% | 0.5017 | 0.2499 |
| TESTE_A | 15 | quarto | MOD_sem_filtro_treino_todos | 14480 | 53.12% | 52.31% | 0.5420 | 0.2489 |
| TESTE_B | 15 | quarto | MOD_sem_filtro_treino_todos | 11701 | 53.09% | 52.18% | 0.5471 | 0.2485 |
| TESTE_A | 15 | quarto | MOD_todos | 14480 | 52.94% | 52.13% | 0.5426 | 0.2488 |
| TESTE_B | 15 | quarto | MOD_todos | 11701 | 53.22% | 52.31% | 0.5476 | 0.2485 |
| TESTE_A | 15 | quarto | cara_ou_coroa | 14480 | 49.67% | 48.85% | 0.5000 | 0.2500 |
| TESTE_B | 15 | quarto | cara_ou_coroa | 11701 | 49.96% | 49.06% | 0.5000 | 0.2500 |
| TESTE_A | 15 | quarto | z15_continuo | 14468 | 53.37% | 52.55% | 0.5439 | 0.2745 |
| TESTE_B | 15 | quarto | z15_continuo | 11691 | 52.67% | 51.77% | 0.5424 | 0.2739 |

(Tabela completa, com controles e empilhados de 9 features: `baselines_e1.csv`.)

## E2: quantis (pinball médio dos 9 quantis, em pontos-base de retorno log)

| ativo | intervalo | periodo | metodo | n | pinball_bps | cobertura_80 | largura_bps |
|---|---|---|---|---|---|---|---|
| ETH | 1m | TESTE_A | gauss_60 | 14496 | 9.848 | 82.77% | 84.376 |
| ETH | 1m | TESTE_A | gauss_ewma | 14496 | 9.817 | 81.76% | 82.076 |
| ETH | 1m | TESTE_A | empirico_1440 | 14496 | 9.992 | 79.19% | 73.638 |
| ETH | 1m | TESTE_B | gauss_60 | 11710 | 7.957 | 83.03% | 67.919 |
| ETH | 1m | TESTE_B | gauss_ewma | 11710 | 7.932 | 81.99% | 66.170 |
| ETH | 1m | TESTE_B | empirico_1440 | 11710 | 8.005 | 79.86% | 59.349 |
| BTC | 1m | TESTE_A | gauss_60 | 14496 | 6.912 | 82.10% | 58.777 |
| BTC | 1m | TESTE_A | gauss_ewma | 14496 | 6.894 | 81.15% | 57.352 |
| BTC | 1m | TESTE_A | empirico_1440 | 14496 | 7.068 | 78.90% | 52.348 |
| BTC | 1m | TESTE_B | gauss_60 | 11710 | 6.264 | 82.25% | 53.364 |
| BTC | 1m | TESTE_B | gauss_ewma | 11710 | 6.254 | 80.93% | 52.199 |
| BTC | 1m | TESTE_B | empirico_1440 | 11710 | 6.339 | 79.35% | 47.722 |
| ETH | 1h | TESTE_A | gauss_60 | 3624 | 110.9 | 76.55% | 875.2 |
| ETH | 1h | TESTE_A | gauss_ewma | 3624 | 111.0 | 77.07% | 863.8 |
| ETH | 1h | TESTE_A | empirico_1440 | 3624 | 111.7 | 76.38% | 803.3 |
| ETH | 1h | TESTE_B | gauss_60 | 2904 | 87.066 | 79.24% | 727.6 |
| ETH | 1h | TESTE_B | gauss_ewma | 2904 | 87.162 | 77.65% | 712.3 |
| ETH | 1h | TESTE_B | empirico_1440 | 2904 | 87.642 | 84.33% | 783.0 |
| BTC | 1h | TESTE_A | gauss_60 | 3624 | 75.162 | 79.28% | 608.5 |
| BTC | 1h | TESTE_A | gauss_ewma | 3624 | 75.191 | 78.50% | 600.8 |
| BTC | 1h | TESTE_A | empirico_1440 | 3624 | 75.644 | 74.64% | 495.5 |
| BTC | 1h | TESTE_B | gauss_60 | 2904 | 65.602 | 78.75% | 555.2 |
| BTC | 1h | TESTE_B | gauss_ewma | 2904 | 65.582 | 77.00% | 544.5 |
| BTC | 1h | TESTE_B | empirico_1440 | 2904 | 65.745 | 82.47% | 586.2 |

## E3: diário, 12 moedas

Moedas no mesmo dia são correlacionadas e os horizontes de 5/10 dias se sobrepõem: o n efetivo
é muito menor que o n da tabela.

| periodo | h | metodo | n | acerto | wilson | spearman_dia | spearman_pool | pinball_bps | cobertura_80 | largura_bps |
|---|---|---|---|---|---|---|---|---|---|---|
| TESTE_A | 1 | sempre_alta | 1807 | 41.73% | 39.47% | - | - | - | - | - |
| TESTE_A | 1 | mesmo_sinal_20d | 1807 | 52.57% | 50.27% | 0.0119 | -0.0318 | - | - | - |
| TESTE_A | 1 | gauss_60 | 1812 | - | - | - | - | 115.1 | 84.33% | 976.1 |
| TESTE_A | 1 | gauss_ewma | 1812 | - | - | - | - | 115.6 | 83.17% | 988.2 |
| TESTE_A | 1 | empirico_1440 | 1768 | 52.55% | 50.21% | 0.1282 | 0.0657 | 114.2 | 82.01% | 867.9 |
| TESTE_B | 1 | sempre_alta | 1335 | 48.01% | 45.34% | - | - | - | - | - |
| TESTE_B | 1 | mesmo_sinal_20d | 1334 | 49.40% | 46.72% | 0.0058 | -0.0179 | - | - | - |
| TESTE_B | 1 | gauss_60 | 1344 | - | - | - | - | 78.034 | 87.50% | 776.1 |
| TESTE_B | 1 | gauss_ewma | 1344 | - | - | - | - | 76.671 | 84.75% | 712.5 |
| TESTE_B | 1 | empirico_1440 | 1236 | 52.27% | 49.48% | 0.1094 | 0.0506 | 77.426 | 90.48% | 824.4 |
| TESTE_A | 5 | sempre_alta | 1812 | 37.58% | 35.38% | - | - | - | - | - |
| TESTE_A | 5 | mesmo_sinal_20d | 1812 | 52.37% | 50.07% | -0.0388 | -0.1152 | - | - | - |
| TESTE_A | 5 | gauss_60 | 1812 | - | - | - | - | 245.4 | 83.55% | 2182.5 |
| TESTE_A | 5 | gauss_ewma | 1812 | - | - | - | - | 247.5 | 82.40% | 2209.8 |
| TESTE_A | 5 | empirico_1440 | 1812 | 53.97% | 51.67% | 0.2252 | 0.0742 | 240.6 | 82.01% | 2016.8 |
| TESTE_B | 5 | sempre_alta | 1342 | 45.38% | 42.73% | - | - | - | - | - |
| TESTE_B | 5 | mesmo_sinal_20d | 1341 | 50.48% | 47.81% | -0.0051 | -0.0093 | - | - | - |
| TESTE_B | 5 | gauss_60 | 1344 | - | - | - | - | 177.9 | 86.76% | 1735.4 |
| TESTE_B | 5 | gauss_ewma | 1344 | - | - | - | - | 174.9 | 84.90% | 1593.2 |
| TESTE_B | 5 | empirico_1440 | 1342 | 52.53% | 49.86% | 0.1957 | 0.0499 | 174.5 | 92.11% | 1927.5 |
| TESTE_A | 10 | sempre_alta | 1810 | 32.54% | 30.42% | - | - | - | - | - |
| TESTE_A | 10 | mesmo_sinal_20d | 1810 | 53.59% | 51.29% | -0.0702 | -0.1788 | - | - | - |
| TESTE_A | 10 | gauss_60 | 1812 | - | - | - | - | 359.8 | 80.74% | 3086.6 |
| TESTE_A | 10 | gauss_ewma | 1812 | - | - | - | - | 364.4 | 80.30% | 3125.1 |
| TESTE_A | 10 | empirico_1440 | 1809 | 61.53% | 59.26% | 0.2305 | 0.1020 | 348.1 | 80.41% | 2881.1 |
| TESTE_B | 10 | sempre_alta | 1342 | 44.86% | 42.22% | - | - | - | - | - |
| TESTE_B | 10 | mesmo_sinal_20d | 1341 | 47.58% | 44.91% | -0.0092 | 0.0037 | - | - | - |
| TESTE_B | 10 | gauss_60 | 1344 | - | - | - | - | 266.2 | 83.26% | 2454.2 |
| TESTE_B | 10 | gauss_ewma | 1344 | - | - | - | - | 261.6 | 81.40% | 2253.2 |
| TESTE_B | 10 | empirico_1440 | 1336 | 51.27% | 48.59% | 0.2907 | 0.0758 | 256.9 | 89.96% | 2754.1 |
