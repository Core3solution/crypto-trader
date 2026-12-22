# Comparação TimesFM x linhas de base

Break-even: 54.05%. Todas as linhas de uma seção usam os mesmos pontos.
`top10%/top20%` = maior |P-0,5| dentro do próprio período (seleção ex-post do limiar).

## tfm25_ctx2048_log_entrada_flip1_pq4_pr8

Pontos previstos / total do bloco: eth1m 10797/10797

### E1: direção ETH 1m

| periodo | h | conjunto | metodo | n | acerto | wilson | auc | brier |
|---|---|---|---|---|---|---|---|---|
| TESTE_B | 5 | disparos_F1 | 9feat+TFM_refit_A_concorda | 288 | 51.74% | 45.98% | - | - |
| TESTE_B | 5 | disparos_F1 | 9feat+ret1+TFM_refit_A_concorda | 286 | 52.10% | 46.32% | - | - |
| TESTE_B | 5 | disparos_F1 | 9feat+ret1_refit_A_concorda | 290 | 51.72% | 45.99% | - | - |
| TESTE_B | 5 | disparos_F1 | 9feat_refit_A_concorda | 291 | 51.89% | 46.16% | - | - |
| TESTE_A | 5 | disparos_F1 | F1 | 405 | 54.81% | 49.95% | 0.5523 | 0.2478 |
| TESTE_B | 5 | disparos_F1 | F1 | 291 | 51.89% | 46.16% | 0.5173 | 0.2511 |
| TESTE_A | 5 | disparos_F1 | F1+TFM_concorda | 200 | 58.50% | 51.57% | - | - |
| TESTE_B | 5 | disparos_F1 | F1+TFM_concorda | 165 | 50.30% | 42.75% | - | - |
| TESTE_A | 5 | disparos_F1 | F1+TFM_concorda_sem_sobrep | 200 | 58.50% | 51.57% | - | - |
| TESTE_B | 5 | disparos_F1 | F1+TFM_concorda_sem_sobrep | 165 | 50.30% | 42.75% | - | - |
| TESTE_A | 5 | disparos_F1 | F1+TFM_discorda | 205 | 51.22% | 44.42% | - | - |
| TESTE_B | 5 | disparos_F1 | F1+TFM_discorda | 126 | 53.97% | 45.28% | - | - |
| TESTE_A | 5 | disparos_F1 | F1+filtro_controle_1min | 169 | 55.03% | 47.50% | - | - |
| TESTE_B | 5 | disparos_F1 | F1+filtro_controle_1min | 133 | 53.38% | 44.93% | - | - |
| TESTE_A | 5 | disparos_F1 | F1_sem_sobreposicao | 405 | 54.81% | 49.95% | 0.5523 | 0.2478 |
| TESTE_B | 5 | disparos_F1 | F1_sem_sobreposicao | 291 | 51.89% | 46.16% | 0.5173 | 0.2511 |
| TESTE_A | 5 | disparos_F1 | TFM_nos_disparos | 405 | 53.58% | 48.71% | 0.5352 | 0.2541 |
| TESTE_B | 5 | disparos_F1 | TFM_nos_disparos | 291 | 48.45% | 42.77% | 0.4814 | 0.2602 |
| TESTE_B | 5 | disparos_MOD | 9feat+TFM_refit_A_concorda | 1341 | 56.60% | 53.93% | - | - |
| TESTE_B | 5 | disparos_MOD | 9feat+ret1+TFM_refit_A_concorda | 1336 | 56.66% | 53.99% | - | - |
| TESTE_B | 5 | disparos_MOD | 9feat+ret1_refit_A_concorda | 1340 | 56.72% | 54.05% | - | - |
| TESTE_B | 5 | disparos_MOD | 9feat_refit_A_concorda | 1344 | 56.70% | 54.03% | - | - |
| TESTE_A | 5 | disparos_MOD | MOD | 1548 | 55.23% | 52.75% | 0.5394 | 0.2479 |
| TESTE_B | 5 | disparos_MOD | MOD | 1345 | 56.65% | 53.99% | 0.5655 | 0.2457 |
| TESTE_A | 5 | disparos_MOD | MOD+TFM_concorda | 763 | 54.00% | 50.45% | - | - |
| TESTE_B | 5 | disparos_MOD | MOD+TFM_concorda | 747 | 56.63% | 53.05% | - | - |
| TESTE_A | 5 | disparos_MOD | MOD+TFM_concorda_sem_sobrep | 763 | 54.00% | 50.45% | - | - |
| TESTE_B | 5 | disparos_MOD | MOD+TFM_concorda_sem_sobrep | 747 | 56.63% | 53.05% | - | - |
| TESTE_A | 5 | disparos_MOD | MOD+TFM_discorda | 785 | 56.43% | 52.94% | - | - |
| TESTE_B | 5 | disparos_MOD | MOD+TFM_discorda | 598 | 56.69% | 52.69% | - | - |
| TESTE_A | 5 | disparos_MOD | MOD+filtro_controle_1min | 683 | 55.78% | 52.04% | - | - |
| TESTE_B | 5 | disparos_MOD | MOD+filtro_controle_1min | 586 | 57.51% | 53.47% | - | - |
| TESTE_A | 5 | disparos_MOD | MOD_sem_sobreposicao | 1548 | 55.23% | 52.75% | 0.5394 | 0.2479 |
| TESTE_B | 5 | disparos_MOD | MOD_sem_sobreposicao | 1345 | 56.65% | 53.99% | 0.5655 | 0.2457 |
| TESTE_A | 5 | disparos_MOD | TFM_nos_disparos | 1548 | 48.71% | 46.22% | 0.4776 | 0.2603 |
| TESTE_B | 5 | disparos_MOD | TFM_nos_disparos | 1345 | 50.71% | 48.04% | 0.4990 | 0.2572 |
| TESTE_A | 5 | disparos_MOD_sem_filtro | MOD_sem_filtro_treino | 228 | 59.21% | 52.73% | 0.5509 | 0.2433 |
| TESTE_B | 5 | disparos_MOD_sem_filtro | MOD_sem_filtro_treino | 238 | 54.62% | 48.27% | 0.5583 | 0.2495 |
| TESTE_B | 5 | disparos_z15 | 9feat+TFM_refit_A_concorda | 398 | 56.78% | 51.88% | - | - |
| TESTE_B | 5 | disparos_z15 | 9feat+ret1+TFM_refit_A_concorda | 396 | 56.57% | 51.64% | - | - |
| TESTE_B | 5 | disparos_z15 | 9feat+ret1_refit_A_concorda | 400 | 57.00% | 52.10% | - | - |
| TESTE_B | 5 | disparos_z15 | 9feat_refit_A_concorda | 400 | 57.00% | 52.10% | - | - |
| TESTE_A | 5 | disparos_z15 | TFM_nos_disparos | 482 | 53.53% | 49.06% | 0.5191 | 0.2579 |
| TESTE_B | 5 | disparos_z15 | TFM_nos_disparos | 400 | 48.25% | 43.39% | 0.4875 | 0.2636 |
| TESTE_A | 5 | disparos_z15 | z15 | 482 | 53.94% | 49.48% | 0.5400 | 0.2486 |
| TESTE_B | 5 | disparos_z15 | z15 | 400 | 57.00% | 52.10% | 0.5706 | 0.2454 |
| TESTE_A | 5 | disparos_z15 | z15+TFM_concorda | 230 | 57.83% | 51.37% | - | - |
| TESTE_B | 5 | disparos_z15 | z15+TFM_concorda | 213 | 54.93% | 48.22% | - | - |
| TESTE_A | 5 | disparos_z15 | z15+TFM_concorda_sem_sobrep | 230 | 57.83% | 51.37% | - | - |
| TESTE_B | 5 | disparos_z15 | z15+TFM_concorda_sem_sobrep | 213 | 54.93% | 48.22% | - | - |
| TESTE_A | 5 | disparos_z15 | z15+TFM_discorda | 252 | 50.40% | 44.26% | - | - |
| TESTE_B | 5 | disparos_z15 | z15+TFM_discorda | 187 | 59.36% | 52.20% | - | - |
| TESTE_A | 5 | disparos_z15 | z15+filtro_controle_1min | 214 | 50.47% | 43.82% | - | - |
| TESTE_B | 5 | disparos_z15 | z15+filtro_controle_1min | 159 | 57.23% | 49.46% | - | - |
| TESTE_A | 5 | disparos_z15 | z15_sem_sobreposicao | 482 | 53.94% | 49.48% | 0.5400 | 0.2486 |
| TESTE_B | 5 | disparos_z15 | z15_sem_sobreposicao | 400 | 57.00% | 52.10% | 0.5706 | 0.2454 |
| TESTE_B | 5 | quarto | 9feat+TFM_refit_A | 2917 | 50.98% | 49.16% | 0.5236 | 0.2514 |
| TESTE_B | 5 | quarto | 9feat+TFM_refit_A_p>=0.56 | 761 | 51.91% | 48.35% | 0.5236 | 0.2514 |
| TESTE_B | 5 | quarto | 9feat+ret1+TFM_refit_A | 2917 | 51.70% | 49.88% | 0.5244 | 0.2514 |
| TESTE_B | 5 | quarto | 9feat+ret1+TFM_refit_A_p>=0.56 | 761 | 52.30% | 48.75% | 0.5244 | 0.2514 |
| TESTE_B | 5 | quarto | 9feat+ret1_refit_A | 2917 | 52.79% | 50.98% | 0.5295 | 0.2507 |
| TESTE_B | 5 | quarto | 9feat+ret1_refit_A_p>=0.56 | 618 | 52.43% | 48.49% | 0.5295 | 0.2507 |
| TESTE_B | 5 | quarto | 9feat_refit_A | 2917 | 52.66% | 50.84% | 0.5289 | 0.2507 |
| TESTE_B | 5 | quarto | 9feat_refit_A_p>=0.56 | 613 | 52.69% | 48.73% | 0.5289 | 0.2507 |
| TESTE_A | 5 | quarto | F1 | 43 | 60.47% | 45.58% | 0.5025 | 0.2499 |
| TESTE_B | 5 | quarto | F1 | 12 | 41.67% | 19.33% | 0.4993 | 0.2501 |
| TESTE_A | 5 | quarto | MOD_sem_filtro_treino_todos | 3619 | 53.38% | 51.76% | 0.5469 | 0.2483 |
| TESTE_B | 5 | quarto | MOD_sem_filtro_treino_todos | 2917 | 52.31% | 50.50% | 0.5308 | 0.2495 |
| TESTE_A | 5 | quarto | MOD_todos | 3619 | 53.61% | 51.98% | 0.5477 | 0.2482 |
| TESTE_B | 5 | quarto | MOD_todos | 2917 | 52.28% | 50.47% | 0.5314 | 0.2495 |
| TESTE_A | 5 | quarto | MOD_top10% | 362 | 61.33% | 56.22% | 0.6219 | 0.2394 |
| TESTE_B | 5 | quarto | MOD_top10% | 292 | 53.42% | 47.70% | 0.5586 | 0.2498 |
| TESTE_A | 5 | quarto | MOD_top20% | 724 | 58.84% | 55.22% | 0.5992 | 0.2428 |
| TESTE_B | 5 | quarto | MOD_top20% | 583 | 55.23% | 51.17% | 0.5626 | 0.2477 |
| TESTE_A | 5 | quarto | TFM_todos | 3619 | 52.17% | 50.54% | 0.5292 | 0.2504 |
| TESTE_B | 5 | quarto | TFM_todos | 2917 | 49.88% | 48.07% | 0.4967 | 0.2542 |
| TESTE_A | 5 | quarto | TFM_top10% | 362 | 58.01% | 52.87% | 0.5835 | 0.2465 |
| TESTE_B | 5 | quarto | TFM_top10% | 293 | 47.10% | 41.46% | 0.4899 | 0.2730 |
| TESTE_A | 5 | quarto | TFM_top20% | 724 | 54.97% | 51.33% | 0.5671 | 0.2504 |
| TESTE_B | 5 | quarto | TFM_top20% | 582 | 49.14% | 45.10% | 0.4792 | 0.2648 |
| TESTE_A | 5 | quarto | cara_ou_coroa | 3619 | 50.82% | 49.19% | 0.5000 | 0.2500 |
| TESTE_B | 5 | quarto | cara_ou_coroa | 2917 | 49.43% | 47.62% | 0.5000 | 0.2500 |
| TESTE_A | 5 | quarto | controle_fade_1min | 3588 | 48.63% | 47.00% | - | - |
| TESTE_B | 5 | quarto | controle_fade_1min | 2899 | 50.74% | 48.92% | - | - |
| TESTE_A | 5 | quarto | z15_continuo | 3617 | 52.72% | 51.09% | 0.5369 | 0.2698 |
| TESTE_B | 5 | quarto | z15_continuo | 2914 | 50.48% | 48.67% | 0.5078 | 0.2784 |
| TESTE_B | 15 | disparos_F1 | 9feat+TFM_refit_A_concorda | 279 | 53.05% | 47.19% | - | - |
| TESTE_B | 15 | disparos_F1 | 9feat+ret1+TFM_refit_A_concorda | 278 | 53.24% | 47.37% | - | - |
| TESTE_B | 15 | disparos_F1 | 9feat+ret1_refit_A_concorda | 282 | 52.48% | 46.66% | - | - |
| TESTE_B | 15 | disparos_F1 | 9feat_refit_A_concorda | 283 | 52.30% | 46.49% | - | - |
| TESTE_A | 15 | disparos_F1 | F1 | 405 | 56.79% | 51.92% | 0.5717 | 0.2454 |
| TESTE_B | 15 | disparos_F1 | F1 | 291 | 51.55% | 45.82% | 0.5128 | 0.2521 |
| TESTE_A | 15 | disparos_F1 | F1+TFM_concorda | 217 | 59.91% | 53.27% | - | - |
| TESTE_B | 15 | disparos_F1 | F1+TFM_concorda | 176 | 53.98% | 46.61% | - | - |
| TESTE_A | 15 | disparos_F1 | F1+TFM_concorda_sem_sobrep | 217 | 59.91% | 53.27% | - | - |
| TESTE_B | 15 | disparos_F1 | F1+TFM_concorda_sem_sobrep | 176 | 53.98% | 46.61% | - | - |
| TESTE_A | 15 | disparos_F1 | F1+TFM_discorda | 188 | 53.19% | 46.07% | - | - |
| TESTE_B | 15 | disparos_F1 | F1+TFM_discorda | 115 | 47.83% | 38.91% | - | - |
| TESTE_A | 15 | disparos_F1 | F1+filtro_controle_1min | 168 | 55.36% | 47.80% | - | - |
| TESTE_B | 15 | disparos_F1 | F1+filtro_controle_1min | 133 | 47.37% | 39.08% | - | - |
| TESTE_A | 15 | disparos_F1 | F1_sem_sobreposicao | 405 | 56.79% | 51.92% | 0.5717 | 0.2454 |
| TESTE_B | 15 | disparos_F1 | F1_sem_sobreposicao | 291 | 51.55% | 45.82% | 0.5128 | 0.2521 |
| TESTE_A | 15 | disparos_F1 | TFM_nos_disparos | 405 | 53.83% | 48.96% | 0.5628 | 0.2486 |
| TESTE_B | 15 | disparos_F1 | TFM_nos_disparos | 291 | 53.26% | 47.53% | 0.5631 | 0.2500 |
| TESTE_B | 15 | disparos_MOD | 9feat+TFM_refit_A_concorda | 1321 | 57.76% | 55.08% | - | - |
| TESTE_B | 15 | disparos_MOD | 9feat+ret1+TFM_refit_A_concorda | 1316 | 57.67% | 54.99% | - | - |
| TESTE_B | 15 | disparos_MOD | 9feat+ret1_refit_A_concorda | 1326 | 57.77% | 55.09% | - | - |
| TESTE_B | 15 | disparos_MOD | 9feat_refit_A_concorda | 1329 | 57.86% | 55.19% | - | - |
| TESTE_A | 15 | disparos_MOD | MOD | 1550 | 54.32% | 51.84% | 0.5224 | 0.2493 |
| TESTE_B | 15 | disparos_MOD | MOD | 1346 | 57.65% | 54.99% | 0.5584 | 0.2447 |
| TESTE_A | 15 | disparos_MOD | MOD+TFM_concorda | 852 | 54.34% | 50.99% | - | - |
| TESTE_B | 15 | disparos_MOD | MOD+TFM_concorda | 800 | 58.63% | 55.18% | - | - |
| TESTE_A | 15 | disparos_MOD | MOD+TFM_concorda_sem_sobrep | 624 | 55.29% | 51.37% | - | - |
| TESTE_B | 15 | disparos_MOD | MOD+TFM_concorda_sem_sobrep | 574 | 57.67% | 53.59% | - | - |
| TESTE_A | 15 | disparos_MOD | MOD+TFM_discorda | 698 | 54.30% | 50.59% | - | - |
| TESTE_B | 15 | disparos_MOD | MOD+TFM_discorda | 546 | 56.23% | 52.04% | - | - |
| TESTE_A | 15 | disparos_MOD | MOD+filtro_controle_1min | 685 | 54.16% | 50.42% | - | - |
| TESTE_B | 15 | disparos_MOD | MOD+filtro_controle_1min | 587 | 58.09% | 54.06% | - | - |
| TESTE_A | 15 | disparos_MOD | MOD_sem_sobreposicao | 1131 | 55.44% | 52.53% | 0.5341 | 0.2476 |
| TESTE_B | 15 | disparos_MOD | MOD_sem_sobreposicao | 976 | 57.17% | 54.05% | 0.5460 | 0.2456 |
| TESTE_A | 15 | disparos_MOD | TFM_nos_disparos | 1550 | 50.45% | 47.96% | 0.5142 | 0.2563 |
| TESTE_B | 15 | disparos_MOD | TFM_nos_disparos | 1346 | 52.60% | 49.93% | 0.5145 | 0.2571 |
| TESTE_A | 15 | disparos_MOD_sem_filtro | MOD_sem_filtro_treino | 228 | 58.33% | 51.85% | 0.5430 | 0.2445 |
| TESTE_B | 15 | disparos_MOD_sem_filtro | MOD_sem_filtro_treino | 238 | 57.14% | 50.79% | 0.5615 | 0.2449 |
| TESTE_B | 15 | disparos_z15 | 9feat+TFM_refit_A_concorda | 395 | 56.71% | 51.78% | - | - |
| TESTE_B | 15 | disparos_z15 | 9feat+ret1+TFM_refit_A_concorda | 394 | 56.85% | 51.92% | - | - |
| TESTE_B | 15 | disparos_z15 | 9feat+ret1_refit_A_concorda | 394 | 56.60% | 51.66% | - | - |
| TESTE_B | 15 | disparos_z15 | 9feat_refit_A_concorda | 393 | 56.74% | 51.80% | - | - |
| TESTE_A | 15 | disparos_z15 | TFM_nos_disparos | 482 | 52.70% | 48.24% | 0.5084 | 0.2613 |
| TESTE_B | 15 | disparos_z15 | TFM_nos_disparos | 399 | 49.12% | 44.25% | 0.4767 | 0.2694 |
| TESTE_A | 15 | disparos_z15 | z15 | 482 | 57.05% | 52.60% | 0.5715 | 0.2451 |
| TESTE_B | 15 | disparos_z15 | z15 | 399 | 56.64% | 51.74% | 0.5638 | 0.2456 |
| TESTE_A | 15 | disparos_z15 | z15+TFM_concorda | 279 | 58.42% | 52.56% | - | - |
| TESTE_B | 15 | disparos_z15 | z15+TFM_concorda | 237 | 54.85% | 48.49% | - | - |
| TESTE_A | 15 | disparos_z15 | z15+TFM_concorda_sem_sobrep | 232 | 59.91% | 53.50% | - | - |
| TESTE_B | 15 | disparos_z15 | z15+TFM_concorda_sem_sobrep | 213 | 54.46% | 47.75% | - | - |
| TESTE_A | 15 | disparos_z15 | z15+TFM_discorda | 203 | 55.17% | 48.30% | - | - |
| TESTE_B | 15 | disparos_z15 | z15+TFM_discorda | 162 | 59.26% | 51.56% | - | - |
| TESTE_A | 15 | disparos_z15 | z15+filtro_controle_1min | 214 | 51.40% | 44.74% | - | - |
| TESTE_B | 15 | disparos_z15 | z15+filtro_controle_1min | 158 | 53.16% | 45.40% | - | - |
| TESTE_A | 15 | disparos_z15 | z15_sem_sobreposicao | 413 | 58.60% | 53.79% | 0.5878 | 0.2430 |
| TESTE_B | 15 | disparos_z15 | z15_sem_sobreposicao | 351 | 56.98% | 51.75% | 0.5675 | 0.2452 |
| TESTE_B | 15 | quarto | 9feat+TFM_refit_A | 2923 | 51.59% | 49.78% | 0.5203 | 0.2506 |
| TESTE_B | 15 | quarto | 9feat+TFM_refit_A_p>=0.56 | 561 | 54.19% | 50.05% | 0.5203 | 0.2506 |
| TESTE_B | 15 | quarto | 9feat+ret1+TFM_refit_A | 2923 | 51.28% | 49.47% | 0.5196 | 0.2506 |
| TESTE_B | 15 | quarto | 9feat+ret1+TFM_refit_A_p>=0.56 | 556 | 54.68% | 50.52% | 0.5196 | 0.2506 |
| TESTE_B | 15 | quarto | 9feat+ret1_refit_A | 2923 | 51.45% | 49.64% | 0.5220 | 0.2504 |
| TESTE_B | 15 | quarto | 9feat+ret1_refit_A_p>=0.56 | 517 | 53.77% | 49.46% | 0.5220 | 0.2504 |
| TESTE_B | 15 | quarto | 9feat_refit_A | 2923 | 51.63% | 49.81% | 0.5226 | 0.2504 |
| TESTE_B | 15 | quarto | 9feat_refit_A_p>=0.56 | 509 | 54.22% | 49.88% | 0.5226 | 0.2504 |
| TESTE_A | 15 | quarto | F1 | 43 | 48.84% | 34.62% | 0.4997 | 0.2501 |
| TESTE_B | 15 | quarto | F1 | 12 | 41.67% | 19.33% | 0.4993 | 0.2501 |
| TESTE_A | 15 | quarto | MOD_sem_filtro_treino_todos | 3622 | 53.40% | 51.77% | 0.5439 | 0.2488 |
| TESTE_B | 15 | quarto | MOD_sem_filtro_treino_todos | 2923 | 51.86% | 50.05% | 0.5301 | 0.2495 |
| TESTE_A | 15 | quarto | MOD_todos | 3622 | 53.29% | 51.66% | 0.5446 | 0.2488 |
| TESTE_B | 15 | quarto | MOD_todos | 2923 | 51.83% | 50.02% | 0.5304 | 0.2495 |
| TESTE_A | 15 | quarto | MOD_top10% | 362 | 56.63% | 51.48% | 0.5569 | 0.2463 |
| TESTE_B | 15 | quarto | MOD_top10% | 293 | 54.61% | 48.88% | 0.5454 | 0.2482 |
| TESTE_A | 15 | quarto | MOD_top20% | 725 | 55.03% | 51.40% | 0.5719 | 0.2475 |
| TESTE_B | 15 | quarto | MOD_top20% | 583 | 54.03% | 49.97% | 0.5490 | 0.2484 |
| TESTE_A | 15 | quarto | TFM_todos | 3622 | 51.77% | 50.14% | 0.5245 | 0.2516 |
| TESTE_B | 15 | quarto | TFM_todos | 2923 | 50.02% | 48.21% | 0.5005 | 0.2538 |
| TESTE_A | 15 | quarto | TFM_top10% | 362 | 54.14% | 48.99% | 0.5451 | 0.2598 |
| TESTE_B | 15 | quarto | TFM_top10% | 291 | 50.86% | 45.14% | 0.5274 | 0.2658 |
| TESTE_A | 15 | quarto | TFM_top20% | 725 | 53.93% | 50.29% | 0.5381 | 0.2558 |
| TESTE_B | 15 | quarto | TFM_top20% | 583 | 49.57% | 45.53% | 0.5026 | 0.2640 |
| TESTE_A | 15 | quarto | cara_ou_coroa | 3622 | 49.45% | 47.82% | 0.5000 | 0.2500 |
| TESTE_B | 15 | quarto | cara_ou_coroa | 2923 | 49.61% | 47.80% | 0.5000 | 0.2500 |
| TESTE_A | 15 | quarto | controle_fade_1min | 3591 | 48.76% | 47.13% | - | - |
| TESTE_B | 15 | quarto | controle_fade_1min | 2904 | 50.48% | 48.66% | - | - |
| TESTE_A | 15 | quarto | z15_continuo | 3620 | 52.10% | 50.47% | 0.5308 | 0.2725 |
| TESTE_B | 15 | quarto | z15_continuo | 2920 | 49.90% | 48.09% | 0.5116 | 0.2773 |

