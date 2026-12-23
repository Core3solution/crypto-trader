# Estrutura por tipo de mercado (calibração para o agente que só compra à vista)

Rodada 2, 23/12/2026. Só simulação. Reproduzir: `python research/estrutura/run.py` (cerca de 2 min).
Saídas: `out/tabela.csv` (todas as medidas, com 5 regimes do BTC), `out/tamanho_posicao.csv`,
`out/descobertas_falsas.csv`. D = descoberta 2020-2023; V = validação 2024-2025. 2026 não foi usado.

**Resumo:** não há vantagem nenhuma em stop/alvo. O que é estável é a *escala* do risco (quanto o
preço mexe, quanto um stop é tocado por ruído, quanto o custo pesa). O *retorno* mudou de sinal
entre as janelas.

## Método
- Classificação na data t pela mediana do volume financeiro dos 30 dias até t; entrada na abertura de
  t+1. ATR(14), EWMA, beta e regime usam só dados até t. Série quebrada em buracos > 3 dias; séries
  com menos de 120 dias ignoradas. Fora: PAXG, WBTC, WBETH, BETH, BNSOL, KGST.
- `memes` é rótulo à parte (se sobrepõe aos grupos por volume). `iliquidas` (< 1 milhão USDT/dia)
  aparece só para calibrar o filtro de liquidez.
- Stop e alvo no mesmo dia = stop. Abertura abaixo do stop executa na abertura. Sem stop/alvo no
  prazo, sai no fechamento. Custo ida e volta: grandes 0,3%; médias 0,5%; demais 1,2%.
- IC95 agrupado por mês. Referência "passeio aleatório": simulação sem tendência, volatilidade
  constante, 96 passos por dia, barreiras em múltiplos da amplitude média.
- Moedas distintas D/V: grandes 68/42, médias 251/187, pequenas 362/458, memes **7**/20.

## Quadro final: parâmetros sugeridos (números D / V)

| | grandes | médias | pequenas | memes |
|---|---|---|---|---|
| Retorno diário absoluto, mediana | 2,6% / 2,3% | 3,2% / 3,2% | 3,1% / 3,0% | 2,4% / 3,5% |
| Retorno diário absoluto, p90 | 9,0% / 7,8% | 10,5% / 9,3% | 10,0% / 8,8% | 8,8% / 10,5% |
| Amplitude do dia (máx-mín), mediana | 6,7% / 6,1% | 8,4% / 7,9% | 8,3% / 7,5% | 6,8% / 8,7% |
| ATR(14) % do preço, mediana | 7,5 / 6,8 | 9,6 / 9,2 | 9,7 / 8,8 | 7,9 / 10,1 |
| Stop mínimo, operação de até 3 dias | 1,5 ATR | 1,5 ATR | 1,5 ATR | 1,5 ATR |
| Chance de tocá-lo em 3 dias | 15% / 17% | 15% / 17% | 13% / 17% | 14% / 16% |
| Stop mínimo, operação de 7 dias | 2 ATR | 2 ATR | 2 ATR | 2 ATR |
| Chance de tocá-lo em 7 dias | 20% / 23% | 19% / 22% | 18% / 23% | 19% / 22% |
| Horizonte para custo < 20% do movimento | 1 d / 1 d | 1 d / 1 d | 4 d / 4 d | 6 d / 3 d |
| Horizonte para custo < 10% do movimento | 2 d / 2 d | 3 d / 3 d | 13 d / 14 d | 18 d / 11 d |
| Retirada ou -90% em 1 ano (foto mensal) | 5% / 2% | 6% / 7% | 10% / 15% | 0% / 13% |
| Idem, 1ª entrada no grupo | 11% / 33% | 11% / 27% | 12% / 27% | 0% / 30% |
| Risco por trade | 1% | 0,5% a 1% | 0,5% | 0,5% |

Observações:
- O stop em ATR é o que mais se repete entre grupos e janelas: o ATR já absorve a diferença de
  volatilidade. O que muda por grupo é custo, ruína e tamanho.
