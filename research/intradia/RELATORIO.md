# Frente intradia: ORB por sessão, calendário e momentum intradiário

**Veredito: nenhuma candidata.** Nada desta frente passa nos critérios do protocolo. As quatro melhores
variantes da descoberta (2020-2023) ficaram todas negativas na validação (2024-2025), e o ORB original
do day-trader-skill perde em todos os seis anos.

Reproduzir: `python research/intradia/run.py` (~2,5 min). Saídas em `research/intradia/out/`
(`run_log.txt` tem tudo; os CSV `d1_*`, `d2_*`, `d3_*` listam TODAS as variantes da descoberta).

## Hipóteses e por que poderiam funcionar
1. **ORB por sessão** (porte do trader-scanner/entry/exit/timemachine): a faixa dos primeiros minutos de
   uma "abertura" concentra a descoberta de preço; fechar acima dela indicaria fluxo direcional.
   Em cripto não há leilão de abertura, então a hipótese já nasce mais fraca que em ações.
2. **Calendário**: fluxo de ETF/ações dos EUA, funding de 8h e virada do dia poderiam criar horas melhores.
3. **Momentum intradiário**: o retorno até a abertura da sessão preveria o resto do dia (como em ações).

## Método
- Dados: 15m de BTC/ETH/SOL (SOL desde 08/2020), 1h de 23 moedas, perp 1h + funding de 19.
- Sessões: `utc00` 00:00 UTC (7 dias); `asia` 09:30 Hong Kong = 01:30 UTC; `eu` 08:00 Londres;
  `us` 09:30 Nova York (as três com horário de verão do fuso, só dias úteis); `us7` = us nos 7 dias.
- ORB: faixa = máx/mín das primeiras 1/2/4 barras de 15m; gatilho = primeira barra que FECHA acima da
  máxima até 6h depois da abertura; entrada na abertura da barra seguinte; stop no meio ou na base da
  faixa (gap além do stop sai na abertura); alvo 1R/1,5R/2R ou sem alvo; saída por tempo 6,5h/12h/24h
  depois da abertura; filtro: sem, ou fechamento diário de ontem > média de 20/50 dias. Stop e alvo na
  mesma barra = stop. Risco < 0,05% do preço é recusado (igual ao trader-exit).
- Custos: spot 0,15% por lado (0,30% ida e volta); short como perp a 0,10% por lado, usando o preço
  spot e SEM funding (exploração, otimista).
- Curva: 1% de risco por trade, posição limitada a 1/3 do capital por moeda (sem alavancagem).
- Os scripts `d1`-`d4` cortam os dados em 31/12/2023 na carga; só `validar.py` lê 2024-2025.

## Variantes testadas na descoberta (2020-2023)
| bloco | variantes | líquido > 0 | PF >= 1,3 | observação |
|---|---|---|---|---|
| ORB comprado (3 moedas agrupadas) | 1080 | 67 | 1 | com alvo (810): só 7 positivas, PF máx 1,10; saída em 6,5h (360): zero positivas |
| ORB vendido (exploração) | 1080 | 62 | 0 | |
| Janelas hora de entrada x duração (23 moedas) | 192 | 8 | - | nenhuma positiva nas duas metades; maior \|t\| do excesso = 2,3 |
| Janelas por dia da semana | 70 | - | - | só reflete a alta de 2020-21 |
| Momentum intradiário | 192 (+48 bases) | 77 | 3 | 1 positiva nos 4 anos |

ORB original (EUA, meio da faixa, saída 6,5h, sem filtro), descoberta, 3 moedas:

| faixa | alvo | trades | acerto | PF | bruto/trade | líquido/trade |
|---|---|---|---|---|---|---|
| 15 min | 1R | 1993 | 41,3% | 0,45 | -0,01% | -0,31% |
| 15 min | 2R | 1993 | 34,0% | 0,60 | +0,03% | -0,27% |
| 30 min | 1R | 1812 | 44,4% | 0,53 | +0,01% | -0,29% |
| 60 min | 1R | 1516 | 47,7% | 0,65 | +0,08% | -0,22% |
| 60 min | 2R | 1516 | 37,6% | 0,73 | +0,10% | -0,20% |

O bruto é praticamente zero: o risco típico de uma faixa de 15 min é ~0,2-0,5% do preço, do mesmo
tamanho do custo de 0,30%. Acerto de 41% num alvo 1R (precisa de >50% antes de custos) mostra que nem
bruto há vantagem. O que aparece no topo do grid são só as variantes SEM alvo e com 24h de posição,
que já não são ORB: são uma aposta de tendência diária.

**Calendário**: o perfil de retorno por hora tem correlação de -0,44 entre 2020-21 e 2022-23 (não é
estável); a melhor hora rende ~0,05% bruto, 6x menor que o custo. Nenhuma janela tem excesso sobre a
base maior que 0,09%. Dia da semana: sexta/sábado melhores na média (t ~2), mas muda de sinal entre
anos. Fim de semana x dias úteis: inverte entre as metades. Hora antes/depois do funding: <= 0,03%
no spot; nos perps o maior efeito (0,19% na hora seguinte a funding > 0,05%) é menor que o custo de
0,20% e vem de 2021. **Nada sobrevive a 0,3%.**

