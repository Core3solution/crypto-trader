# Frente rotação: momentum entre moedas e tendência de carteira (barras diárias)

**Veredito: nenhuma candidata.** Nenhuma das 7 variantes levadas à validação (2024-2025) cumpre o
critério do protocolo, e todas perdem de comprar e segurar BTC no período. Reprodução:
`python research/rotacao/run.py` (~1 min). Só simulação; nenhum dado de 2026 foi lido.

## Hipóteses
1. **Rotação comprada (H1)**: moedas que subiram mais nos últimos L dias continuariam liderando
   (momentum de corte transversal); caixa quando o BTC está abaixo da média (ou momentum próprio <= 0).
2. **Long-short neutro com perpétuos (H2)**: mesmo ranking, +50% nas K fortes e -50% nas K fracas.
3. **Tendência por moeda com alvo de volatilidade (H3)**: posição proporcional ao sinal/volatilidade,
   exposição escalada para uma volatilidade-alvo da carteira, bruto <= 1x.

## Método
- Diário UTC reamostrado do 1h. Sinal com fechamentos até d-1, execução na abertura de d, retorno
  abertura->abertura (`motor.py`). Custos de `common.side_cost` sobre todo o giro; funding real nos perps.
- Universo: 21 moedas spot (sem SHIB/PEPE), só depois de 90 fechamentos diários; perps: 19 moedas.
- Ordem mínima: ordens menores que 5/87,6 = 5,7% do capital não são executadas (H1 e H3 com 1-2 moedas).
- Grades na descoberta: H1 1008 variantes (R 7/14/28 dias, K 2-5, L 7-90, pesos iguais/inv. vol,
  6 filtros), H2 168, H3 324 (9 sinais x comprado/long-short x 3 universos x R 1/7 x vol-alvo 10/20/40%).
  Tabelas completas: `resultados/h1_descoberta.csv`, `h2_descoberta.csv`, `h3_descoberta.csv`.
- Escolha só pela descoberta, em região estável (não o pico), fixada em `validacao.py` antes de rodar 2024-2025.
  **7 variantes viram a validação, uma única vez** (mais as 2 referências).

## O que a descoberta (2020-2023) mostrou
- Referências: BTC Sharpe 1,00 / CAGR 56% / DD -77%; cesta de pesos iguais Sharpe 1,33 / DD -78% (2021: +979%).
- H1 sem filtro: Sharpe mediano 1,23, **abaixo da cesta de pesos iguais** (1,33). A seleção por momentum
  não acrescenta; quanto maior K (mais parecido com a cesta), melhor (K=2 1,16 ... K=5 1,71).
- O ganho vem do filtro de tendência do BTC (MM50 1,84; MM100 1,65; MM200 1,51 de Sharpe mediano), mas o
  drawdown continua em -45% a -65% e o resultado é dominado por 2021 (+1.200% na variante base).
- Sanidade da variante base (K5 L30 R14 MM100): atraso +1 dia Sharpe 2,10, +2 dias 1,83 (não desaba);
  dia de rebalanceamento deslocado: 1,85 a 2,12; K moedas sorteadas: mediana 1,57 [p5 1,29; p95 1,88], a
  estratégia (1,87) fica no percentil 94, ou seja, seleção não é distinguível de sorte a 5%; regime
  deslocado no tempo: mediana 1,04, estratégia no percentil 99 (o filtro, sim, importou em 2020-2023);
  cesta inteira + MM100 sem seleção: Sharpe 1,84, igual. Com SHIB/PEPE: 1,98 (sem diferença relevante).
- H2: Sharpe mediano ~0,2; negativo para R=28; pico isolado em K=5/L 21-45 (~1,1). Instável, custo 4-10%/ano.
- H3 comprado: Sharpe 1,0-1,7 (mom30 é pico isolado; "blend" de MM 20/50/100/200 fica no meio, 1,15-1,55).
  Long-short é pior que só comprado (mediana 0,80 x 1,31).