- 1,5/2 ATR é escolha de tolerância a ruído (tocado em 1 a cada 4 a 6 operações), não um ótimo de
  retorno. Nenhum k melhorou a expectativa de forma estável.
- Sugestão de filtro: operar grandes e médias; pequenas e memes só com prazo de duas semanas ou
  mais e tamanho mínimo; nunca abaixo de 1 milhão USDT/dia.

## 1. Faixa esperada e banda EWMA (lambda 0,94, gaussiana)

Cobertura do retorno do dia seguinte (D / V):

| Banda | grandes | médias | pequenas | memes | ilíquidas |
|---|---|---|---|---|---|
| 80% | 85,0 / 84,1 | 85,0 / 84,5 | 84,5 / 83,8 | 86,3 / 84,4 | 83,8 / 82,8 |
| 95% | 94,0 / 93,9 | 94,3 / 94,5 | 94,0 / 93,9 | 94,3 / 93,9 | 93,4 / 93,5 |
| 99% | 97,3 / 97,5 | 97,4 / 97,7 | 97,1 / 97,2 | 96,7 / 97,5 | 96,5 / 97,1 |
| z necessário p/ 80% (usa 1,28) | 1,09 / 1,11 | 1,10 / 1,13 | 1,12 / 1,15 | 1,04 / 1,12 | 1,13 / 1,18 |
| z necessário p/ 95% (usa 1,96) | 2,07 / 2,10 | 2,06 / 2,03 | 2,10 / 2,11 | 2,05 / 2,10 | 2,21 / 2,15 |
| z necessário p/ 99% (usa 2,58) | 3,52 / 3,15 | 3,50 / 3,25 | 3,70 / 3,50 | 4,08 / 3,32 | 4,31 / 3,71 |

A banda de 80% é larga demais (cobre ~84%), a de 95% é um pouco estreita (~94%) e a cauda é muito
mais grossa que a gaussiana (99% cobre ~97%). Correção estável nas duas janelas: usar z ≈ 1,11
para 80% e z ≈ 2,1 para 95%; para 99% usar z entre 3,2 e 4. Acima da média de 50 dias a banda
cobre 1 a 5 pontos menos que abaixo.

## 2. Stop que não é ruído; alvo antes do stop

Probabilidade de o stop ser tocado, grandes (D / V), contra o passeio aleatório (PA):

| k x ATR | 1 dia | 3 dias | 7 dias | 30 dias | PA 1/3/7/30 |
|---|---|---|---|---|---|
| 0,5 | 37 / 38 | 61 / 61 | 74 / 75 | 87 / 89 | 43 / 64 / 76 / 88 |
| 1 | 12 / 12 | 31 / 33 | 49 / 53 | 74 / 79 | 12 / 37 / 56 / 78 |
| 1,5 | 4 / 4 | 15 / 17 | 31 / 36 | 62 / 68 | 2 / 19 / 39 / 68 |
| 2 | 2 / 2 | 8 / 9 | 20 / 23 | 50 / 56 | 0 / 8 / 25 / 58 |
| 3 | 0,6 / 0,5 | 3 / 3 | 9 / 9 | 32 / 35 | 0 / 1 / 9 / 41 |

Médias, pequenas e memes ficam a poucos pontos disso (tabela completa no CSV). Fora as caudas
(stops largos em prazos curtos são tocados *mais* que no passeio; em 30 dias, *menos*, por causa
do agrupamento de volatilidade), não há proteção especial em nenhum k.

**Assimetria alta x baixa** (toque de +k ATR contra -k ATR): em D o lado de cima era mais provável
(ex.: grandes, k=2, 7 dias: sobe 25% x cai 20%); em V empata ou inverte (23% x 23%; médias 21% x
22%; pequenas 22% x 23%). A assimetria era a alta de 2020-2021, não estrutura.

