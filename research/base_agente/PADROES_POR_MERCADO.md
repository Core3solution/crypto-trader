# Padrões por tipo de mercado na Binance (estudo de 23/12/2026)

Base de consulta para o agente. Medido em 567 moedas contra USDT (138 já retiradas da corretora),
2020-2023 (descoberta, D) e 2024-2025 (validação, V), com custos. 2026 não foi usado.
Nada aqui libera ordem sozinho: são probabilidades históricas, não previsões.
Detalhes: research/padroes, research/estrutura, research/fluxo e research/RESUMO_R2.md.

Tipos: grandes = 10 maiores por volume de 30 dias; médias = 11ª a 50ª; pequenas = demais com
>= 1 milhão de USDT/dia; memes = lista fixa. Custo por lado: 0,15% / 0,25% / 0,60% / 0,60%.

## 1. Não existe padrão de compra robusto
14 padrões do scanner (rompimento de 20 dias, bandeira, retomada da média, sobrevenda, repique,
pico de volume, queda/alta forte, recém-listada) x 4 mercados x regime do BTC: 984 células.
- Só 2 células de compra passam nas duas janelas, ambas em moedas grandes e ambas frágeis:
  rompimento de 20 dias sem volume (1 dia, +0,40% / +0,23% líquido por sinal, mediana negativa) e
  alta forte de 1 dia com BTC acima da média de 200 dias (7 dias, +6,5% / +3,3%, 2025 negativo).
- Em médias e pequenas, rompimento e bandeira foram bons em D e ruins em V (armadilha).
- Retomada da média de 20 dias e repique de sobrevenda não mudam a probabilidade em nenhum mercado.

## 2. Quando NÃO comprar (efeitos com o mesmo sinal em D e V)
Excesso do retorno sobre a base do mesmo mercado, em pontos percentuais.
- Moeda pequena depois de queda forte de 1 dia: -3,9 / -4,2 em 7 dias. Não é pechincha.
- Moeda pequena com pico de volume em dia de queda: -2,2 / -3,0 em 7 dias.
- Moeda média rompendo com volume com BTC abaixo da média de 50 dias: -5,6 / -6,9 em 7 dias.
- Meme recém-listado (dias 2 a 30) com BTC abaixo da média de 50 dias: -16,8 / -13,1 em 14 dias.
- Moeda grande recém-listada: -2,1 / -5,2 em 7 dias.
- Grandes, próximas 24h (dados de fluxo e futuros, conferidos de forma independente):
  preço subiu em 24h junto com o open interest: -0,47 / -0,58;
  preço subiu em 24h com venda líquida no spot: -0,54 / -0,52;
  compra agressora de 24h entre os 20% mais altos: -0,46 / -0,38.

## 3. Hipóteses para acompanhar só em simulação (não são sinais aprovados)
- Capitulação em moedas grandes (preço e open interest caindo forte em 24h): excesso de
  +0,5 a +0,9 nas 24h seguintes nas duas janelas e positivo em todos os anos de 2020 a 2025,
  mas o líquido por operação fica entre -0,1% e +0,6%. Enfraquece muito com 4h de atraso.
- Relação comprados/vendidos (varejo e grandes traders): não muda a probabilidade. Ignorar.

## 4. Estrutura de cada mercado (estável entre D e V)
| | grandes | médias | pequenas | memes |
|---|---|---|---|---|
| Oscilação diária típica (mediana, %) | 2,6 / 2,3 | 3,2 / 3,2 | 3,1 / 3,0 | 2,4 / 3,5 |
| ATR de 14 dias (% do preço) | 7,5 / 6,8 | 9,6 / 9,2 | 9,7 / 8,8 | 7,9 / 10,1 |
| Custo de ida e volta sobre o ATR (%) | 4,0 / 4,4 | 5,2 / 5,4 | 12,4 / 13,6 | 15,1 / 11,8 |
| Dias de posição para o custo ficar < 10% do movimento | 2 | 3 | 13 a 14 | 11 a 18 |
| Retirada da corretora ou queda de 90% em 1 ano (%) | 5 / 2 | 6 / 7 | 10 / 15 | 0 / 13 |
| Retorno mediano de segurar 1 ano (%) | +8 / +8 | -14 / -52 | -39 / -56 | +5 / -56 |

- Stop: 0,5 ATR é tocado por ruído em 61% dos casos em 3 dias; 1 ATR em 31 a 33%; 1,5 ATR em
  15 a 17%; 2 ATR em 8 a 9%. Use 1,5 a 2 ATR. Nenhuma combinação de stop e alvo dá lucro sozinha:
  o acerto observado fica igual ou abaixo do acerto de empate em todas.
- Faixa esperada: banda EWMA (lambda 0,94) funciona em todos os mercados, com ajuste: use
  1,11 desvio para 80%, 2,1 para 95% e 3,2 a 4,3 para 99% (as caudas são mais grossas que a normal).
- Intradiário não se paga: em 4h o custo é 36 a 42% do movimento típico nas grandes e mais de
  100% nos memes.
- Dia em que o BTC cai mais de 5%: os grupos caem 9 a 11% em média e 70% das moedas caem mais
  que o BTC. Nos 7 dias seguintes não há repique nem continuação mensurável.
- Beta com o BTC subiu de ~1,1 para 1,3 a 1,8: diversificar entre altcoins não reduz o risco.
- Na primeira hora após 00:00 UTC, o pavio contra a posição nas grandes tem mediana de 0,4 a 0,6%
  e chega a 1,5 a 2,1% em 1 a cada 10 dias: stop de 1 ATR ou mais não é tocado nessa hora.

## 5. Tamanho de posição
Com stop de 2 ATR e risco de 1% (grandes) ou 0,5% (demais): a posição é ~7% do capital em grandes e
~2,5% nas demais. Com R$ 500 (88 USDT) só as grandes passam da ordem mínima de 5 USDT; com R$ 1.500
(265 USDT) quase todas passam. A demo de 5.000 USDT esconde essa restrição.
