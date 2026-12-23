# Fluxo de ordens e posicionamento dos futuros como sinal para compra à vista

Reproduzir: `python research/fluxo/run.py` (cerca de 2 min). Saídas em `out/`: `tabela.csv` (uma linha por célula e janela),
`robustez.csv`, `simulacao.csv`, `placebo.csv`, `resumo_indicador.csv`. Nada de 2026 foi usado.

## Conclusão

1. **Nenhuma estratégia candidata.** Há efeitos estatísticos reais nas duas janelas, mas são pequenos: em 4h o excesso
   (0,1% a 0,25%) é menor que o custo de ida e volta (0,3%), e em 24h a compra média condicionada continua, na maioria, com
   retorno líquido negativo.
2. O fluxo muda um pouco a probabilidade em **4h e 24h**. Em 3 e 7 dias **não se mediu mudança** (nenhuma célula simples
   passou o controle de descobertas falsas).
3. Uso possível: **filtro de "não compre agora"** e, no máximo, desempate a favor. Não como gatilho de compra sozinho.
4. O preço sozinho (queda recente) dá um excesso maior que o do fluxo. O fluxo acrescenta algo além do preço, mas pouco.

## Método

- Decisão no fechamento das barras de 4h (00, 04, ... UTC); entrada na abertura seguinte; saída 4h, 24h, 72h ou 168h depois.
  Operações que sairiam depois do fim da janela são descartadas. Custo: 0,15% por lado (0,60% em DOGE, SHIB, PEPE).
- Faixas pelo percentil nos **90 dias anteriores** da própria moeda (<=5%, <=20%, >80%, >95%).
- Métricas de futuros: a linha com `create_time` até hh:55 entra na barra que fecha em hh+1:00; buracos de até 3h repetem o
  último valor conhecido; valores <= 0 viram vazio.
- Excesso = retorno líquido menos a média da **mesma moeda, janela e horizonte**, nas datas em que o indicador existe.
  Média das médias diárias; t com Newey-West por dia (defasagens 2, 3, 6 e 14 dias para 4h, 24h, 3d e 7d).
- "Sustenta" = passa Benjamini-Hochberg 10% na descoberta e tem o mesmo sinal na validação (>= 30 dias).
  "Forte" = além disso p unilateral < 0,05 na validação.

**Atenção aos dados:** as métricas começam em 2020-09 **só para o BTC**. Nas outras 9 moedas começam em **2021-12**. A
descoberta de open interest e comprados/vendidos é, na prática, 2022-2023 (queda e recuperação), mais um pouco de BTC.

## Tamanho do teste

| Grupo | Células (indicador x faixa x horizonte) | Passa BH | Sustenta | Forte |
|---|---|---|---|---|
| Simples (hipóteses 1 a 3) | 376 (752 com as duas janelas) | 51 | 50 | 46 |
| Combinações (hipótese 4) | 360 (720) | 89 | 78 | 47 |
| Controle só-preço (fora da contagem) | 48 (96) | | | |

Todas as células foram calculadas nas duas janelas: a validação foi vista por todas as 736. Os fatores das combinações
foram escolhidos pelo código usando só a descoberta.

**Placebo** (20 repetições; indicador deslocado em bloco no tempo, mesmo deslocamento para todas as moedas, só hipóteses
1 a 3): 1,9% das células com p<0,05 na descoberta (o real: 17,3%); **0 células passam o BH em todas as repetições**;
p<0,05 com mesmo sinal na validação: média 3,6, máximo 12 (o real: 64). O teste não está fabricando efeito.

## Indicador x horizonte

Excesso em % por operação, `descoberta (t) / validação (t)`; `*` = sustenta. Faixa mostrada entre parênteses no nome.