### Acerto observado contra acerto de empate (prazo de 30 dias, quase tudo resolvido)
"Acerto" = alvo primeiro, entre os que tocaram alvo ou stop. Empate já com custo, no ATR mediano.
Grandes, D / V, em %; "líq." = retorno médio líquido por operação (inclui as que venceram o prazo).

| stop / alvo (ATR) | acerto observado | acerto de empate | líq. D / V (%) |
|---|---|---|---|
| 0,5 / 1 | 31,7 / 32,1 | 36,0 / 36,2 | -0,61 / -0,57 |
| 0,5 / 2 | 20,8 / 19,6 | 21,6 / 21,7 | -0,40 / -0,69 |
| 0,5 / 3 | 15,0 / 13,5 | 15,4 / 15,5 | -0,28 / -0,87 |
| 1 / 1 | 49,4 / 47,7 | 52,0 / 52,2 | -0,57 / -0,82 |
| 1 / 2 | 34,5 / 31,4 | 34,7 / 34,8 | -0,42 / -1,24 |
| 1 / 3 | 25,9 / 23,0 | 26,0 / 26,1 | -0,20 / -1,48 |
| 1,5 / 1 | 59,9 / 56,6 | 61,6 / 61,7 | -0,67 / -1,23 |
| 1,5 / 2 | 43,9 / 39,0 | 44,0 / 44,1 | -0,59 / -1,92 |
| 1,5 / 3 | 34,3 / 29,9 | 34,2 / 34,3 | -0,30 / -2,08 |
| 2 / 1 | 67,2 / 63,4 | 68,0 / 68,1 | -0,69 / -1,44 |
| 2 / 2 | 51,9 / 46,5 | 51,0 / 51,1 | -0,64 / -2,08 |

Acerto observado menor que o de empate em quase todas as células. Valores de acerto altos com alvo
curto e stop largo (ou em prazos de 7 dias, onde o lado distante quase não resolve) **não** são
vantagem: olhe sempre o retorno líquido.

**Descobertas falsas** (retorno bruto diferente de zero, todas as combinações de grupo, regime,
k, m, prazo; Benjamini-Hochberg 10%): 3.000 células. Em D, 333 positivas e 5 negativas; em V,
**0 positivas** e 47 negativas. Das 1.500 combinações, 19 têm líquido positivo nas duas janelas
(16 em ilíquidas) e **nenhuma** é significativa nas duas.

## 3. Custo relativo

| custo ida e volta / ATR (mediana; D / V) | |
|---|---|
| grandes | 4,0% / 4,4% |
| médias | 5,2% / 5,4% |
| pequenas | 12,4% / 13,6% |
| memes | 15,1% / 11,8% |
| ilíquidas | 17,1% / 17,6% |

Contra o movimento típico (mediana de |fechamento/abertura| no prazo), o horizonte mínimo está no
quadro. Intradiário (23 moedas de 1h), custo / movimento mediano, D / V:

| prazo | grandes | médias | memes | BTC |
|---|---|---|---|---|
| 1 h | 72% / 84% | 106% / 115% | 265% / 236% | 118% / 137% |
| 4 h | 36% / 42% | 54% / 58% | 139% / 119% | 60% / 69% |
| 8 h | 25% / 28% | 37% / 39% | 98% / 81% | 40% / 47% |
| 12 h | 20% / 22% | 30% / 31% | 79% / 64% | 32% / 36% |

Operação intradiária não se paga. Custos aqui são premissas do protocolo, não spread medido.

## 4. Ligação com o BTC (janela de 60 dias, medianas, D / V)

