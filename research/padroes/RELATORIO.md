# Catálogo de padrões diários por tipo de mercado (rodada 2, 23/12/2026)

Reproduzir: `python research/padroes/run.py` (cerca de 40 s). Saídas em `out/`:
`tabela.csv` (uma linha por célula e janela), `cruzamento.csv`, `resumo_7d.csv`, `por_ano.csv`, `placebo.csv`.

## Conclusão
**Nenhum padrão mostrou uma vantagem de compra robusta.** De 1.120 células por janela (984 testáveis),
32 passam em Benjamini-Hochberg (10%) na descoberta: 10 com excesso positivo, 22 negativo. Só 2 das
positivas continuam positivas na validação, e as duas são frágeis (ver abaixo). As outras 8 são armadilha.
O que se repete com mais frequência é o contrário: sinais que **pioram** o resultado em moedas pequenas e memes.

## Como foi medido
- 526 séries (567 arquivos; 35 com menos de 120 dias e 6 lastreados/espelhos fora). 14 quebras de série
  por buraco > 3 dias: nada é calculado atravessando. Série que sai da corretora antes de 31/12/2025:
  a posição é encerrada no último fechamento (coluna `n_saida_forcada_deslistagem`).
- Mercado: posição na mediana do volume financeiro dos até 30 dias anteriores (grandes 1-10, médias 11-50,
  pequenas >50 com >= 1 milhão USDT/dia); memes pela lista do protocolo (>= 1 milhão), sem sair do grupo por volume.
- Custo por lado: 0,15% / 0,25% / 0,60%; meme paga 0,60% em qualquer grupo.
- Entrada na abertura de t+1, saída no fechamento de t+1, t+3, t+7, t+14. A saída tem de caber na janela.
- Excesso = retorno do sinal menos a média de todas as moedas-dia do mesmo mercado, regime, janela e horizonte.
  Duas médias: **por sinal** (`excesso_medio`) e **por dia** (`excesso_por_dia`, cada dia pesa 1; é a do teste t).
- O t usado no BH é agrupado por dia e corrigido (Newey-West) pela sobreposição dos horizontes; só células
  com >= 30 dias distintos. O intervalo de Wilson usa o nº de sinais e por isso é **estreito demais**.
- Também há `excesso_vs_mesmo_dia` (contra as moedas do mesmo grupo no mesmo dia): separa escolha de moeda de escolha de data.

### Definições (adaptadas do scanner, fixadas antes de ver resultado)
rompimento20: fechamento acima dos 20 fechamentos anteriores (volume >= 1,5x ou < 1,5x a média dos 20 dias anteriores).
bandeira_original: alta > 10% nos 10 dias antes dos últimos 5 e esses 5 em faixa < 5%. bandeira_cripto: > 25%,
faixa < 10% e fechamento a 5% ou menos da máxima de 15 dias. retomada_mm20, sobrevenda (RSI 14 de Wilder < 30),
repiques (RSI volta a >= 30; ou alta no dia seguinte a RSI < 30). pico_volume: >= 3x. queda/alta_forte: além de
2 desvios dos 60 retornos anteriores. recem_listada: dias 2 a 30.

## O que cada padrão faz, em linguagem simples (7 dias, excesso sobre a base, D / V, pontos percentuais)
Por dia (`*` = |t| >= 2; `°` = menos de 30 dias):