| Indicador (faixa) | 4h | 24h | 3d | 7d |
|---|---|---|---|---|
| Agressor 4h (>80%) | -0,15 (-5,7) / -0,09 (-3,4)* | -0,43 (-3,5) / -0,39 (-2,7)* | -0,40 (-1,2) / -0,35 (-0,9) | -0,30 / -0,33 |
| Agressor 24h (<=20%) | +0,17 (+7,1) / +0,16 (+5,2)* | +0,50 (+4,3) / +0,30 (+2,2)* | +0,40 (+1,2) / +0,09 | +0,01 / -0,16 |
| Agressor 24h (>80%) | -0,23 (-6,5) / -0,15 (-4,9)* | -0,46 (-3,4) / -0,38 (-2,6)* | -0,38 (-1,1) / -0,29 | -0,18 / -0,02 |
| Agressor 7d (>80%) | -0,06 (-2,3) / -0,02 (-0,8) | -0,15 / -0,05 | +0,01 / -0,03 | +0,09 / +0,45 |
| Variação 24h do agressor (>80%) | -0,16 (-5,2) / -0,16 (-4,9)* | -0,38 (-3,0) / -0,35 (-2,7)* | -0,30 / -0,33 | -0,51 / -0,38 |
| Preço 24h sobe, venda líquida | -0,25 (-7,8) / -0,22 (-5,8)* | -0,54 (-4,1) / -0,52 (-3,5)* | -0,59 (-1,7) / -0,71 (-1,7) | -0,41 / -0,78 |
| Preço 24h cai, compra líquida | +0,15 (+4,3) / +0,13 (+3,5)* | +0,42 (+2,2) / +0,38 (+2,4) | +0,39 / +0,43 | +0,86 / +0,31 |
| Preço sobe + OI sobe (24h) | -0,18 (-5,5) / -0,24 (-6,3)* | -0,47 (-3,4) / -0,58 (-3,9)* | -0,32 (-1,0) / -0,76 (-1,9) | +0,14 / -0,61 |
| Preço cai + OI sobe (24h) | +0,14 (+3,8) / +0,19 (+5,6)* | +0,37 (+2,9) / +0,47 (+3,3)* | +0,34 / +0,41 | +0,56 / +0,24 |
| Preço cai + OI cai (24h) | +0,19 (+6,1) / +0,20 (+6,3)* | +0,53 (+4,0) / +0,48 (+3,4)* | +0,58 (+1,9) / +0,45 | +0,99 / +0,46 |
| Preço sobe + OI cai (24h) | -0,19 (-5,8) / -0,18 (-5,2)* | -0,32 (-2,5) / -0,46 (-3,4)* | -0,07 / -0,51 | +0,06 / -0,44 |
| Capitulação (preço e OI <=10%) | +0,37 (+3,9) / +0,33 (+3,1)* | +0,91 (+2,7) / +0,91 (+2,9)* | +0,86 (+1,3) / +1,06 (+1,9) | +0,28 / +1,50 |
| Variação 3d do OI (<=5%) | +0,07 / +0,06 | +0,44 (+2,2) / +0,37 (+1,4) | +1,22 (+2,2) / +0,90 (+1,6) | +1,07 / +1,67 |
| Contas compradas/vendidas (<=5%) | +0,02 / -0,11 | +0,18 / -0,21 | +0,66 / -0,35 | +0,92 / -0,47 |
| Posições dos grandes (>95%) | -0,06 / -0,01 | -0,28 / -0,16 | -0,55 / -0,42 | -0,45 / -0,06 |
| Grandes menos varejo (>80%) | -0,04 / -0,05 | +0,05 / -0,13 | +0,07 / -0,13 | -0,17 / +0,24 |
| Agressor futuros 24h (<=20%) | +0,08 (+2,3) / +0,09 (+2,8) | +0,23 / +0,22 | +0,29 / +0,55 | +0,28 / +0,76 |
| Agressor futuros 24h (>80%) | -0,08 (-2,2) / -0,11 (-3,2) | -0,27 (-2,0) / -0,26 (-1,7) | -0,33 / -0,71 | -0,57 / -1,25 |

Dias distintos (descoberta / validação): agressor spot cerca de 1.440 / 725; OIxpreço cerca de 1.000 / 700; capitulação
270 / 214; extremos de comprados/vendidos 300 a 600 por janela. Em 7d, os blocos independentes são no máximo cerca de 200
na descoberta e 100 na validação.

### O que muda e o que não muda

- **Agressor spot**: o efeito é **contrário** ao senso comum. Muita compra agressora antecede retorno pior; muita venda
  agressora, retorno um pouco melhor. Em 7 dias de acumulação, e nas variações de 4h, quase nada em 24h ou mais.
- **Divergência**: "preço sobe com venda líquida" é ruim (o mais estável). "Preço cai com compra líquida" é levemente bom
  em 4h e não passa o corte em 24h.
- **Open interest**: o que importa é o quadrante com o preço. Preço caindo é levemente favorável com OI subindo **ou**
  caindo; preço subindo é desfavorável com OI subindo **ou** caindo. Ou seja, boa parte é reversão do preço, e a leitura
  "shorts entrando" contra "liquidação" não separa os casos.
- **Comprados/vendidos (contas e grandes traders)**: **não muda a probabilidade**. Extremos como sinal contrário e a
  divergência grandes x varejo não se sustentam (a divergência inverte o sinal na validação).

### Controle do preço

Comparando cada sinal com a base da mesma moeda **no mesmo quintil (ou decil) do retorno de 4h e de 24h**, o excesso em
24h quase não muda (ex.: preço cai + OI cai: +0,49 / +0,52 com decis). Há informação além do preço. Mas o preço sozinho é
mais forte: retorno de 24h nos 5% piores deu +1,87 / +1,27 de excesso em 24h; nos 20% piores, +0,94 / +0,65.

### Atraso de uma barra de 4h

