# Frente carry: funding neutro (spot comprado + perpétuo vendido 1x)

Reproduzir: `python research/carry/run.py` (saída completa em `out/saida_completa.txt`, tabelas em `out/*.csv`).
Só simulação; nenhum dado de 2026; nada fora de `research/carry/` foi alterado.

## Veredito

O carry existe e é mecanicamente estável, mas **não é uma vantagem para a conta de R$ 500**. Na validação
(2024-2025) rendeu ~5,3% ao ano em dólar sobre o capital total (8% em 2024, 2,3-2,9% em 2025), ou seja, o mesmo
que deixar o dólar em caixa remunerado e bem menos que o CDI. Em reais: cerca de R$ 12 a R$ 27 por ano, antes de
imposto e do câmbio. A seleção de moedas por funding recente não acrescenta nada relevante sobre o passivo BTC+ETH.
Não indico como candidata de "vantagem"; serve no máximo como referência de caixa.

## Hipótese

Quem compra alavancado no perpétuo paga funding a quem vende; o vendedor coberto com spot recebe esse prêmio sem
exposição direcional. A vantagem deveria existir enquanto houver demanda líquida por alavancagem comprada (mercado
de alta). O prêmio encolhe quando entra capital de arbitragem e some ou inverte em mercado de baixa.

## Método

- Dia = abertura da barra 01:00 UTC até a abertura de 01:00 do dia seguinte. Decisão com funding publicado até
  00:00; execução na abertura de 01:00. Funding recebido = quantidade x preço do perp na hora x taxa (soma do que
  foi pago, inclusive intervalos de 2h/4h em SOL).
- Contabilidade com quantidades reais: resultado = variação do spot - variação do perp + funding - custos. A base
  spot-perp é marcada a mercado todo dia. Custos de `common.side_cost`: 0,25% do valor por troca (duas pernas),
  DOGE 1,15%.
- Capital dividido: fração `s` em spot, `1-s` em margem do futuro. Retornos sempre sobre o capital TOTAL.
- Dias com barra faltando: posição carregada ao último preço, sem negociar.

## Q1. Carry passivo por moeda e ano (% do nocional, líquido de uma montagem e desmontagem por ano)

| Ano | Média 19 moedas | BTC | ETH | Pior moeda | Dias com funding negativo |
|---|---|---|---|---|---|
| 2020 | 19,5 | 15,6 | 26,3 | BNB 1,0 | 14% |
| 2021 | 37,3 | 30,3 | 37,1 | BNB 21,3 | 8% |
| 2022 | -5,2 | 3,6 | 0,2 | SOL -42,2 | 42% |
| 2023 | 4,2 | 7,3 | 7,6 | BCH -9,6 | 21% |
| 2024 | 10,4 | 11,5 | 12,6 | BNB -3,9 | 13% |
| 2025 | 1,1 | 4,6 | 4,4 | ATOM -9,4 | 29% |

Tabela completa por moeda: `out/q1_passivo_descoberta.csv` e `out/q1_passivo_validacao.csv`. A variação da base
custa de 0,1 a 0,9 ponto por ano na média. Sobre o capital total multiplique por `s` (0,6).
Pior mês por moeda no nocional: SOL -39% (nov/2022, colapso da FTX); as demais entre 0 e -4%.

## Q2. Persistência e carry seletivo

Persistência (Spearman, funding médio de L dias passados x H dias futuros): transversal 0,54-0,65, temporal
0,59-0,78, estável nas duas janelas (`out/q2_persistencia_*.csv`). O funding é persistente, mas o nível médio
caiu: com sinal > 15% a.a., o funding seguinte foi 37-51% a.a. na descoberta e 14-29% a.a. na validação.

Grade na descoberta: 132 variantes (L 3/7/14/30 dias, N 2/3/5, entrada 0/10/15/25% a.a., saída -5/0/+5% a.a.),
em `out/q2_grade_descoberta.csv`. Resultado achatado: CAGR de 8,4% a 12,8% em todas. Janelas curtas e saída
apertada giram mais (até 16x o capital por ano, custo de 5% a.a.) e rendem menos. Melhor região: janela longa,
entrar com qualquer funding positivo, sair só com funding claramente negativo, ou seja, quase passivo.

## Candidatas (fixadas só com 2020-2023), s = 0,60, banda = 25%

**A, seletivo.** Universo: 18 moedas (sem DOGE). Sinal = média do funding diário dos últimos 30 dias completos,
anualizada (x365). Todo dia às 00:00 UTC: sai da moeda cujo sinal < -5% a.a.; se houver vaga (máximo 3 moedas),
entra nas de maior sinal desde que sinal > 0. Não troca moeda em carteira por outra de sinal maior. Alvo por moeda
= 0,60 x capital / 3 em spot e a mesma quantidade vendida no perp. Execução na abertura de 01:00.