## Descoberta x validação (variantes fixadas)
| Variante | D CAGR | D Sharpe | D DD | V CAGR | V Sharpe | V DD | Giro/ano (V) | Custo/ano (V) | 2020 | 2021 | 2022 | 2023 | 2024 | 2025 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| BTC comprar e segurar | 56% | 1,00 | -77% | **44%** | **1,00** | -32% | 0 | 0 | +302% | +60% | -64% | +156% | +121% | -6% |
| Cesta pesos iguais (28d) | 115% | 1,33 | -78% | 4% | 0,40 | -56% | 1,4x | 0,2% | +200% | +979% | -70% | +123% | +75% | -38% |
| V1 H1 K5 L30 R14 igual, BTC>MM100 | 193% | 1,87 | -50% | -9% | 0,12 | -55% | 33,8x | 5,9% | +135% | +1201% | -24% | +217% | -13% | -6% |
| V2 cesta inteira + BTC>MM100 | 151% | 1,84 | -43% | 8% | 0,42 | -51% | 19,3x | 3,3% | +101% | +1315% | -23% | +83% | +48% | -21% |
| V3 H2 long-short perp K5 L30 R7 inv.vol (D desde 11/2020) | 40% | 1,13 | -32% | -17% | -0,53 | -37% | 42,2x | 5,1% | +11% | +51% | +11% | +58% | -24% | -9% |
| V4 H3 comprado, todas, blend, R7, vol 10% | 19% | 1,56 | -13% | 10% | 0,90 | -11% | 7,9x | 1,3% | +27% | +40% | -9% | +23% | +22% | -2% |
| V5 H3 comprado, BTC+ETH, blend, R7, vol 10% | 11% | 1,15 | -13% | 4% | 0,50 | -13% | 4,2x | 0,6% | +29% | +15% | -8% | +9% | +9% | -1% |
| V6 H3 long-short perp, todas, blend, R7, vol 10% | 14% | 1,24 | -19% | -2% | -0,11 | -16% | 13,2x | 1,5% | +19% | +32% | -5% | +13% | -2% | -2% |
| V7 H3 comprado, BTC+ETH, blend, R7, vol 20% | 22% | 1,20 | -24% | 6% | 0,45 | -24% | 9,1x | 1,4% | +62% | +34% | -15% | +19% | +15% | -2% |

Giro = soma das compras e vendas / capital. Retornos diários de todas: `resultados/retornos_diarios.csv`.

## Por que nenhuma é candidata
- Critério: Sharpe >= 1,0 na validação, DD < 15%, positivo em >= 2/3 dos anos. Nenhuma atinge Sharpe 1,0;
  todas têm 2025 negativo; V1/V2/V3/V7 estouram o drawdown.
- V4 é a que chega mais perto (Sharpe 0,90, DD -11%), mas (a) não cumpre o critério, (b) perde do BTC
  (0,90 x 1,00 de Sharpe; 10% x 44% ao ano), (c) é **inviável na conta**: exposição média de 18% dividida em
  ~20 moedas dá posições de ~0,8 USDT, abaixo da ordem mínima de 5 USDT. A versão viável (V5/V7, BTC+ETH)
  cai para Sharpe ~0,5.
- A rotação (V1) piorou a cesta filtrada em 2024 (-13% x +48%): o momentum entre moedas inverteu sinal fora
  da amostra e o giro de 34x/ano custa ~6% do capital por ano. O long-short (V3) perdeu nos dois anos.
- Não busquei vizinhos na validação (não há sinal positivo a confirmar e seria garimpo).

## Limitações e suspeitas
- Viés de sobrevivência do universo (moedas grandes de hoje): infla sobretudo a ponta comprada na descoberta.
- Descoberta dominada por 2020-2021 (alta histórica de altcoins); qualquer carteira comprada parece ótima ali.
- Validação tem só 2 anos (1 de alta do BTC, 1 lateral/queda): pouco poder estatístico para aprovar OU reprovar.
- Slippage fixo; perps com 5 dias sem dados em 2022 em 8 moedas (preço repetido); liquidação e margem do
  short não modeladas; funding atribuído por dia (ts em (d, d+1]).
- Filtro do BTC verificado todo dia (virada dispara rebalanceamento); MATIC/EOS liquidadas no último fechamento.

## Candidatas
Nenhuma. Recomendação: não levar nada desta frente ao teste de 2026.