| | grandes | médias | pequenas | memes |
|---|---|---|---|---|
| beta | 1,09 / 1,43 | 1,13 / 1,50 | 1,12 / 1,27 | 1,05 / 1,76 |
| correlação | 0,71 / 0,70 | 0,62 / 0,65 | 0,62 / 0,61 | 0,63 / 0,66 |
| risco "de mercado" (R²) | 50% / 49% | 39% / 42% | 39% / 37% | 40% / 44% |
| retorno médio no dia de BTC < -5% | -10,0 / -8,9% | -10,4 / -9,3% | -9,8 / -9,1% | -9,6 / -11,4% |
| fração que cai mais que o BTC | 70% / 71% | 75% / 73% | 72% / 73% | 68% / 77% |
| 7 dias seguintes, média | +1,3 / +2,9% | +1,7 / +1,0% | -0,4 / +3,0% | +5,4 / +0,7% |
| base (7 dias, qualquer data) | +1,2 / +0,7% | +1,2 / -0,8% | +0,9 / -0,8% | +2,6 / -0,1% |

- O BTC caiu mais de 5% em 81 dias em D (média -7,8%) e 18 em V (-6,3%).
- **7 dias depois da queda: nada.** Todos os IC95 incluem a base; medianas com sinais variados.
- Metade ou mais do risco é próprio da moeda, mas no dia de estresse todos caem juntos: três
  posições abertas valem quase como uma aposta só.
- O beta subiu em V (o BTC caiu menos e as altcoins mais): beta ~1,5 é a premissa prudente.

Queda máxima do índice de pesos iguais, rebalanceado por dia (D / V): grandes -90% / -56%; médias
-94% / -89%; pequenas -82% / -85%; memes -88% / -87%; BTC -77% / -32%. **Nenhum índice recuperou o
pico anterior dentro da própria janela em que caiu.** Os retornos totais desses índices no CSV são
inflados pelo rebalanceamento diário sem custo; não use como desempenho.

## 5. Sobrevivência

Duas coortes: foto no dia 1 de cada mês (cada mês pesa uma entrada) e primeira entrada no grupo.

| 1 ano, foto mensal, D / V | grandes | médias | pequenas | memes |
|---|---|---|---|---|
| retirada | 1% / 0% | 2% / 0% | 5% / 12% | 0% / 0% |
| tocou -90% desde a compra | 5% / 2% | 5% / 6% | 5% / 7% | 0% / 13% |
| retorno mediano | +8% / +8% | -14% / -52% | -39% / -56% | +5% / -56% |
| queda máxima mediana | -64% / -63% | -73% / -78% | -75% / -78% | -66% / -82% |

| 2 anos, foto mensal, só entradas de D | grandes | médias | pequenas | memes |
|---|---|---|---|---|
| retirada ou -90% | 9% | 18% | 24% | 1% |
| retorno mediano | +8% | -47% | -54% | +42% |
| recuperou o pico até 2025 | 54% | 20% | 18% | 36% |

Pela 1ª entrada no grupo, 2 anos (D): retirada ou -90% em 34% das grandes, 26% das médias, 30% das
pequenas e 14% das memes; retorno mediano -74%, -58%, -63% e +11%. Em V, 2 anos só existe para a
foto de 01/01/2024 (20% grandes, 24% médias, 38% pequenas, 14% memes; uma única data): na prática,
**2 anos não foi validado**. Comprar quando a moeda acaba de
virar "grande" foi pior que pegar uma grande qualquer.

## 6. Horas e pavio (23 moedas, 1h)
- Pico de volume e amplitude: **13h a 16h UTC (10h a 13h de Brasília)**; em V, 14h UTC concentra
  6,5% do volume do dia (BTC 7,5%) contra 4,2% em média.
- Mais parado: 03h a 05h UTC (00h a 02h de Brasília) e, em V, 23h UTC.
- 00h UTC (21h de Brasília, entrada do agente) era um pico em D (amplitude mediana 1,52%) e ficou
  perto da média em V (1,11%).
- Pavio contra na 1ª hora (abertura menos mínima), grandes D / V: mediana 0,61% / 0,42%; p90 2,1% /
  1,5%; p99 5,3% / 4,5%. Em ATR: mediana 0,09 / 0,08; p90 0,26 / 0,22; p99 0,55 / 0,60.