### E2: quantis

| ativo | intervalo | periodo | metodo | n | pinball_bps | cobertura_80 | largura_bps |
|---|---|---|---|---|---|---|---|
| ETH | 1m | TESTE_A | gauss_60 | 3624 | 10.252 | 81.21% | 84.340 |
| ETH | 1m | TESTE_A | gauss_ewma | 3624 | 10.241 | 78.01% | 79.100 |
| ETH | 1m | TESTE_A | empirico_1440 | 3624 | 10.391 | 77.90% | 73.640 |
| ETH | 1m | TESTE_A | TimesFM | 3624 | 10.306 | 78.31% | 77.501 |
| ETH | 1m | TESTE_B | gauss_60 | 2927 | 8.208 | 82.51% | 67.893 |
| ETH | 1m | TESTE_B | gauss_ewma | 2927 | 8.183 | 79.60% | 63.486 |
| ETH | 1m | TESTE_B | empirico_1440 | 2927 | 8.238 | 78.65% | 59.343 |
| ETH | 1m | TESTE_B | TimesFM | 2927 | 8.228 | 79.54% | 61.901 |

## tfm25_ctx512_log_entrada_flip1

Pontos previstos / total do bloco: eth1m 50989/50989, btc1m 26206/26206, eth1h 6529/6529, btc1h 6529/6529, diario 3156/3156