| padrão | grandes | medias | pequenas | memes |
|---|---|---|---|---|
| rompimento20 | +2.6* / +1.4 | +0.6 / -1.4 | +0.5 / -0.8 | +5.9 / +4.8 |
| rompimento20_com_volume | +4.2* / +2.1 | +0.1 / -0.7 | +0.2 / -0.9 | +7.5 / +4.8 |
| rompimento20_sem_volume | +2.8* / +0.7 | +3.7* / -1.5 | +2.1 / -0.2 | -0.5 / +1.9 |
| bandeira_original_10_5 | +2.2 / -0.9 | +2.1 / +0.4 | +2.4 / -0.0 | +7.8 / -1.7 |
| bandeira_cripto_25_10 | +4.2* / +1.0 | +4.5* / +1.9 | +5.8* / -0.5 | +3.8° / +5.9 |
| retomada_mm20 | -0.3 / -0.7 | -0.5 / -1.1 | -1.2 / -1.0 | -1.3 / +0.0 |
| sobrevenda_rsi30 | +0.5 / +3.3 | -0.9 / -1.1 | -1.1 / -2.1 | +2.3 / +1.1 |
| repique_rsi_volta_acima30 | +2.9 / -2.2° | +0.3 / -2.6 | -0.7 / -1.1 | +1.0 / -0.2 |
| repique_alta_apos_sobrevenda | +0.3 / -1.4 | -0.7 / -1.5 | -0.9 / -1.6 | +4.5 / -0.4 |
| pico_volume_alta | +3.2 / +4.8 | +0.1 / -0.8 | -0.9 / -1.1 | +8.8 / +4.4 |
| pico_volume_queda | -1.6 / +3.3° | -0.4 / -4.0 | -2.2 / -3.0* | +2.8 / +5.3 |
| queda_forte_2dp | -3.9 / +1.8 | -2.3 / -1.1 | -3.9* / -4.2* | -3.5 / -2.2 |
| alta_forte_2dp | +3.7* / +0.9 | +2.0 / -0.5 | -0.3 / -1.1 | +9.0 / +5.2 |
| recem_listada_d2_30 | -2.1 / -5.2* | -0.5 / -1.0 | -0.9 / +1.4 | -8.1* / -0.4 |

Por sinal:

| padrão | grandes | medias | pequenas | memes |
|---|---|---|---|---|
| rompimento20 | +3.2 / +2.6 | +3.3 / +1.1 | +2.4 / +2.0 | +3.5 / +5.6 |
| rompimento20_com_volume | +3.5 / +5.4 | +1.8 / +2.6 | +1.5 / +1.6 | +5.6 / +8.6 |
| rompimento20_sem_volume | +3.0 / +0.9 | +4.7 / -0.1 | +3.5 / +2.3 | -0.9 / +1.7 |
| bandeira_original_10_5 | +1.7 / +0.2 | +1.1 / +0.5 | +1.6 / -0.8 | +6.8 / +1.0 |
| bandeira_cripto_25_10 | +5.6 / +0.3 | +4.3 / +0.6 | +6.5 / -0.3 | +3.3° / +3.6 |
| retomada_mm20 | -0.2 / -0.9 | -0.0 / -1.5 | -0.8 / -1.7 | -0.7 / -2.3 |
| sobrevenda_rsi30 | +2.1 / +4.2 | +1.9 / +2.1 | +2.7 / +2.7 | +2.4 / +0.9 |
| repique_rsi_volta_acima30 | +1.5 / -1.2° | +0.5 / +0.0 | -0.1 / +0.4 | +1.3 / -1.5 |
| repique_alta_apos_sobrevenda | +1.0 / -0.5 | +0.9 / +0.2 | +1.5 / +1.1 | +4.4 / -1.4 |
| pico_volume_alta | +2.9 / +7.3 | +0.5 / +0.9 | -1.4 / -0.1 | +6.6 / +11.1 |
| pico_volume_queda | -1.4 / +5.2° | +1.2 / +3.1 | -1.3 / +1.1 | +2.6 / +3.6 |
| queda_forte_2dp | -2.4 / +1.7 | -1.7 / +1.1 | -0.6 / +1.4 | -4.1 / -2.3 |
| alta_forte_2dp | +3.1 / +2.6 | +1.3 / +1.0 | +0.4 / +1.2 | +6.5 / +7.3 |
| recem_listada_d2_30 | -2.0 / -4.5 | -0.6 / -0.6 | -2.4 / +1.1 | -8.6 / +3.2 |

As duas tabelas discordam bastante. A "por sinal" dá mais peso a dias em que muitas moedas disparam juntas
(ou seja, a momentos do mercado, poucos e repetidos); por isso parece melhor. Não trate o número por sinal como
vantagem sem o por dia concordar.