**B, passivo.** Sempre montado em BTC e ETH, alvo 0,30 x capital em cada.

Rebalanceamento (as duas): na checagem diária, se o valor em spot da moeda se afastar mais de 25% do alvo, ajusta
as duas pernas até o alvo e transfere a diferença entre carteira spot e margem.

| Variante | Janela | Retorno a.a. | Sharpe | Drawdown | Pior mês | Giro/ano | Custo a.a. | Margem mín. | Por ano |
|---|---|---|---|---|---|---|---|---|---|
| A seletivo | Descoberta | 11,9% | 8,5 | -1,1% | -0,35% | 2,7x | 0,68% | 24% | 2020 15,6; 2021 26,6; 2022 1,4; 2023 5,8 |
| A seletivo | Validação | 5,4% | 8,6 | -0,4% | 0,0% | 2,4x | 0,60% | 20% | 2024 8,6; 2025 2,3 |
| B BTC+ETH | Descoberta | 10,6% | 8,1 | -1,4% | -0,48% | 1,4x | 0,36% | 23% | 2020 13,9; 2021 23,5; 2022 1,1; 2023 5,1 |
| B BTC+ETH | Validação | 5,3% | 12,4 | -0,05% | +0,06% | 1,2x | 0,29% | 30% | 2024 7,6; 2025 2,9 |
| BTC comprar e segurar | Descoberta | 55,9% | 1,0 | -76,5% | -36,5% | | | | 306; 62; -65; 156 |
| BTC comprar e segurar | Validação | 43,4% | 1,0 | -32,2% | -19,7% | | | | 118; -6 |

Com ordem mínima de 5 USDT e capital de 87,6 USDT os números mudam menos de 0,1 ponto (`out/final.csv`).
Critérios do protocolo: formalmente passam (24 meses, Sharpe, drawdown, todos os anos positivos, vizinhança
estável). O que falha é a comparação com caixa.

## Sanidade

- Atraso de +1 dia no sinal: A 11,9% -> 11,5% (descoberta), 5,4% -> 5,1% (validação). Não desaba nem melhora.
- Embaralhado (200x, mesmas datas, moeda aleatória): média 8,6% (descoberta) e 3,2% (validação); 1% e 0% dos
  sorteios igualam A. A regra escolhe melhor que o acaso, mas B, sem regra nenhuma, rende quase o mesmo.
- Vizinhança +-25% (L 22/38, N 2/4, entrada +-5 pontos, saída -3,75/-6,25%): 11,2-12,1% na descoberta,
  5,1-5,6% na validação. Sem inversão.

## Q3. Risco de margem

Sem rebalancear, o short é liquidado quando o preço sobe mais que (1/s)/(1+mm) - 1 desde a entrada (mm = 2,5%):
s=0,5: +95%; s=0,6: +63%; s=0,667: +46%; s=0,75: +30%; s=0,8: +22%; s=0,9: +8%.

Fração das entradas (qualquer dia, qualquer moeda) que seriam liquidadas sem rebalancear:

| Prazo | s=0,5 | s=0,6 | s=0,667 | s=0,75 | s=0,8 |
|---|---|---|---|---|---|
| 7 dias (2020-23 / 2024-25) | 0,7% / 0,3% | 1,8% / 0,8% | 3,4% / 1,5% | 8,2% / 4,1% | 14,5% / 8,3% |
| 30 dias | 7% / 4% | 13% / 6% | 20% / 11% | 32% / 22% | 43% / 31% |
| 90 dias | 22% / 13% | 32% / 21% | 42% / 29% | 55% / 43% | 65% / 52% |
| 365 dias | 44% / 31% | 55% / 46% | 63% / 57% | 73% / 67% | 80% / 73% |

Ficar parado é liquidação quase certa em mercado de alta. Com a banda diária de 25% e s=0,60 a margem mínima
simulada foi 20-30% (15% com ordem mínima) e nenhum dia abaixo de 10%. Com s=0,667 a mínima cai para 11% (banda 25%) e 3% (banda 40%); com s >= 0,75 há liquidação
mesmo rebalanceando (`out/q3_split_descoberta.csv`). A folga é fina: na validação, atrasar o sinal em 1 dia levou
a margem mínima de A para 2%.

Velocidade: altas de mais de 25% num dia ocorreram 247 vezes em 2020-23 e 45 em 2024-25 (todas as moedas);
mais de 40%: 63 e 13. DOGE subiu 561% num dia (jan/2021), TRX 101% (2024), FIL 91%. Uma checagem diária não
protege contra isso.