### E1: direção ETH 1m

| periodo | h | conjunto | metodo | n | acerto | wilson | auc | brier |
|---|---|---|---|---|---|---|---|---|
| TESTE_B | 5 | disparos_F1 | 9feat+TFM_refit_A_concorda | 2323 | 58.76% | 56.75% | - | - |
| TESTE_B | 5 | disparos_F1 | 9feat+ret1+TFM_refit_A_concorda | 2321 | 58.72% | 56.71% | - | - |
| TESTE_B | 5 | disparos_F1 | 9feat+ret1_refit_A_concorda | 2322 | 58.74% | 56.73% | - | - |
| TESTE_B | 5 | disparos_F1 | 9feat_refit_A_concorda | 2323 | 58.76% | 56.75% | - | - |
| TESTE_A | 5 | disparos_F1 | F1 | 3245 | 55.01% | 53.29% | 0.5520 | 0.2475 |
| TESTE_B | 5 | disparos_F1 | F1 | 2323 | 58.76% | 56.75% | 0.5873 | 0.2433 |
| TESTE_A | 5 | disparos_F1 | F1+TFM_concorda | 2290 | 54.63% | 52.58% | - | - |
| TESTE_B | 5 | disparos_F1 | F1+TFM_concorda | 1818 | 58.03% | 55.75% | - | - |
| TESTE_A | 5 | disparos_F1 | F1+TFM_concorda_sem_sobrep | 1774 | 54.51% | 52.19% | - | - |
| TESTE_B | 5 | disparos_F1 | F1+TFM_concorda_sem_sobrep | 1459 | 58.46% | 55.92% | - | - |
| TESTE_A | 5 | disparos_F1 | F1+TFM_discorda | 955 | 55.92% | 52.75% | - | - |
| TESTE_B | 5 | disparos_F1 | F1+TFM_discorda | 505 | 61.39% | 57.07% | - | - |
| TESTE_A | 5 | disparos_F1 | F1+filtro_controle_1min | 1421 | 57.92% | 55.33% | - | - |
| TESTE_B | 5 | disparos_F1 | F1+filtro_controle_1min | 1013 | 60.22% | 57.17% | - | - |
| TESTE_A | 5 | disparos_F1 | F1_sem_sobreposicao | 2473 | 55.20% | 53.23% | 0.5532 | 0.2473 |
| TESTE_B | 5 | disparos_F1 | F1_sem_sobreposicao | 1838 | 59.14% | 56.88% | 0.5909 | 0.2428 |
| TESTE_A | 5 | disparos_F1 | TFM_nos_disparos | 3245 | 51.53% | 49.81% | 0.5337 | 0.2573 |
| TESTE_B | 5 | disparos_F1 | TFM_nos_disparos | 2323 | 53.81% | 51.78% | 0.5442 | 0.2583 |
| TESTE_B | 5 | disparos_MOD | 9feat+TFM_refit_A_concorda | 10739 | 56.94% | 56.00% | - | - |
| TESTE_B | 5 | disparos_MOD | 9feat+ret1+TFM_refit_A_concorda | 10727 | 56.95% | 56.01% | - | - |
| TESTE_B | 5 | disparos_MOD | 9feat+ret1_refit_A_concorda | 10738 | 56.96% | 56.02% | - | - |
| TESTE_B | 5 | disparos_MOD | 9feat_refit_A_concorda | 10745 | 56.95% | 56.01% | - | - |
| TESTE_A | 5 | disparos_MOD | MOD | 12382 | 54.19% | 53.31% | 0.5350 | 0.2495 |
| TESTE_B | 5 | disparos_MOD | MOD | 10746 | 56.95% | 56.01% | 0.5562 | 0.2455 |
| TESTE_A | 5 | disparos_MOD | MOD+TFM_concorda | 8245 | 54.34% | 53.26% | - | - |
| TESTE_B | 5 | disparos_MOD | MOD+TFM_concorda | 7973 | 56.57% | 55.47% | - | - |
| TESTE_A | 5 | disparos_MOD | MOD+TFM_concorda_sem_sobrep | 2339 | 54.64% | 52.62% | - | - |
| TESTE_B | 5 | disparos_MOD | MOD+TFM_concorda_sem_sobrep | 2253 | 57.30% | 55.25% | - | - |
| TESTE_A | 5 | disparos_MOD | MOD+TFM_discorda | 4137 | 53.90% | 52.38% | - | - |
| TESTE_B | 5 | disparos_MOD | MOD+TFM_discorda | 2773 | 58.06% | 56.21% | - | - |
| TESTE_A | 5 | disparos_MOD | MOD+filtro_controle_1min | 5663 | 55.91% | 54.61% | - | - |
| TESTE_B | 5 | disparos_MOD | MOD+filtro_controle_1min | 4815 | 58.57% | 57.17% | - | - |
| TESTE_A | 5 | disparos_MOD | MOD_sem_sobreposicao | 3456 | 54.46% | 52.79% | 0.5393 | 0.2491 |
| TESTE_B | 5 | disparos_MOD | MOD_sem_sobreposicao | 2982 | 58.05% | 56.27% | 0.5621 | 0.2441 |
| TESTE_A | 5 | disparos_MOD | TFM_nos_disparos | 12382 | 51.58% | 50.70% | 0.5217 | 0.2571 |
| TESTE_B | 5 | disparos_MOD | TFM_nos_disparos | 10746 | 52.79% | 51.85% | 0.5320 | 0.2553 |
| TESTE_A | 5 | disparos_MOD_sem_filtro | MOD_sem_filtro_treino | 12039 | 54.23% | 53.34% | 0.5337 | 0.2495 |
| TESTE_B | 5 | disparos_MOD_sem_filtro | MOD_sem_filtro_treino | 10408 | 56.88% | 55.93% | 0.5562 | 0.2456 |
| TESTE_B | 5 | disparos_z15 | 9feat+TFM_refit_A_concorda | 3194 | 57.58% | 55.85% | - | - |
| TESTE_B | 5 | disparos_z15 | 9feat+ret1+TFM_refit_A_concorda | 3194 | 57.58% | 55.85% | - | - |
| TESTE_B | 5 | disparos_z15 | 9feat+ret1_refit_A_concorda | 3194 | 57.58% | 55.85% | - | - |
| TESTE_B | 5 | disparos_z15 | 9feat_refit_A_concorda | 3194 | 57.58% | 55.85% | - | - |
| TESTE_A | 5 | disparos_z15 | TFM_nos_disparos | 3850 | 52.34% | 50.76% | 0.5279 | 0.2608 |
| TESTE_B | 5 | disparos_z15 | TFM_nos_disparos | 3194 | 52.91% | 51.18% | 0.5390 | 0.2595 |
| TESTE_A | 5 | disparos_z15 | z15 | 3850 | 54.42% | 52.84% | 0.5450 | 0.2481 |
| TESTE_B | 5 | disparos_z15 | z15 | 3194 | 57.58% | 55.85% | 0.5759 | 0.2448 |
| TESTE_A | 5 | disparos_z15 | z15+TFM_concorda | 2596 | 55.01% | 53.09% | - | - |
| TESTE_B | 5 | disparos_z15 | z15+TFM_concorda | 2369 | 57.07% | 55.07% | - | - |
| TESTE_A | 5 | disparos_z15 | z15+TFM_concorda_sem_sobrep | 947 | 56.39% | 53.21% | - | - |
| TESTE_B | 5 | disparos_z15 | z15+TFM_concorda_sem_sobrep | 866 | 57.85% | 54.54% | - | - |
| TESTE_A | 5 | disparos_z15 | z15+TFM_discorda | 1254 | 53.19% | 50.42% | - | - |
| TESTE_B | 5 | disparos_z15 | z15+TFM_discorda | 825 | 59.03% | 55.64% | - | - |
| TESTE_A | 5 | disparos_z15 | z15+filtro_controle_1min | 1751 | 56.03% | 53.69% | - | - |
| TESTE_B | 5 | disparos_z15 | z15+filtro_controle_1min | 1413 | 58.81% | 56.22% | - | - |
| TESTE_A | 5 | disparos_z15 | z15_sem_sobreposicao | 1376 | 55.52% | 52.89% | 0.5550 | 0.2470 |
| TESTE_B | 5 | disparos_z15 | z15_sem_sobreposicao | 1158 | 58.98% | 56.12% | 0.5907 | 0.2433 |
| TESTE_B | 5 | quarto | 9feat+TFM_refit_A | 11684 | 52.40% | 51.50% | 0.5384 | 0.2492 |
| TESTE_B | 5 | quarto | 9feat+TFM_refit_A_p>=0.56 | 1795 | 55.77% | 53.46% | 0.5384 | 0.2492 |
| TESTE_B | 5 | quarto | 9feat+ret1+TFM_refit_A | 11684 | 52.71% | 51.81% | 0.5383 | 0.2492 |
| TESTE_B | 5 | quarto | 9feat+ret1+TFM_refit_A_p>=0.56 | 1843 | 55.24% | 52.96% | 0.5383 | 0.2492 |
| TESTE_B | 5 | quarto | 9feat+ret1_refit_A | 11684 | 53.14% | 52.24% | 0.5399 | 0.2490 |
| TESTE_B | 5 | quarto | 9feat+ret1_refit_A_p>=0.56 | 1609 | 56.12% | 53.69% | 0.5399 | 0.2490 |
| TESTE_B | 5 | quarto | 9feat_refit_A | 11684 | 52.96% | 52.06% | 0.5400 | 0.2490 |
| TESTE_B | 5 | quarto | 9feat_refit_A_p>=0.56 | 1580 | 56.65% | 54.19% | 0.5400 | 0.2490 |
| TESTE_A | 5 | quarto | F1 | 184 | 51.09% | 43.92% | 0.5003 | 0.2500 |
| TESTE_B | 5 | quarto | F1 | 118 | 60.17% | 51.15% | 0.5021 | 0.2499 |
| TESTE_A | 5 | quarto | MOD_sem_filtro_treino_todos | 14474 | 52.94% | 52.13% | 0.5380 | 0.2489 |
| TESTE_B | 5 | quarto | MOD_sem_filtro_treino_todos | 11684 | 53.00% | 52.10% | 0.5427 | 0.2488 |
| TESTE_A | 5 | quarto | MOD_todos | 14474 | 52.76% | 51.94% | 0.5386 | 0.2489 |
| TESTE_B | 5 | quarto | MOD_todos | 11684 | 53.00% | 52.09% | 0.5432 | 0.2487 |
| TESTE_A | 5 | quarto | MOD_top10% | 1445 | 55.57% | 53.00% | 0.5517 | 0.2473 |
| TESTE_B | 5 | quarto | MOD_top10% | 1171 | 58.41% | 55.57% | 0.5817 | 0.2435 |
| TESTE_A | 5 | quarto | MOD_top20% | 2892 | 55.74% | 53.92% | 0.5556 | 0.2471 |
| TESTE_B | 5 | quarto | MOD_top20% | 2339 | 57.20% | 55.19% | 0.5763 | 0.2451 |
| TESTE_A | 5 | quarto | TFM_todos | 14474 | 51.58% | 50.77% | 0.5186 | 0.2533 |
| TESTE_B | 5 | quarto | TFM_todos | 11684 | 50.30% | 49.39% | 0.5081 | 0.2549 |
| TESTE_A | 5 | quarto | TFM_top10% | 1448 | 52.49% | 49.91% | 0.5302 | 0.2701 |
| TESTE_B | 5 | quarto | TFM_top10% | 1168 | 51.11% | 48.25% | 0.5290 | 0.2759 |
| TESTE_A | 5 | quarto | TFM_top20% | 2896 | 52.73% | 50.91% | 0.5234 | 0.2625 |
| TESTE_B | 5 | quarto | TFM_top20% | 2338 | 51.50% | 49.47% | 0.5173 | 0.2670 |
| TESTE_A | 5 | quarto | cara_ou_coroa | 14474 | 49.78% | 48.96% | 0.5000 | 0.2500 |
| TESTE_B | 5 | quarto | cara_ou_coroa | 11684 | 49.38% | 48.48% | 0.5000 | 0.2500 |
| TESTE_A | 5 | quarto | controle_fade_1min | 14316 | 50.89% | 50.08% | - | - |
| TESTE_B | 5 | quarto | controle_fade_1min | 11574 | 50.22% | 49.31% | - | - |
| TESTE_A | 5 | quarto | z15_continuo | 14462 | 53.35% | 52.53% | 0.5414 | 0.2749 |
| TESTE_B | 5 | quarto | z15_continuo | 11674 | 51.94% | 51.03% | 0.5338 | 0.2765 |
| TESTE_B | 15 | disparos_F1 | 9feat+TFM_refit_A_concorda | 2326 | 58.25% | 56.24% | - | - |
| TESTE_B | 15 | disparos_F1 | 9feat+ret1+TFM_refit_A_concorda | 2326 | 58.25% | 56.24% | - | - |
| TESTE_B | 15 | disparos_F1 | 9feat+ret1_refit_A_concorda | 2326 | 58.25% | 56.24% | - | - |
| TESTE_B | 15 | disparos_F1 | 9feat_refit_A_concorda | 2326 | 58.25% | 56.24% | - | - |
| TESTE_A | 15 | disparos_F1 | F1 | 3247 | 55.81% | 54.09% | 0.5602 | 0.2467 |
| TESTE_B | 15 | disparos_F1 | F1 | 2326 | 58.25% | 56.24% | 0.5832 | 0.2435 |
| TESTE_A | 15 | disparos_F1 | F1+TFM_concorda | 2360 | 55.30% | 53.28% | - | - |
| TESTE_B | 15 | disparos_F1 | F1+TFM_concorda | 1863 | 57.38% | 55.12% | - | - |
| TESTE_A | 15 | disparos_F1 | F1+TFM_concorda_sem_sobrep | 1410 | 55.74% | 53.14% | - | - |
| TESTE_B | 15 | disparos_F1 | F1+TFM_concorda_sem_sobrep | 1159 | 57.72% | 54.86% | - | - |
| TESTE_A | 15 | disparos_F1 | F1+TFM_discorda | 887 | 57.16% | 53.88% | - | - |
| TESTE_B | 15 | disparos_F1 | F1+TFM_discorda | 463 | 61.77% | 57.26% | - | - |
| TESTE_A | 15 | disparos_F1 | F1+filtro_controle_1min | 1420 | 57.75% | 55.16% | - | - |
| TESTE_B | 15 | disparos_F1 | F1+filtro_controle_1min | 1014 | 57.89% | 54.83% | - | - |
| TESTE_A | 15 | disparos_F1 | F1_sem_sobreposicao | 1878 | 56.44% | 54.19% | 0.5648 | 0.2458 |
| TESTE_B | 15 | disparos_F1 | F1_sem_sobreposicao | 1420 | 58.24% | 55.66% | 0.5832 | 0.2436 |
| TESTE_A | 15 | disparos_F1 | TFM_nos_disparos | 3247 | 51.89% | 50.17% | 0.5348 | 0.2648 |
| TESTE_B | 15 | disparos_F1 | TFM_nos_disparos | 2326 | 53.57% | 51.54% | 0.5541 | 0.2622 |
| TESTE_B | 15 | disparos_MOD | 9feat+TFM_refit_A_concorda | 10739 | 58.26% | 57.33% | - | - |
| TESTE_B | 15 | disparos_MOD | 9feat+ret1+TFM_refit_A_concorda | 10739 | 58.26% | 57.33% | - | - |
| TESTE_B | 15 | disparos_MOD | 9feat+ret1_refit_A_concorda | 10752 | 58.30% | 57.36% | - | - |
| TESTE_B | 15 | disparos_MOD | 9feat_refit_A_concorda | 10752 | 58.30% | 57.36% | - | - |
| TESTE_A | 15 | disparos_MOD | MOD | 12394 | 54.65% | 53.77% | 0.5384 | 0.2488 |
| TESTE_B | 15 | disparos_MOD | MOD | 10754 | 58.30% | 57.37% | 0.5701 | 0.2432 |
| TESTE_A | 15 | disparos_MOD | MOD+TFM_concorda | 8769 | 55.01% | 53.97% | - | - |
| TESTE_B | 15 | disparos_MOD | MOD+TFM_concorda | 8329 | 57.73% | 56.66% | - | - |
| TESTE_A | 15 | disparos_MOD | MOD+TFM_concorda_sem_sobrep | 1513 | 55.65% | 53.14% | - | - |
| TESTE_B | 15 | disparos_MOD | MOD+TFM_concorda_sem_sobrep | 1375 | 59.13% | 56.51% | - | - |
| TESTE_A | 15 | disparos_MOD | MOD+TFM_discorda | 3625 | 53.77% | 52.14% | - | - |
| TESTE_B | 15 | disparos_MOD | MOD+TFM_discorda | 2425 | 60.29% | 58.33% | - | - |
| TESTE_A | 15 | disparos_MOD | MOD+filtro_controle_1min | 5667 | 54.84% | 53.55% | - | - |
| TESTE_B | 15 | disparos_MOD | MOD+filtro_controle_1min | 4817 | 59.00% | 57.60% | - | - |
| TESTE_A | 15 | disparos_MOD | MOD_sem_sobreposicao | 2034 | 55.60% | 53.44% | 0.5574 | 0.2469 |
| TESTE_B | 15 | disparos_MOD | MOD_sem_sobreposicao | 1770 | 59.21% | 56.90% | 0.5871 | 0.2422 |
| TESTE_A | 15 | disparos_MOD | TFM_nos_disparos | 12394 | 52.44% | 51.56% | 0.5298 | 0.2631 |
| TESTE_B | 15 | disparos_MOD | TFM_nos_disparos | 10754 | 53.66% | 52.72% | 0.5494 | 0.2570 |
| TESTE_A | 15 | disparos_MOD_sem_filtro | MOD_sem_filtro_treino | 12050 | 54.57% | 53.68% | 0.5364 | 0.2490 |
| TESTE_B | 15 | disparos_MOD_sem_filtro | MOD_sem_filtro_treino | 10415 | 58.19% | 57.24% | 0.5700 | 0.2434 |
| TESTE_B | 15 | disparos_z15 | 9feat+TFM_refit_A_concorda | 3198 | 57.97% | 56.25% | - | - |
| TESTE_B | 15 | disparos_z15 | 9feat+ret1+TFM_refit_A_concorda | 3198 | 57.97% | 56.25% | - | - |
| TESTE_B | 15 | disparos_z15 | 9feat+ret1_refit_A_concorda | 3198 | 57.97% | 56.25% | - | - |
| TESTE_B | 15 | disparos_z15 | 9feat_refit_A_concorda | 3198 | 57.97% | 56.25% | - | - |
| TESTE_A | 15 | disparos_z15 | TFM_nos_disparos | 3851 | 53.49% | 51.91% | 0.5405 | 0.2685 |
| TESTE_B | 15 | disparos_z15 | TFM_nos_disparos | 3198 | 55.32% | 53.59% | 0.5671 | 0.2608 |
| TESTE_A | 15 | disparos_z15 | z15 | 3851 | 56.43% | 54.86% | 0.5669 | 0.2459 |
| TESTE_B | 15 | disparos_z15 | z15 | 3198 | 57.97% | 56.25% | 0.5760 | 0.2439 |
| TESTE_A | 15 | disparos_z15 | z15+TFM_concorda | 2916 | 56.55% | 54.74% | - | - |
| TESTE_B | 15 | disparos_z15 | z15+TFM_concorda | 2557 | 58.31% | 56.39% | - | - |
| TESTE_A | 15 | disparos_z15 | z15+TFM_concorda_sem_sobrep | 756 | 58.99% | 55.45% | - | - |
| TESTE_B | 15 | disparos_z15 | z15+TFM_concorda_sem_sobrep | 649 | 59.01% | 55.19% | - | - |
| TESTE_A | 15 | disparos_z15 | z15+TFM_discorda | 935 | 56.04% | 52.84% | - | - |
| TESTE_B | 15 | disparos_z15 | z15+TFM_discorda | 641 | 56.63% | 52.77% | - | - |
| TESTE_A | 15 | disparos_z15 | z15+filtro_controle_1min | 1752 | 55.76% | 53.43% | - | - |
| TESTE_B | 15 | disparos_z15 | z15+filtro_controle_1min | 1414 | 58.56% | 55.97% | - | - |
| TESTE_A | 15 | disparos_z15 | z15_sem_sobreposicao | 1007 | 57.50% | 54.42% | 0.5756 | 0.2445 |
| TESTE_B | 15 | disparos_z15 | z15_sem_sobreposicao | 841 | 59.81% | 56.46% | 0.5966 | 0.2415 |
| TESTE_B | 15 | quarto | 9feat+TFM_refit_A | 11701 | 53.45% | 52.54% | 0.5491 | 0.2483 |
| TESTE_B | 15 | quarto | 9feat+TFM_refit_A_p>=0.56 | 1560 | 57.82% | 55.35% | 0.5491 | 0.2483 |
| TESTE_B | 15 | quarto | 9feat+ret1+TFM_refit_A | 11701 | 53.41% | 52.50% | 0.5491 | 0.2483 |
| TESTE_B | 15 | quarto | 9feat+ret1+TFM_refit_A_p>=0.56 | 1557 | 57.80% | 55.33% | 0.5491 | 0.2483 |
| TESTE_B | 15 | quarto | 9feat+ret1_refit_A | 11701 | 53.30% | 52.40% | 0.5491 | 0.2482 |
| TESTE_B | 15 | quarto | 9feat+ret1_refit_A_p>=0.56 | 1530 | 58.82% | 56.34% | 0.5491 | 0.2482 |
| TESTE_B | 15 | quarto | 9feat_refit_A | 11701 | 53.29% | 52.39% | 0.5491 | 0.2482 |
| TESTE_B | 15 | quarto | 9feat_refit_A_p>=0.56 | 1521 | 58.84% | 56.35% | 0.5491 | 0.2482 |
| TESTE_A | 15 | quarto | F1 | 185 | 50.27% | 43.13% | 0.5001 | 0.2500 |
| TESTE_B | 15 | quarto | F1 | 118 | 58.47% | 49.45% | 0.5017 | 0.2499 |
| TESTE_A | 15 | quarto | MOD_sem_filtro_treino_todos | 14480 | 53.12% | 52.31% | 0.5420 | 0.2489 |
| TESTE_B | 15 | quarto | MOD_sem_filtro_treino_todos | 11701 | 53.09% | 52.18% | 0.5471 | 0.2485 |
| TESTE_A | 15 | quarto | MOD_todos | 14480 | 52.94% | 52.13% | 0.5426 | 0.2488 |
| TESTE_B | 15 | quarto | MOD_todos | 11701 | 53.22% | 52.31% | 0.5476 | 0.2485 |
| TESTE_A | 15 | quarto | MOD_top10% | 1450 | 55.24% | 52.67% | 0.5310 | 0.2482 |
| TESTE_B | 15 | quarto | MOD_top10% | 1171 | 59.01% | 56.17% | 0.5808 | 0.2426 |
| TESTE_A | 15 | quarto | MOD_top20% | 2898 | 55.56% | 53.74% | 0.5541 | 0.2475 |
| TESTE_B | 15 | quarto | MOD_top20% | 2340 | 57.35% | 55.34% | 0.5788 | 0.2448 |
| TESTE_A | 15 | quarto | TFM_todos | 14479 | 50.92% | 50.11% | 0.5134 | 0.2580 |
| TESTE_B | 15 | quarto | TFM_todos | 11701 | 51.18% | 50.28% | 0.5157 | 0.2576 |
| TESTE_A | 15 | quarto | TFM_top10% | 1450 | 51.52% | 48.94% | 0.5075 | 0.2989 |
| TESTE_B | 15 | quarto | TFM_top10% | 1169 | 53.04% | 50.17% | 0.5322 | 0.2903 |
| TESTE_A | 15 | quarto | TFM_top20% | 2899 | 51.81% | 49.99% | 0.5138 | 0.2814 |
| TESTE_B | 15 | quarto | TFM_top20% | 2340 | 52.86% | 50.84% | 0.5313 | 0.2766 |
| TESTE_A | 15 | quarto | cara_ou_coroa | 14480 | 49.67% | 48.85% | 0.5000 | 0.2500 |
| TESTE_B | 15 | quarto | cara_ou_coroa | 11701 | 49.96% | 49.06% | 0.5000 | 0.2500 |
| TESTE_A | 15 | quarto | controle_fade_1min | 14320 | 49.92% | 49.10% | - | - |
| TESTE_B | 15 | quarto | controle_fade_1min | 11590 | 49.76% | 48.85% | - | - |
| TESTE_A | 15 | quarto | z15_continuo | 14468 | 53.37% | 52.55% | 0.5439 | 0.2745 |
| TESTE_B | 15 | quarto | z15_continuo | 11691 | 52.67% | 51.77% | 0.5424 | 0.2739 |