- **Rompimento de 20 dias**: nas grandes e memes, ligeiramente a favor nas duas janelas, sem significância na
  validação. Nas médias e pequenas não muda nada (ou piora na validação). Volume alto não resolve.
- **Bandeira de alta**: a melhor da descoberta em médias e pequenas (+4 a +6 p.p.) e quase zero na validação. Armadilha.
  A versão original 10%/5% também encolhe para zero.
- **Retomada da média de 20**: não ajuda em mercado nenhum; levemente negativa.
- **Sobrevenda e repiques**: não muda a probabilidade de forma confiável. O retorno por sinal positivo vem de
  dias de queda geral; por dia o efeito é nulo ou negativo.
- **Pico de volume**: com alta, favorável em grandes e memes mas sem significância (poucos dias, caudas); em
  pequenas é ruim no curtíssimo prazo (1 e 3 dias). Com queda, ruim em pequenas e médias.
- **Queda forte (< -2 desvios)**: não é oportunidade de compra; em pequenas continua caindo nas duas janelas
  (7 dias: t -2,9 e -2,3; essa célula não entrou na lista do BH).
- **Alta forte (> +2 desvios)**: favorável em grandes e memes, fraca na validação; ruim em pequenas com BTC fraco.
- **Recém-listada**: não comprar em memes com BTC abaixo da média de 50; no resto, nada confiável.

Os cortes por regime de 50 e 200 dias, os 4 horizontes, probabilidade, Wilson, mediana, base e percentil 5
estão em `out/tabela.csv`.

## Células que "se sustentam" (BH na descoberta, mesmo sinal e retorno líquido > 0 na validação)
| padrão | mercado | regime | dias | excesso/dia D / V | t D / V | retorno líq. D / V | prob. alta (base) D / V | nº dias D / V |
|---|---|---|---|---|---|---|---|---|
| rompimento20_sem_volume | grandes | todos | 1 | +1.0 / +0.7 | 3.2 / 2.2 | +0.4 / +0.2 | 44 (46) / 43 (43) | 480 / 220 |
| alta_forte_2dp | grandes | acima200 | 7 | +4.7 / +2.0 | 3.1 / 1.3 | +6.5 / +3.3 | 57 (48) / 54 (43) | 192 / 90 |

Por que **não** viram regra:
1. `rompimento20_sem_volume`, grandes, 1 dia: a probabilidade de alta é igual à base (44% x 46%; 43% x 43%), a
   mediana líquida é negativa (-0,5% e -0,4%); o ganho vem da cauda. Retorno líquido na validação +0,23% com
   t = 0,6 (indistinguível de zero). Atrasando 1 barra, o excesso da validação cai de +0,7 para +0,1.
   Ano de 2022 negativo.
2. `alta_forte_2dp`, grandes, BTC acima da MM200, 7 dias: t do excesso 1,3 na validação, t do retorno líquido 0,7;
   2025 negativo (-3,1%); é um de muitos cortes de regime. Tirando os 5 melhores sinais, o excesso cai de
   +5,0 para +3,7 (descoberta) e de +4,2 para +1,8 (validação) p.p. por sinal. Pior caso (p5): -18% a -20%.