Proposta: s = 0,60 (60% spot, 40% margem, margem cruzada), banda de 25% na checagem diária, e uma ordem stop de
compra "reduce-only" no perp de cada moeda a +35% do preço do último rebalanceamento, seguida da venda imediata do
spot. O stop NÃO está simulado no resultado. Só BTC e ETH reduzem muito esse risco (maior alta diária 28% e 34%).

## Q4. Viabilidade com 87,6 USDT e comparação com caixa

- Nocional total = 0,60 x 87,6 = 52,6 USDT. Com 2 moedas: 26,3 USDT cada, ajuste de banda de 6,6 USDT (acima do
  mínimo). Com 3 moedas: 17,5 USDT cada, ajuste de 4,4 USDT (abaixo do mínimo; a banda efetiva vira ~29%). Mais de
  3 moedas não permite rebalancear. Limite prático: 2 moedas, 3 no máximo.
- A conferir na corretora: o nocional mínimo do perpétuo BTCUSDT pode ser maior que 5 USDT (lembro de 100 USDT em
  BTC e 20 em ETH na Binance; não verifiquei). Se for, B não cabe na conta.

| Alternativa | Taxa ao ano | Ganho em R$ 500 |
|---|---|---|
| Carry, ritmo de 2025 | 2,3-2,9% em dólar | R$ 12-15 |
| Carry, média da validação | 5,3% em dólar | R$ 27 |
| Carry, média da descoberta (puxada por 2020-21) | 10,6-11,9% em dólar | R$ 53-60 |
| Dólar em caixa remunerado (suposição, ~4-5%) | 4-5% em dólar | R$ 20-25 |
| CDI (10-15%, antes do IR) | 10-15% em reais | R$ 50-75 |

As taxas de caixa em dólar e do CDI são suposições, não dados do repositório. O resultado do carry em reais ainda
carrega o câmbio: uma oscilação de 15% do dólar vale R$ 75, várias vezes o ganho anual.

## Q5. Funding extremo como sinal contrário (exploração)

Tabelas em `out/q5_direcional_*.csv` (54 células por janela). Na descoberta, funding > 100% a.a. veio seguido de
retorno bruto POSITIVO (momento de alta), com excesso sobre a média das moedas levemente negativo (-0,2% a -1,7%
em 1 a 7 dias, t entre -1 e -3 em poucas células, sem correção para testes múltiplos). Funding muito negativo não
mostrou repique acima do mercado. Na validação os sinais não se repetem (funding > 100% a.a. praticamente não
ocorreu; funding < -30% a.a. com excesso de sinal instável). Sem sinal negociável.

## Quantas variantes viram a validação

Duas candidatas fixas (A e B), rodadas uma vez, mais as mesmas duas com ordem mínima. Em seguida, sobre A, os
testes de sanidade na validação: atraso de 1 dia, 8 vizinhos e 200 embaralhamentos. Total de 13 parametrizações
distintas, nenhuma usada para trocar parâmetro. As tabelas descritivas (Q1, persistência, margem, Q5) também foram
calculadas na validação. Na descoberta: 132 variantes da grade, 20 de divisão/banda e 4 referências.

## Limitações e suspeitas

- Sharpe de 8 a 12 não é habilidade: é uma renda que pinga todo dia. Os riscos reais não aparecem em série
  diária: liquidação intradiária, quebra da corretora, descolamento do USDT, falha de execução de uma das pernas.
- A candidata A foi escolhida numa primeira grade que tinha um defeito (dias com barra faltando forçavam saída e
  reentrada). O defeito foi corrigido antes de olhar a validação e a escolha foi mantida; na grade corrigida ela
  fica em 12º de 132 por Sharpe, não no topo.
- A validação tem só 2 anos, um bom e um fraco. A tendência é de queda do prêmio (2021: 37%; 2024: 10%;
  2025: 1% no nocional médio), coerente com mais capital de arbitragem. Esperar 2025, não a média.
- Viés de sobrevivência: lista de moedas grandes. SOL em 2022 mostra a cauda do passivo em altcoin.
- Margem checada uma vez por dia, com a máxima do spot como aproximação do preço de marcação e todas as máximas
  simultâneas (conservador). Pavios do perp chegam a +237% numa barra de 1h (ETH e ATOM em 2020): não liquidam,
  mas acionariam o stop proposto.
- Funding calculado sobre a abertura do perp na hora, não sobre o preço de marcação. Taxas de taker fixas.
- Margem parada não rende nada na simulação. Não testei perpétuos com margem em moeda, que eliminariam o risco de
  liquidação na alta (não há dados no repositório).
- O modo atual do projeto é Binance Spot Demo: não há como reproduzir funding real em conta de teste.