### E2: quantis

| ativo | intervalo | periodo | metodo | n | pinball_bps | cobertura_80 | largura_bps |
|---|---|---|---|---|---|---|---|
| ETH | 1m | TESTE_A | gauss_60 | 14496 | 9.848 | 82.77% | 84.376 |
| ETH | 1m | TESTE_A | gauss_ewma | 14496 | 9.817 | 81.76% | 82.076 |
| ETH | 1m | TESTE_A | empirico_1440 | 14496 | 9.992 | 79.19% | 73.638 |
| ETH | 1m | TESTE_A | TimesFM | 14496 | 10.151 | 78.68% | 78.182 |
| ETH | 1m | TESTE_B | gauss_60 | 11710 | 7.957 | 83.03% | 67.919 |
| ETH | 1m | TESTE_B | gauss_ewma | 11710 | 7.932 | 81.99% | 66.170 |
| ETH | 1m | TESTE_B | empirico_1440 | 11710 | 8.005 | 79.86% | 59.349 |
| ETH | 1m | TESTE_B | TimesFM | 11710 | 8.185 | 78.62% | 62.114 |
| BTC | 1m | TESTE_A | gauss_60 | 14496 | 6.912 | 82.10% | 58.777 |
| BTC | 1m | TESTE_A | gauss_ewma | 14496 | 6.894 | 81.15% | 57.352 |
| BTC | 1m | TESTE_A | empirico_1440 | 14496 | 7.068 | 78.90% | 52.348 |
| BTC | 1m | TESTE_A | TimesFM | 14496 | 7.136 | 78.90% | 55.892 |
| BTC | 1m | TESTE_B | gauss_60 | 11710 | 6.264 | 82.25% | 53.364 |
| BTC | 1m | TESTE_B | gauss_ewma | 11710 | 6.254 | 80.93% | 52.199 |
| BTC | 1m | TESTE_B | empirico_1440 | 11710 | 6.339 | 79.35% | 47.722 |
| BTC | 1m | TESTE_B | TimesFM | 11710 | 6.441 | 78.49% | 49.722 |
| ETH | 1h | TESTE_A | gauss_60 | 3624 | 110.9 | 76.55% | 875.2 |
| ETH | 1h | TESTE_A | gauss_ewma | 3624 | 111.0 | 77.07% | 863.8 |
| ETH | 1h | TESTE_A | empirico_1440 | 3624 | 111.7 | 76.38% | 803.3 |
| ETH | 1h | TESTE_A | TimesFM | 3624 | 117.7 | 76.27% | 841.8 |
| ETH | 1h | TESTE_B | gauss_60 | 2904 | 87.066 | 79.24% | 727.6 |
| ETH | 1h | TESTE_B | gauss_ewma | 2904 | 87.162 | 77.65% | 712.3 |
| ETH | 1h | TESTE_B | empirico_1440 | 2904 | 87.642 | 84.33% | 783.0 |
| ETH | 1h | TESTE_B | TimesFM | 2904 | 86.340 | 75.07% | 645.7 |
| BTC | 1h | TESTE_A | gauss_60 | 3624 | 75.162 | 79.28% | 608.5 |
| BTC | 1h | TESTE_A | gauss_ewma | 3624 | 75.191 | 78.50% | 600.8 |
| BTC | 1h | TESTE_A | empirico_1440 | 3624 | 75.644 | 74.64% | 495.5 |
| BTC | 1h | TESTE_A | TimesFM | 3624 | 79.253 | 75.58% | 584.3 |
| BTC | 1h | TESTE_B | gauss_60 | 2904 | 65.602 | 78.75% | 555.2 |
| BTC | 1h | TESTE_B | gauss_ewma | 2904 | 65.582 | 77.00% | 544.5 |
| BTC | 1h | TESTE_B | empirico_1440 | 2904 | 65.745 | 82.47% | 586.2 |
| BTC | 1h | TESTE_B | TimesFM | 2904 | 66.368 | 73.38% | 510.9 |