## Armadilhas (boas na descoberta, falham na validação)
| padrão | mercado | regime | dias | excesso/dia D / V | t D / V | retorno líq. D / V | prob. alta (base) D / V | nº dias D / V |
|---|---|---|---|---|---|---|---|---|
| rompimento20_sem_volume | medias | todos | 1 | +0.8 / -0.6 | 3.2 / -1.8 | +0.2 / -0.8 | 42 (44) / 40 (41) | 780 / 323 |
| rompimento20_sem_volume | medias | todos | 3 | +1.8 / -1.2 | 3.2 / -1.9 | +1.8 / -1.7 | 49 (46) / 41 (42) | 778 / 323 |
| rompimento20_sem_volume | medias | todos | 7 | +3.7 / -1.5 | 3.0 / -1.3 | +5.4 / -1.7 | 52 (46) / 42 (41) | 774 / 323 |
| rompimento20_sem_volume | medias | acima200 | 1 | +1.2 / -0.6 | 3.6 / -1.9 | +0.4 / -0.8 | 43 (45) / 40 (41) | 538 / 264 |
| rompimento20_sem_volume | medias | acima200 | 3 | +2.2 / -1.4 | 3.3 / -1.9 | +2.4 / -2.1 | 49 (46) / 39 (40) | 536 / 264 |
| bandeira_cripto_25_10 | pequenas | todos | 3 | +3.0 / +0.0 | 3.2 / 0.0 | +2.7 / -3.4 | 51 (41) / 37 (40) | 446 / 320 |
| bandeira_cripto_25_10 | pequenas | todos | 7 | +5.8 / -0.5 | 3.8 / -0.3 | +6.2 / -2.3 | 56 (43) / 35 (39) | 442 / 319 |
| bandeira_cripto_25_10 | pequenas | acima200 | 7 | +5.9 / +0.2 | 3.0 / 0.1 | +7.3 / -2.3 | 57 (45) / 35 (36) | 279 / 280 |

## Evitar (excesso negativo nas duas janelas, passou BH na descoberta)
| padrão | mercado | regime | dias | excesso/dia D / V | t D / V | retorno líq. D / V | prob. alta (base) D / V | nº dias D / V |
|---|---|---|---|---|---|---|---|---|
| retomada_mm20 | pequenas | todos | 1 | -0.7 / -0.2 | -3.9 / -0.8 | -1.4 / -1.4 | 33 (39) / 33 (37) | 1029 / 674 |
| retomada_mm20 | pequenas | abaixo50 | 1 | -1.0 / -0.3 | -3.3 / -0.8 | -1.7 / -2.3 | 31 (37) / 29 (37) | 506 / 294 |
| retomada_mm20 | pequenas | abaixo50 | 3 | -1.8 / -0.9 | -3.2 / -1.3 | -2.5 / -2.5 | 34 (38) / 36 (41) | 506 / 292 |
| pico_volume_alta | pequenas | todos | 1 | -1.0 / -0.4 | -3.7 / -1.4 | -2.2 / -1.9 | 30 (39) / 32 (37) | 1119 / 713 |
| pico_volume_alta | pequenas | todos | 3 | -1.5 / -0.9 | -3.0 / -1.7 | -2.7 / -2.2 | 32 (41) / 35 (40) | 1117 / 711 |
| pico_volume_alta | pequenas | abaixo50 | 1 | -1.4 / -0.3 | -3.2 / -0.6 | -3.4 / -1.7 | 25 (37) / 33 (37) | 532 / 301 |
| pico_volume_alta | pequenas | abaixo200 | 1 | -1.5 / -0.6 | -3.8 / -1.0 | -2.8 / -1.7 | 29 (38) / 34 (39) | 523 / 160 |
| pico_volume_alta | pequenas | abaixo200 | 3 | -2.6 / -2.4 | -4.3 / -2.7 | -4.4 / -1.4 | 30 (41) / 39 (47) | 523 / 158 |
| rompimento20_com_volume | pequenas | abaixo50 | 1 | -1.6 / -1.2 | -3.1 / -2.0 | -3.0 / -2.8 | 28 (37) / 29 (37) | 413 / 254 |
| rompimento20_com_volume | pequenas | abaixo200 | 1 | -1.5 / -1.8 | -3.5 / -2.5 | -1.8 / -1.6 | 33 (38) / 40 (39) | 423 / 140 |
| rompimento20_com_volume | medias | abaixo50 | 7 | -5.6 / -6.9 | -3.2 / -2.7 | -5.2 / -10.0 | 30 (42) / 19 (44) | 244 / 75 |
| rompimento20 | pequenas | abaixo200 | 1 | -1.2 / -1.3 | -3.5 / -2.2 | -1.4 / -1.2 | 34 (38) / 40 (39) | 460 / 155 |
| rompimento20 | memes | abaixo200 | 14 | -9.3 / -3.4 | -2.9 / -0.4 | -7.7 / +2.3 | 30 (39) / 45 (47) | 60 / 33 |
| alta_forte_2dp | pequenas | abaixo200 | 3 | -3.1 / -1.4 | -4.2 / -1.2 | -3.9 / -1.3 | 30 (41) / 40 (47) | 453 / 144 |
| recem_listada_d2_30 | memes | abaixo50 | 7 | -12.0 / -2.8 | -3.4 / -0.9 | -13.7 / -2.9 | 15 (34) / 41 (41) | 113 / 52 |
| recem_listada_d2_30 | memes | abaixo50 | 14 | -16.8 / -13.1 | -3.1 / -4.2 | -19.4 / -16.6 | 16 (34) / 9 (36) | 113 / 52 |