O sinal se mantém, mas enfraquece muito: agressor 4h baixo cai de +0,37/+0,31 para +0,26/+0,22; preço cai + OI cai de
+0,53/+0,48 para +0,25/+0,15. A informação envelhece em horas; decisão atrasada perde metade ou mais.

## Cruzamentos (hipótese 4)

- A correlação entre o excesso das combinações na descoberta e na validação foi **zero (-0,00)**; nas células simples,
  0,30. Cruzar aumenta o número de células e o tamanho aparente, não a confiabilidade.
- Melhor ganho visto: agressor 4h baixo + preço cai e OI cai, 24h: +0,63 / +0,61 (contra +0,37/+0,31 e +0,53/+0,48 das
  partes). Retorno líquido médio ainda negativo (-0,17% / -0,22%).
- Regime do BTC: "preço sobe + OI sobe com BTC abaixo da média de 50 dias" é ruim nas duas (24h: -0,85 / -0,77; 3d:
  -1,11 / -1,08). Os demais efeitos grandes de "abaixo da MM50" em 3d e 7d encolhem de 3 a 8 vezes na validação, e as
  compras "acima da MM50" em 3d/7d perdem significância ou invertem.

Células com retorno líquido médio positivo nas duas janelas em 24h (escolhidas entre centenas; tratar como hipótese):

| Regra (24h) | Retorno líquido médio desc / val | Excesso desc (t) / val (t) | Dias | Carteira: total desc / val (DD) | Exposição |
|---|---|---|---|---|---|
| Preço cai e OI cai + agressor futuros 24h <=20% | +0,28% / +0,26% | +0,50 (2,7) / +0,44 (2,2) | 469 / 458 | +33% (-17%) / +15% (-8%) | 7-8% |
| Preço cai e OI cai + contas compradas <=5% | +0,70% / +0,54% | +1,60 (2,8) / +0,57 (1,4) | 164 / 159 | +12% (-3%) / +3% (-2%) | 1% |
| Capitulação (preço e OI <=10%) | **-0,10%** / +0,56% | +0,91 (2,7) / +0,91 (2,9) | 270 / 214 | +13% (-15%) / +13% (-9%) | 3% |

Nenhuma atende ao critério do protocolo: a primeira tem drawdown acima de 15% na descoberta, Sharpe 0,6 a 0,7 e perdeu em
2020 e 2022; a capitulação tem Sharpe 0,45 a 0,65. O efeito da capitulação é positivo em excesso em todos os anos de 2020 a
2025, o que a torna a hipótese mais interessante para acompanhar em simulação.

## Filtros de "não compre agora" (4h a 24h)

Em ordem de estabilidade (excesso em 24h, desc / val):

1. Preço de 24h subiu e o fluxo à vista foi vendedor líquido: -0,54 / -0,52.
2. Preço e OI subiram em 24h: -0,47 / -0,58 (pior com BTC abaixo da MM50: -0,85 / -0,77).
3. Agressor spot de 4h ou 24h acima do percentil 80, ou salto do agressor em 24h: cerca de -0,4 / -0,4.

Limite: o filtro evita operações um pouco piores que a média; **não torna lucrativa uma entrada sem vantagem**. Na
simulação de compra contínua com giro diário, filtrar reduz a perda (ex.: -96% para -88% na descoberta; -91% para -83% na
validação), em grande parte por ficar menos exposto. Não foi testado sobre as entradas reais do agente.

## Armadilhas

- O agressor é quase um espelho do retorno recente: sem o controle do preço, o efeito pareceria maior ou mais "novo".
- Probabilidade líquida de ganho em 4h fica em 30% a 45% por causa do custo; "aumentou a probabilidade" não quer dizer
  "maior que 50%".
- Retorno de 4h com muitas observações dá t alto para efeitos economicamente irrelevantes.
- Os sinais sustentados se sobrepõem muito (mesmos dias, mesma causa): 128 células não são 128 descobertas.
- Sinais raros e concentrados em quedas fortes (capitulação) dependem de poucos episódios.

## Limitações

- Descoberta curta para as métricas de futuros (ver acima); 2020 é só BTC e só a partir de setembro/outubro.
- 23 moedas grandes de hoje e de 2021: viés de sobrevivência, que favorece "comprar queda".
- As faixas e o controle do preço são por percentis; o controle em quintis/decis não elimina toda a confusão com o preço.
- O controle do preço, o atraso e a robustez foram acrescentados **depois** de ver os primeiros resultados, inclusive os da
  validação (são testes para derrubar efeitos, não para escolhê-los). 2026 continua sendo o único teste intocado.
- BH supõe dependência positiva entre os testes; p-valores usam aproximação normal.
- O placebo não foi aplicado às combinações.
- Carteiras: parcelas pequenas demais para a conta de R$ 500 (ordem mínima de 5 USDT); os números são em fração do capital
  e precisariam de menos moedas ou posições maiores, com mais risco.
- Histórico de funding não foi cruzado (já testado sozinho em 17/12).