- Um stop de 0,5 ATR é tocado na 1ª hora em 1 a 2% dos dias; de 1 ATR ou mais, praticamente nunca.

## Tamanho de posição
posição = risco x capital / (k x ATR% + custo). Capital R$ 500 ≈ 87,6 USDT; R$ 1.500 ≈ 265 USDT.
ATR mediano de V, stop de 2 ATR:

| tipo (risco) | stop | fração do capital | 87,6 USDT | 265 USDT | 5.000 USDT (demo) |
|---|---|---|---|---|---|
| grandes (1%) | 13,5% | 7,2% | 6,3 | 19,2 | 362 |
| médias (1%) | 18,4% | 5,3% | **4,6** | 14,0 | 264 |
| médias (0,5%) | 18,4% | 2,6% | **2,3** | 7,0 | 132 |
| pequenas (0,5%) | 17,6% | 2,7% | **2,3** | 7,0 | 133 |
| memes (0,5%) | 20,2% | 2,3% | **2,1** | 6,3 | 117 |

Negrito = abaixo da ordem mínima de 5 USDT (o agente não deve arredondar para cima: isso
aumentaria o risco).
- Com R$ 500: só grandes cabem com folga (e não cabem com stop de 2 ATR quando o ATR está no p90,
  13%: posição de 3,3 USDT). Memes, pequenas e médias a 0,5% ficam em geral inviáveis.
- Com R$ 1.500: cabe quase tudo no ATR mediano; falham os casos de ATR alto com stop de 2 a 3 ATR.
- Nenhum caso passa de 30% do capital (máximo 28%, grandes, ATR no p10, stop 1 ATR), nem dos 10%
  por posição em memes do `config/limits.json`. O limite que aperta é o mínimo, não o teto.
- A demo com 5.000 USDT não reproduz essa restrição: simular com o capital planejado.
- `config/limits.json` assume slippage de 0,05% fora de memes; médias e pequenas pedem mais
  (0,15% e 0,50% pelo protocolo). Sugestão para quem cuida do código; nada foi alterado.

## O que é estável e o que mudou
**Estável:** ATR e amplitude por grupo (grandes e médias); cobertura da EWMA e os z corrigidos;
chance de toque do stop em ATR até 7 dias; custo/ATR e horizontes mínimos (grandes e médias);
correlação com o BTC e queda no dia de estresse; pavio em ATR; horário de pico 13h-16h UTC.

**Mudou:** retorno de qualquer par stop/alvo (de perto de zero para claramente negativo); assimetria
alta x baixa; beta (1,1 para 1,3-1,8); memes em tudo (ATR 7,9% para 10,1%, de 7 para 20 moedas);
ilíquidas (stop tocado muito mais em V); ruína; retorno mediano de segurar; volume às 00h UTC.

## Limitações
- Filtro de 120 dias de história remove moedas que morreram muito cedo: ruína subestimada.
- "Retirada" = série acabou antes de 2025; trocas de ticker são separadas por uma lista feita à mão
  (e excluídas da foto mensal). Migrações e redenominações podem estar mal classificadas.
- Tokens alavancados já não estão em `data/r2`; JUP e SYRUP também não aparecem (possível filtro na
  coleta pelo sufixo "UP"). Não conferido.
- Memes: lista fixa escrita hoje (olha o futuro na escolha dos nomes) e só 7 moedas em D.
- Candle diário não diz a ordem entre máxima e mínima (regra pessimista: stop).
- Intradiário e pavio só para 23 moedas grandes de hoje (viés de sobrevivência forte); "pequenas" e
  "médias" ali são essas moedas quando tinham menos volume.
- Sinais do mesmo dia são correlacionados; o agrupamento por mês ajuda, mas os IC podem estar
  otimistas, e o teste BH usa aproximação normal.
- Janela de validação curta (2 anos, um só ciclo); só 18 dias de queda forte do BTC.
- Slippage, spread e profundidade não foram medidos.