Várias têm validação com |t| < 2: são "mesmo sinal", não confirmação forte. Úteis como **filtro de não-compra**
(pico de volume, rompimento e retomada em pequenas com BTC fraco), sem promessa de ganho, pois não há venda a descoberto.

## Cruzamentos (dois filtros)
Padrões escolhidos só pela descoberta (maior t com excesso e retorno positivos, um por família): bandeira_cripto,
rompimento20_sem_volume, alta_forte_2dp, pico_volume_queda, repique_rsi_volta_acima30. Filtros: regime 50 x
(volume, força relativa 30 dias, BTC subiu/caiu no dia). 960 células por janela, 552 testáveis, 7 passam BH,
todas de efeito **negativo**. **Zero combinações de compra** passaram o critério de escolha na descoberta
(BH, retorno > 0, melhor que o padrão sozinho e que o filtro sozinho); portanto nada foi levado à validação.
No geral, os filtros só fatiam a amostra: a melhora mediana é menor que 1 p.p. A única com alguma consistência é
"sinal em dia de BTC em queda" (correlação da melhora D x V 0,51; mesmo sinal 71%; mediana +0,4 / +0,9 p.p.), pequena
demais frente ao ruído e ao custo para usar sozinha, e é observação posterior, não testada como regra.

## Testes de sanidade
- Placebo (calendário de cada padrão deslocado ao acaso, moedas sorteadas; 20 rodadas): 4,8% de p < 0,05
  (esperado 5%), mas em média 4 células passam o BH por rodada (máximo 15), contra 32 reais. Há mais achados que o
  acaso, porém **vários dos 32 podem ser acaso**, porque as células são muito dependentes entre si.
- Sinal atrasado 1 barra: coluna `excesso_medio_sinal_atrasado_1d`.
- Entre as células testáveis com >= 30 dias na validação, o excesso por dia tem o mesmo sinal nas duas janelas em 65%
  (correlação 0,50). 171 têm excesso e retorno positivos nas duas **sem** filtro BH: não é evidência, é o que se
  esperaria ao olhar mil células correlacionadas.

## Limitações
- O download (`research/fetch_r2.py`) descarta todo par terminado em `UPUSDT`, o que excluiu moedas reais
  como JUP e SYRUP. Vale corrigir.
- Troca de ticker / redenominação aparece como moeda nova (afeta "recém-listada"). A lista de memes é fixa e
  escolhida hoje (vê o futuro quanto a quais viraram meme).
- Moeda nova com volume enorme no 1º dia entra em grandes/médias (cerca de 6% das linhas das grandes têm < 30 dias);
  excluí-las não mudou as duas células sustentadas.
- Custos fixos; em moeda pequena no dia de pico o slippage real pode ser bem maior. Saída de deslistada no último
  fechamento é otimista.
- A validação já foi vista uma vez por esta frente; qualquer ajuste a partir daqui não é mais teste fora da amostra.
  2025 foi muito ruim para altcoins; duas janelas são só dois regimes.
- Nada aqui deve ir ao agente como sinal de compra; no máximo como filtro de não-compra, a testar em simulação.