### E3: diário

| periodo | h | metodo | n | acerto | wilson | spearman_dia | spearman_pool | pinball_bps | cobertura_80 | largura_bps |
|---|---|---|---|---|---|---|---|---|---|---|
| TESTE_A | 1 | sempre_alta | 1807 | 41.73% | 39.47% | - | - | - | - | - |
| TESTE_A | 1 | mesmo_sinal_20d | 1807 | 52.57% | 50.27% | 0.0119 | -0.0318 | - | - | - |
| TESTE_A | 1 | gauss_60 | 1812 | - | - | - | - | 115.1 | 84.33% | 976.1 |
| TESTE_A | 1 | gauss_ewma | 1812 | - | - | - | - | 115.6 | 83.17% | 988.2 |
| TESTE_A | 1 | empirico_1440 | 1768 | 52.55% | 50.21% | 0.1282 | 0.0657 | 114.2 | 82.01% | 867.9 |
| TESTE_A | 1 | TimesFM | 1807 | 53.96% | 51.65% | 0.0964 | 0.0454 | 118.2 | 89.57% | 1232.1 |
| TESTE_B | 1 | sempre_alta | 1335 | 48.01% | 45.34% | - | - | - | - | - |
| TESTE_B | 1 | mesmo_sinal_20d | 1334 | 49.40% | 46.72% | 0.0058 | -0.0179 | - | - | - |
| TESTE_B | 1 | gauss_60 | 1344 | - | - | - | - | 78.034 | 87.50% | 776.1 |
| TESTE_B | 1 | gauss_ewma | 1344 | - | - | - | - | 76.671 | 84.75% | 712.5 |
| TESTE_B | 1 | empirico_1440 | 1236 | 52.27% | 49.48% | 0.1094 | 0.0506 | 77.426 | 90.48% | 824.4 |
| TESTE_B | 1 | TimesFM | 1335 | 51.39% | 48.70% | 0.0201 | 0.0108 | 81.505 | 90.62% | 905.5 |
| TESTE_A | 5 | sempre_alta | 1812 | 37.58% | 35.38% | - | - | - | - | - |
| TESTE_A | 5 | mesmo_sinal_20d | 1812 | 52.37% | 50.07% | -0.0388 | -0.1152 | - | - | - |
| TESTE_A | 5 | gauss_60 | 1812 | - | - | - | - | 245.4 | 83.55% | 2182.5 |
| TESTE_A | 5 | gauss_ewma | 1812 | - | - | - | - | 247.5 | 82.40% | 2209.8 |
| TESTE_A | 5 | empirico_1440 | 1812 | 53.97% | 51.67% | 0.2252 | 0.0742 | 240.6 | 82.01% | 2016.8 |
| TESTE_A | 5 | TimesFM | 1812 | 49.56% | 47.26% | -0.0195 | -0.1037 | 249.7 | 81.57% | 2172.1 |
| TESTE_B | 5 | sempre_alta | 1342 | 45.38% | 42.73% | - | - | - | - | - |
| TESTE_B | 5 | mesmo_sinal_20d | 1341 | 50.48% | 47.81% | -0.0051 | -0.0093 | - | - | - |
| TESTE_B | 5 | gauss_60 | 1344 | - | - | - | - | 177.9 | 86.76% | 1735.4 |
| TESTE_B | 5 | gauss_ewma | 1344 | - | - | - | - | 174.9 | 84.90% | 1593.2 |
| TESTE_B | 5 | empirico_1440 | 1342 | 52.53% | 49.86% | 0.1957 | 0.0499 | 174.5 | 92.11% | 1927.5 |
| TESTE_B | 5 | TimesFM | 1342 | 49.93% | 47.25% | 0.0364 | 0.0098 | 179.3 | 85.94% | 1697.9 |
| TESTE_A | 10 | sempre_alta | 1810 | 32.54% | 30.42% | - | - | - | - | - |
| TESTE_A | 10 | mesmo_sinal_20d | 1810 | 53.59% | 51.29% | -0.0702 | -0.1788 | - | - | - |
| TESTE_A | 10 | gauss_60 | 1812 | - | - | - | - | 359.8 | 80.74% | 3086.6 |
| TESTE_A | 10 | gauss_ewma | 1812 | - | - | - | - | 364.4 | 80.30% | 3125.1 |
| TESTE_A | 10 | empirico_1440 | 1809 | 61.53% | 59.26% | 0.2305 | 0.1020 | 348.1 | 80.41% | 2881.1 |
| TESTE_A | 10 | TimesFM | 1810 | 53.37% | 51.07% | -0.0257 | -0.0742 | 364.9 | 78.97% | 2967.7 |
| TESTE_B | 10 | sempre_alta | 1342 | 44.86% | 42.22% | - | - | - | - | - |
| TESTE_B | 10 | mesmo_sinal_20d | 1341 | 47.58% | 44.91% | -0.0092 | 0.0037 | - | - | - |
| TESTE_B | 10 | gauss_60 | 1344 | - | - | - | - | 266.2 | 83.26% | 2454.2 |
| TESTE_B | 10 | gauss_ewma | 1344 | - | - | - | - | 261.6 | 81.40% | 2253.2 |
| TESTE_B | 10 | empirico_1440 | 1336 | 51.27% | 48.59% | 0.2907 | 0.0758 | 256.9 | 89.96% | 2754.1 |
| TESTE_B | 10 | TimesFM | 1342 | 51.27% | 48.59% | 0.0676 | 0.0633 | 268.4 | 81.18% | 2360.9 |