**Momentum**: correlação de postos entre o retorno até a abertura dos EUA e o retorno seguinte troca
de sinal entre metades (BTC +0,06 / -0,07 em 24h). Primeira meia hora x última meia hora dos EUA:
correlação negativa pequena (-0,06 a -0,09), efeito de ~0,05%. O único bolsão foi "subiu > 2% nas 6h
antes das 08:00 de Londres" (variante C).

## Variantes que viram a validação: 5 (uma rodada, sem ajuste depois)
Escolhidas só com a descoberta: R = ORB original (referência); A, B = topo do grid comprado;
C = topo do momentum; E = topo do short. Retornos por trade sobre o valor da posição.

| variante | janela | trades | acerto | PF | bruto | líquido | Sharpe | DD máx | por ano (líquido/trade) |
|---|---|---|---|---|---|---|---|---|---|
| R ORB original US 15m, meio, 1R, 6,5h | desc. | 2010 | 41,4% | 0,46 | -0,01% | -0,31% | -5,4 | -87% | -0,37 / -0,27 / -0,34 / -0,26 |
| | valid. | 1060 | 44,5% | 0,43 | 0,00% | -0,30% | -6,2 | -68% | -0,31 / -0,30 |
| A ORB Ásia 60m, base, sem alvo, 24h, MM50 | desc. | 825 | 31,4% | 1,36 | +0,69% | +0,39% | 1,16 | -18% | +0,60 / +0,58 / -0,13 / +0,27 |
| | valid. | 467 | 29,3% | 0,87 | +0,17% | -0,13% | -0,64 | -21% | -0,15 / -0,10 |
| B ORB EUA 60m, base, sem alvo, 24h, MM50 | desc. | 846 | 39,1% | 1,22 | +0,58% | +0,28% | 1,14 | -27% | +0,24 / +0,08 / -0,28 / +0,75 |
| | valid. | 422 | 34,1% | 0,85 | +0,12% | -0,18% | -0,62 | -38% | -0,34 / +0,03 |
| C Momentum Europa (6h > 2%), 6,5h | desc. | 370 | 47,6% | 1,49 | +0,77% | +0,47% | 0,93 | -12% | +0,74 / +0,56 / +0,03 / +0,69 |
| | valid. | 156 | 43,6% | 0,49 | -0,19% | -0,49% | -2,0 | -23% | -0,35 / -0,65 |
| E ORB vendido EUA 60m, 24h, abaixo da MM50 | desc. | 741 | 37,3% | 1,23 | +0,47% | +0,27% | 0,80 | -21% | +0,19 / +0,33 / +0,45 / -0,09 |
| | valid. | 395 | 39,2% | 0,78 | -0,07% | -0,27% | -1,0 | -38% | -0,45 / -0,15 |

Comparação: comprar e segurar BTC rendeu +488% (2020-23, DD -77%) e +107% (2024-25, DD -32%), Sharpe
1,0 nas duas janelas; caixa 0%. Todas as variantes perderam para o caixa na validação.

## Testes de sanidade (descoberta, `d4_sanidade.py`)
- Atraso de +1 barra: A +0,39% -> +0,37%; B +0,28% -> +0,22%; C +0,47% -> +0,44%; E +0,27% -> +0,19%.
  Não desaba nem melhora: sem sinal de olhar o futuro.
- Embaralhado (300 sorteios, mesmas quantidades, dias aleatórios): p = 0,000 (A), 0,003 (B), 0,003 (C),
  0,000 (E). **Esses p-valores são otimistas**: os trades das 3 moedas caem nos mesmos dias. Com a
  cesta por dia, o t de A cai de 2,76 para 1,24 e o de B de 1,85 para 0,70.
- Vizinhança +-25% na descoberta: todos os vizinhos de A, B, C e E continuam positivos (PF 1,04 a 1,46).
  Ou seja, a descoberta parecia "robusta" e mesmo assim falhou fora da amostra.
- Na validação, embaralhado: p = 0,40 (A), 0,20 (B), 0,95 (C), 0,70 (E): indistinguível de entrada aleatória.

## Candidatas
Nenhuma. Critérios não atendidos na validação: PF >= 1,3 (máx 0,87), anos positivos (0/2 em A, C, E;
B com 2025 em +0,03%), drawdown < 15% (todas acima).

## Limitações e suspeitas
- A, B e E não são ORB "de verdade": 24h de posição sem alvo é beta de tendência; o ganho de 2020-21 e
  2023 some quando o mercado vira lateral/volátil (2024-25 teve muita reversão dentro do dia).
- 2.600+ variantes na descoberta: o topo é em boa parte sorte de seleção (1 PF >= 1,3 em 1080).
- Short simulado com preço spot e sem funding; com dados de 15m do perp seria igual ou pior.
- Só 3 moedas em 15m, muito correlacionadas; feriados de bolsa não foram excluídos das sessões.
- Candles de 15m não mostram a ordem dentro da barra (regra conservadora: stop primeiro).
- Slippage fixo de 0,05% é generoso na abertura dos EUA e em rompimentos; o resultado real seria pior.
- A validação foi vista uma vez por 5 variantes; não houve segunda rodada nem ajuste posterior.
