# Frente `reversao`: reversão à média comprada em spot (17/12/2026)

**Veredito: nenhuma candidata.** As três hipóteses para moedas grandes funcionaram na descoberta
(2020-2023) e falharam na validação (2024-2025), todas pelo mesmo motivo: 2025 negativo. A variante
de memes ficou positiva na validação, mas não cumpre os critérios (drawdown de 25%, só 1 de 2 anos
positivo, lucro concentrado em 5 dias de fev-mar/2024).

Reproduzir: `python research/reversao/run.py` (~2 min). Saídas em `out/`.

## Hipótese
Quedas rápidas e exageradas (liquidações em cascata, pânico) seriam seguidas de repique parcial,
porque quem vende forçado paga pela liquidez. Em spot comprado, o risco é "pegar faca caindo" em
mercado de baixa, por isso o filtro de regime (BTC acima da média de 200 dias).

## Método
- Candles 1h (reamostrados para 4h e 1D). Sinal na barra fechada, entrada na abertura seguinte,
  saída na abertura seguinte ao sinal de saída ou por tempo. Sem stop. Uma posição por moeda.
- Custo por lado: `common.side_cost` (0,15% grandes; 0,60% memes).
- Universos: `maj5` (BTC, ETH, SOL, BNB, XRP), `maj20` (as 20 não-memes), `memes` (DOGE, SHIB, PEPE).
- Por trade: todos os sinais. Carteira: no máximo 3 posições de 30% do capital (capital fixo),
  prioridade para o sinal mais extremo; curva diária marcada a mercado.
- Filtros: `sma200` (fechamento acima da média de 200 barras do próprio timeframe), `btc` (último
  fechamento diário do BTC acima da média de 200 dias), `both`.

## Descoberta: 804 variantes (tabela completa em `out/descoberta.csv`)
| Família | Grade | Resultado na descoberta |
|---|---|---|
| H1 RSI curto (432) | 1h/4h/1D; RSI(2)<5,10; RSI(3)<10,15; RSI(5)<20,25; saída fech.>média de 5 (máx. 10 barras) ou 5 barras; 4 filtros; 3 universos | 1h: mediana negativa em todos os filtros (o custo de 0,3% come o repique). 4h: só positivo com filtro `both` (+0,3 a +0,4%/trade). 1D: poucos trades, positivo só com filtro. Memes: negativo. |
| H2a z-score do retorno (162) | 1h; k=4,8,24h; z<-2,-3,-4; saída 6/24/72h; sem filtro / `btc` | Melhor família. Com `btc`: mediana +1,0 a +1,5%/trade; sem filtro: 2022 negativo (-0,6%/trade). |
| H2b Bollinger (90) | 1h e 4h; abaixo de 2,5/3/3,5 desvios da média de 20 | Perto de zero; negativo sem filtro. |
| H3 capitulação (120) | 1h e 4h; barra com z<-3,-4 e volume > 3x,5x a média de 7 dias; saída 6 a 72h | Com `btc`: +1,4 a +1,7%/trade; sem filtro 4h em 2022: -6%/trade. |

Em 2022 **toda** variante sem filtro de regime perdeu; com filtro `btc` não há trade nenhum em 2022
(a "proteção" é ficar fora, não uma vantagem).

## Variantes escolhidas na descoberta e levadas à validação (4, uma única rodada)
| Variante | Janela | Trades | PF | Médio/trade | Carteira: retorno | Sharpe | DD máx. | Por ano (carteira) |
|---|---|---|---|---|---|---|---|---|
| A z-score 4h < -4, saída 6h, `btc`, maj20 | desc. | 837 | 2,24 | +1,19% | +190% | 1,52 | -21,8% | 2020 +53%, 2021 +63%, 2022 0, 2023 +16% |
| | **valid.** | 390 | 1,46 | +0,65% | **-13,3%** | -0,31 | -21,0% | 2024 +2,7%, 2025 -15,6% |
| B capitulação 1h z<-3 e volume>5x, saída 24h, `btc`, maj20 | desc. | 766 | 2,19 | +1,50% | +353% | 1,49 | -15,1% | 2020 +84%, 2021 +118%, 2022 0, 2023 +13% |
| | **valid.** | 573 | 0,95 | **-0,13%** | -2,3% | 0,11 | -34,4% | 2024 +37%, 2025 -29% |
| C RSI(3)<10 em 4h, saída fech.>média 5 (máx. 10), `both`, maj5 | desc. | 224 | 2,18 | +0,82% | +67% | 1,38 | -7,3% | 2020 +8%, 2021 +50%, 2022 0, 2023 +4% |
| | **valid.** | 151 | 0,83 | **-0,20%** | -7,7% | -0,37 | -18,1% | 2024 +7,5%, 2025 -14% |
| D memes: z-score 24h < -2, saída 72h, `btc` | desc. | 94 | 3,63 | +4,47% | +218% | 1,34 | -21,5% | 2020 +4%, 2021 +161%, 2022 0, 2023 +17% |
| | **valid.** | 129 | 1,94 | +2,86% | +151% | 1,27 | -25,3% | 2024 +171%, 2025 -7,4% |
| BTC comprar e segurar | desc. / valid. | | | | +488% / +107% | 1,00 / 1,00 | -77% / -32% | 2024 +121%, 2025 -6% |

Na carteira de A, os trades aceitos (3 vagas) rendem -0,22% em média contra +0,65% de todos os sinais:
quando o mercado inteiro cai junto, as 3 primeiras/mais extremas são as piores (seleção adversa).

## Testes de sanidade (`out/sanidade_descoberta.csv`, `out/sanidade_validacao.csv`)
Na descoberta, as quatro passaram: sinais embaralhados (200 sorteios, também só dentro do regime)
dão média <= 0 para A, B, C (p=0,00) e p=0,05-0,10 para D (fraco); vizinhança +-25% toda positiva;
custo +0,25%/lado ainda positivo. Alertas já visíveis na descoberta:
- A: atrasar 1 barra derruba de +1,19% para +0,39%/trade: a vantagem está na primeira hora depois do
  pânico, justamente onde o slippage real é maior que o 0,05% assumido.
- 5 melhores dias = 58% (A), 32% (B), 51% (C), 66% (D) do lucro; 837 trades de A são só 141 dias.
Na validação: sem os 5 melhores dias, as quatro ficam negativas (A -0,62%, B -1,16%, C -0,59%,
D -0,65% por trade). D: os 5 melhores dias dão 121% do lucro (SHIB +87% e PEPE +77% em 72h em
fev-mar/2024); 7 dos 8 trimestres somam perto de zero ou negativo fora 2024Q1.

## Candidatas
Nenhuma. D não é indicada: DD -25% (>15%), 1 de 2 anos positivo (<2/3), resultado é exposição a
manias de memes (comprar recuo no meio de uma alta explosiva), não reversão à média.

## Limitações
- 804 variantes na descoberta: os números da descoberta têm viés de seleção forte.
- Viés de sobrevivência da lista de moedas (favorece comprar quedas); mesmo assim falhou.
- Slippage fixo; em pânico o real é maior. Capital fixo por posição (sem juros compostos).
- Trade pulado pela carteira não libera a moeda para um sinal posterior dentro da duração do trade.
- Validação tem só 2 anos; "2025 negativo" é uma observação, mas bate com 2022 sem filtro.
- Não testado: stops, saída parcial, long/short, 15m. Não recomendo insistir nesta validação.
