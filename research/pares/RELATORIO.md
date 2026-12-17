# Frente PARES: pares e valor relativo (neutro ao mercado)

**Veredito: nenhuma candidata.** Nada desta frente passa nos critérios do PROTOCOLO na validação (2024-2025).
A única família com resultado positivo na descoberta (seguir a tendência da razão entre moedas) zerou na validação.

Reproduzir: `python research/pares/run.py` (cerca de 1 minuto). Tabelas em `research/pares/out/`; a saída
completa, com TODAS as variantes, está em `out/saida_completa.txt` e copiada no apêndice.

## Como foi simulado
- Barras de 1h, 2020-2025. Sinal com a barra fechada em t, execução na abertura de t+1.
- Perna comprada no spot, perna vendida no perpétuo, 50% do capital em cada perna (1x bruto). Custos por lado de
  `common.side_cost` (spot 0,15%, perp 0,10%, memes 0,6%/0,55%) e funding real na perna em perp.
- Par cruzado (ETHBTC etc.): numa conta em USDT não serve para ficar neutro (comprar ETHBTC exige ter BTC, ou seja,
  estar exposto a BTC). Por isso tudo foi simulado como spot + perp; os pares cruzados só definiram o universo.
- Universo fixado antes dos resultados: os 8 pares citados na tarefa (ETH/BTC, LTC/BTC, BNB/BTC, XRP/BTC, ADA/BTC,
  LINK/BTC, SOL/BTC, SOL/ETH), cada um com 1/8 do capital (pernas de ~5,5 USDT, no limite da ordem mínima).
  Mais 8 pares "parentes" de robustez (BCH/BTC, BCH/LTC, ETC/ETH, XLM/XRP, ATOM/DOT, AVAX/SOL, NEAR/SOL, UNI/LINK).
- Uma posição só negocia quando o alvo muda; entre mudanças as unidades ficam paradas. O retorno diário é o
  resultado do dia dividido pelo patrimônio no início do dia (saldo + resultado aberto).
- O motor foi conferido à mão num trade (preço, custos e funding batem até a 15ª casa).

## H1: reversão do spread (z-score do log da razão)
Por que deveria funcionar: moedas parecidas voltariam a uma relação de equilíbrio.
O que os dados dizem (descoberta): os spreads NÃO são estacionários. Em 15 de 16 pares o teste tipo Dickey-Fuller
não rejeita raiz unitária; meia-vida de 100 a 450 dias; a razão de variâncias de 20 dias fica acima de 1 na
maioria dos pares principais (tendência, não reversão). Só XRP/BTC parece reverter (meia-vida 47 dias).
Resultado: as 17 variantes (janela 3 a 60 dias, limiar 1,5/2/2,5, saída em z=0 ou por tempo, com e sem stop em
|z|>=4) perdem ANTES dos custos, em todos os anos: PF 0,41 a 0,66, Sharpe -0,6 a -4,2, bruto de -19% a -44% ao ano.
Taxa de acerto de 60% com perdas grandes: o perfil clássico de quem vende tendência. **Morta; não viu a validação.**

## H2: tendência do spread (rompimento Donchian do log da razão)
Regra: compra a razão A/B (A no spot, B vendido no perp) quando o log da razão fecha acima da máxima das N horas
anteriores; sai quando fecha abaixo da mínima das N/2 horas anteriores; simétrico para a venda.

| Variante | Janela | Trades | PF | Sharpe | CAGR | DD máx. | Giro/ano | Custo/ano | Funding/ano | Por ano |
|---|---|---|---|---|---|---|---|---|---|---|
| [1] N=336h, saída 168h, 8 pares | descoberta | 635 | 1,87 | 1,79 | +39,0% | -17,5% | 40,5x | 5,1% | +4,4% | 2020 +56,5%, 2021 +54,2%, 2022 +13,8%, 2023 +36,2% |
| [1] idem | **validação** | 393 | 1,02 | -0,19 | -3,5% | -20,2% | 49,0x | 6,1% | +3,1% | 2024 +2,6%, 2025 -9,3% |
| [2] N=336h, saída 168h, 16 pares | descoberta | 1314 | 1,43 | 1,31 | +20,8% | -17,8% | 42,0x | 5,3% | +4,5% | 2020 +31,8%, 2021 +33,9%, 2022 +5,8%, 2023 +14,3% |
| [2] idem | **validação** | 786 | 0,90 | -0,68 | -7,3% | -18,4% | 48,9x | 6,1% | +2,6% | 2024 -10,4%, 2025 -4,1% |
| BTC comprar e segurar | descoberta / validação | - | - | 1,00 / 1,00 | +55,7% / +43,9% | -76,6% / -32,0% | - | - | - | 2024 +121,3%, 2025 -6,3% |

Na descoberta parecia ótima: vizinhança estável (N 252/420 e saída 126/210: Sharpe 1,65 a 1,95), atrasar o sinal
em 1, 2, 5 e 23 barras não muda nada (Sharpe 1,88 / 1,87 / 1,86 / 1,65), e nenhum de 30 embaralhamentos chegou
perto (média 0,15, máximo 1,36). Mesmo assim falhou fora da amostra: na validação o resultado bruto foi +1% ao ano
contra 6% de custos; só o funding recebido (+3%) segura o prejuízo. Por par, na validação, 4 dos 8 principais e
11 dos 16 perdem.
Sinais de alerta que já existiam na descoberta: (a) nos 8 pares extras a mesma regra dava Sharpe 0,31; o ganho
vinha de SOL, ADA, XRP, BNB e ETH contra BTC em 2020-2021, isto é, da "temporada de altcoins" e do viés de
sobrevivência (a lista é de moedas que venceram); (b) drawdown de 17,5% já acima do limite de 15%;
(c) 4 a 5 pontos do retorno anual são funding recebido, que não depende do sinal.

## H3: reversão de curto prazo entre moedas (perdedoras x vencedoras)
19 moedas com perp; a cada H horas ordena pelo retorno das últimas L horas; compra as k piores (spot) e vende as k
melhores (perp), 50% por lado. 56 variantes (L de 4h a 30 dias, H de 4h a 7 dias, k 3 e 5, spot+perp e tudo perp,
reversão e o inverso, momento).
- Reversão: só L=4h tem bruto positivo (+15% ao ano com k=3), contra 514% de custos (giro de 3.471x por ano).
  Em todos os outros horizontes a reversão perde já no bruto. Sharpe de -0,6 a -11. **Morta.**
- Momento (o inverso): bruto positivo de 24h em diante, mas só paga os custos com L >= 7 dias; melhor da descoberta:
  L=720h, H=168h, k=5, Sharpe 1,08, com drawdown de 44% (reprova no critério). Rodada na validação como controle
  [3]: Sharpe 0,05, CAGR -3,9%, DD -42,5% (2024 +4,0%, 2025 -11,3%). Mesmo fenômeno da H2, mesmo destino.

## H4: líder-seguidor (BTC na hora t prevê altcoins em t+1?)
Não. A correlação entre o retorno do BTC na barra t e o da altcoin de abertura(t+1) a abertura(t+2) é levemente
NEGATIVA (-0,01 a -0,04). Depois de movimento do BTC acima de 1%, a maioria das altcoins devolve 2 a 7 bps na hora
seguinte (UNI e BCH ficam perto de zero); acima de 2%, de 0 a 26 bps (cerca de 800 casos em 4 anos). O custo de ida e volta em perp é de 20 bps por
perna. As 12 variantes (limiar 0,5/1/2%, 1h e 4h, a favor e contra, cesta de 8 altcoins contra BTC em perp) perdem
de 27% a 98% ao ano. **Morta; não viu a validação.**

## Contagem
- Variantes testadas na descoberta: 17 (H1) + 12 (H2) + 56 (H3) + 12 (H4) = 97.
- **Variantes que viram a validação: 3** ([1], [2] e [3] acima), uma única vez, com parâmetros fixados antes.
  Nenhum ajuste foi feito depois de ver a validação. 2026 não foi tocado.

## Limitações
- Slippage fixo de 0,05% é otimista para ordens em altcoins em horas de rompimento; como nada passou, não muda o veredito.
- A reversão de spread não foi olhada na validação. Como a tendência parou de funcionar em 2024-2025, é possível
  que a reversão tenha melhorado nesse período, mas testar isso agora seria escolher depois de ver o resultado.
  Se alguém quiser retomar, precisa de hipótese nova e de dados que ainda não foram vistos.
- Pernas de ~5,5 USDT ficam abaixo da ordem mínima depois de qualquer perda de 9% na conta; a carteira de 8 pares
  é quase inoperável com R$ 500 mesmo que tivesse vantagem.
- Funding somado por hora e cobrado da posição carregada até o horário; buracos de até 6 barras nos dados
  foram preenchidos com o último preço.
- Embaralhamento: mantém durações e sorteia lado e ordem; o número de trades cai (473 contra 635) porque blocos
  vizinhos do mesmo lado se fundem.

## Apêndice: saída completa de `run.py` (todas as variantes)
Colunas: giro_ano em múltiplos do capital; bruto_ano = resultado de preço antes de custos e funding (fração do
capital por ano); expos = fração do tempo posicionado. "por par" usa o capital inteiro no par.

```

== Estacionariedade do log da razão (descoberta; t_DF < -2,86 rejeitaria raiz unitária a 5%) ==
     par  dias  deriva_log  meia_vida_d  t_DF  VR5  VR20
 ETH/BTC  1461        1.09          188 -2.35 1.00  1.15
 LTC/BTC  1450       -1.20          186 -1.45 0.94  0.80
 BNB/BTC  1421        1.06          450 -1.26 1.00  1.41
 XRP/BTC  1453       -0.68           47 -3.33 1.04  1.31
 ADA/BTC  1431        0.89          228 -1.77 1.03  1.23
LINK/BTC  1445        0.15          119 -2.08 1.00  1.02
 SOL/BTC  1201        2.06          370 -1.10 1.04  1.29
 SOL/ETH  1201        1.64          343 -0.98 1.09  1.25
 BCH/BTC  1461       -1.53          312 -1.48 0.92  0.97
 BCH/LTC  1450       -0.40          206 -1.72 0.92  0.89
 ETC/ETH  1446       -1.67          126 -2.58 1.23  1.16
 XLM/XRP  1439       -0.25          133 -1.88 0.92  1.06
ATOM/DOT  1227       -0.11          114 -1.94 0.75  0.77
AVAX/SOL  1192       -1.18          126 -1.78 1.10  0.91
NEAR/SOL  1170       -2.62          145 -1.86 0.85  0.65
UNI/LINK  1200       -0.35           96 -2.02 0.82  0.75

== Referências (descoberta) ==
             variante sharpe  cagr  maxdd                                           por_ano
BTC comprar e segurar   1.00 55.7% -76.6% 2020:+301.7% 2021:+59.8% 2022:-64.2% 2023:+155.6%
                caixa   0.00  0.0%   0.0%                                                  

== H1 reversão do spread, carteira 8 pares (descoberta) ==
                                 variante trades   pf   win sharpe   cagr  maxdd giro_ano bruto_ano custo_ano funding_ano expos anos_pos                                         por_ano
    H1 rev W=72h k=1.5 (saída z=0 ou 72h)   4669 0.54 60.4%  -4.20 -50.1% -94.0%   292.43     -0.37     36.5%        5.2%  0.62      0/4 2020:-48.9% 2021:-55.1% 2022:-44.0% 2023:-51.9%
    H1 rev W=72h k=2.0 (saída z=0 ou 72h)   3593 0.57 59.2%  -3.55 -42.6% -89.4%   225.08     -0.30     28.1%        4.4%  0.52      0/4 2020:-43.0% 2021:-46.3% 2022:-34.5% 2023:-45.9%
    H1 rev W=72h k=2.5 (saída z=0 ou 72h)   2570 0.58 58.6%  -3.09 -34.5% -82.1%   161.03     -0.25     20.1%        3.5%  0.40      0/4 2020:-36.2% 2021:-40.3% 2022:-20.4% 2023:-39.4%
  H1 rev W=168h k=1.5 (saída z=0 ou 168h)   2117 0.58 64.0%  -2.49 -36.5% -84.1%   132.84     -0.32     16.6%        5.6%  0.63      0/4 2020:-35.7% 2021:-42.2% 2022:-27.0% 2023:-39.9%
  H1 rev W=168h k=2.0 (saída z=0 ou 168h)   1618 0.58 61.6%  -2.21 -31.7% -78.9%   101.54     -0.29     12.7%        4.8%  0.53      0/4 2020:-28.0% 2021:-38.8% 2022:-22.8% 2023:-36.1%
  H1 rev W=168h k=2.5 (saída z=0 ou 168h)   1195 0.58 60.1%  -1.92 -26.5% -71.7%    75.04     -0.24      9.4%        3.8%  0.42      0/4 2020:-25.0% 2021:-28.9% 2022:-21.0% 2023:-30.9%
  H1 rev W=336h k=1.5 (saída z=0 ou 336h)   1111 0.51 66.0%  -2.27 -38.3% -85.9%    70.23     -0.42      8.8%        6.1%  0.64      0/4 2020:-35.8% 2021:-51.4% 2022:-29.2% 2023:-34.7%
  H1 rev W=336h k=2.0 (saída z=0 ou 336h)    853 0.49 61.7%  -2.25 -36.5% -83.9%    53.98     -0.41      6.7%        5.4%  0.55      0/4 2020:-35.1% 2021:-48.4% 2022:-28.3% 2023:-32.2%
  H1 rev W=336h k=2.5 (saída z=0 ou 336h)    611 0.47 58.9%  -2.07 -30.8% -77.8%    38.77     -0.34      4.8%        4.6%  0.42      0/4 2020:-30.2% 2021:-43.3% 2022:-21.3% 2023:-26.3%
  H1 rev W=720h k=1.5 (saída z=0 ou 720h)    496 0.42 63.3%  -1.45 -39.0% -86.8%    31.88     -0.44      4.0%        6.7%  0.62      0/4 2020:-35.5% 2021:-66.7% 2022:-19.2% 2023:-20.5%
  H1 rev W=720h k=2.0 (saída z=0 ou 720h)    390 0.44 61.3%  -1.32 -33.9% -81.9%    25.30     -0.39      3.2%        6.2%  0.55      0/4 2020:-33.4% 2021:-57.4% 2022:-13.6% 2023:-22.1%
  H1 rev W=720h k=2.5 (saída z=0 ou 720h)    300 0.46 60.0%  -1.21 -28.1% -74.4%    19.61     -0.32      2.4%        5.2%  0.45      0/4 2020:-22.6% 2021:-50.2% 2022:-15.7% 2023:-17.7%
H1 rev W=1440h k=1.5 (saída z=0 ou 1440h)    225 0.41 64.0%  -0.62 -31.9% -79.6%    15.10     -0.36      1.9%        7.7%  0.59      0/4  2020:-29.1% 2021:-58.1% 2022:-1.9% 2023:-26.5%
H1 rev W=1440h k=2.0 (saída z=0 ou 1440h)    184 0.46 67.4%  -0.70 -27.8% -74.0%    12.52     -0.30      1.6%        6.9%  0.51      0/4  2020:-25.0% 2021:-53.6% 2022:-3.3% 2023:-19.4%
H1 rev W=1440h k=2.5 (saída z=0 ou 1440h)    143 0.48 67.1%  -0.78 -24.5% -69.5%     9.75     -0.26      1.2%        5.8%  0.42      0/4  2020:-16.8% 2021:-50.6% 2022:-4.5% 2023:-17.5%
          H1 rev W=168h k=2.0 stop |z|>=4   1825 0.66 57.4%  -2.03 -26.4% -71.5%   114.44     -0.19     14.3%        4.1%  0.49      0/4 2020:-22.0% 2021:-29.2% 2022:-23.5% 2023:-30.8%
          H1 rev W=720h k=2.0 stop |z|>=4    454 0.57 54.4%  -1.18 -22.3% -64.3%    29.12     -0.25      3.6%        5.2%  0.52      0/4 2020:-26.7% 2021:-29.6% 2022:-15.1% 2023:-17.0%

== H2 tendência do spread, carteira 8 pares (descoberta) ==
                             variante trades   pf   win sharpe  cagr  maxdd giro_ano bruto_ano custo_ano funding_ano expos anos_pos                                          por_ano
              H2 trend N=168h out=84h   1327 1.45 37.2%   1.43 28.0% -15.7%    83.56      0.33     10.5%        4.3%  0.68      4/4   2020:+49.7% 2021:+40.9% 2022:+5.9% 2023:+20.2%
             H2 trend N=336h out=168h    635 1.87 41.3%   1.79 39.0% -17.5%    40.54      0.37      5.1%        4.4%  0.68      4/4  2020:+56.5% 2021:+54.2% 2022:+13.8% 2023:+36.2%
             H2 trend N=720h out=360h    308 2.81 43.8%   1.59 44.0% -27.4%    20.27      0.45      2.5%        4.5%  0.64      4/4  2020:+36.1% 2021:+132.1% 2022:+8.1% 2023:+26.2%
            H2 trend N=1440h out=720h    149 2.66 39.6%   1.10 32.0% -45.5%    10.38      0.39      1.3%        4.8%  0.60      3/4   2020:+43.7% 2021:+74.6% 2022:-8.4% 2023:+32.3%
           H2 trend N=2160h out=1080h     91 3.80 38.5%   1.22 43.6% -36.3%     6.72      0.48      0.9%        4.9%  0.57      3/4  2020:+32.7% 2021:+134.4% 2022:-1.3% 2023:+38.6%
               H2 viz N=252h out=168h    754 1.75 38.3%   1.73 38.8% -14.8%    47.99      0.37      6.0%        5.0%  0.78      4/4  2020:+55.2% 2021:+59.6% 2022:+10.6% 2023:+35.4%
               H2 viz N=420h out=168h    555 2.11 45.2%   1.95 42.0% -19.7%    35.44      0.39      4.4%        3.9%  0.62      4/4  2020:+59.7% 2021:+57.8% 2022:+17.6% 2023:+37.2%
               H2 viz N=336h out=126h    733 1.72 39.3%   1.65 33.6% -13.7%    46.56      0.34      5.8%        3.7%  0.59      4/4  2020:+50.7% 2021:+44.1% 2022:+10.5% 2023:+33.1%
               H2 viz N=336h out=210h    577 2.10 42.1%   1.82 47.6% -18.7%    37.08      0.44      4.6%        5.1%  0.75      4/4 2020:+54.0% 2021:+100.6% 2022:+15.9% 2023:+32.9%
    H2 trend N=336h out=168h 16 pares   1314 1.43 37.2%   1.31 20.8% -17.8%    42.00      0.22      5.3%        4.5%  0.66      4/4   2020:+31.8% 2021:+33.9% 2022:+5.8% 2023:+14.3%
    H2 trend N=336h out=168h 8 extras    679 1.10 33.4%   0.31  4.0% -35.3%    43.45      0.07      5.4%        4.6%  0.64      2/4    2020:+10.2% 2021:+14.1% 2022:-2.0% 2023:-5.0%
H2 trend N=336h out=168h tudo em perp    635 1.71 40.5%   1.53 32.2% -17.6%    40.50      0.37      4.0%       -2.4%  0.68      4/4  2020:+49.1% 2021:+33.4% 2022:+14.2% 2023:+34.5%

== H2 candidata por par (descoberta; capital inteiro no par) ==
variante trades   pf   win sharpe   cagr  maxdd giro_ano bruto_ano custo_ano funding_ano expos anos_pos                                           por_ano
 ETH/BTC     87 1.80 36.8%   0.94  21.7% -33.5%    44.24      0.24      5.5%        6.6%  0.72      3/4     2020:+49.2% 2021:+39.0% 2022:+8.5% 2023:-2.4%
 LTC/BTC     88 1.01 35.2%   0.05  -2.4% -52.5%    44.47     -0.01      5.6%        6.5%  0.71      3/4    2020:-35.9% 2021:+15.8% 2022:+7.8% 2023:+13.5%
 BNB/BTC     88 1.94 40.9%   0.88  30.3% -27.2%    44.94      0.38      5.6%        3.6%  0.73      2/4   2020:-0.2% 2021:+185.9% 2022:-14.4% 2023:+18.0%
 XRP/BTC     79 2.22 44.3%   1.00  39.6% -38.9%    40.22      0.45      5.0%        4.8%  0.68      4/4   2020:+101.5% 2021:+30.5% 2022:+5.1% 2023:+37.5%
 ADA/BTC     76 2.32 47.4%   1.21  46.9% -30.0%    38.75      0.45      4.9%        6.1%  0.74      4/4    2020:+94.7% 2021:+83.4% 2022:+22.2% 2023:+6.9%
LINK/BTC     85 1.35 40.0%   0.47  11.4% -55.3%    43.24      0.18      5.4%        5.2%  0.70      1/4   2020:+148.0% 2021:-22.4% 2022:-9.9% 2023:-11.2%
 SOL/BTC     65 3.00 44.6%   1.58  89.4% -37.0%    33.77      0.80      4.2%        1.0%  0.57      4/4 2020:+59.8% 2021:+170.3% 2022:+24.2% 2023:+140.5%
 SOL/ETH     67 1.70 43.3%   0.86  34.1% -58.7%    34.67      0.47      4.3%        1.2%  0.57      3/4  2020:+51.4% 2021:-41.0% 2022:+63.5% 2023:+121.6%
 BCH/BTC     92 1.24 30.4%   0.30   4.6% -53.5%    46.80      0.13      5.9%        4.9%  0.73      3/4    2020:+0.4% 2021:+52.7% 2022:-34.6% 2023:+19.4%
 BCH/LTC    100 0.83 26.0%  -0.34 -13.4% -62.9%    50.46     -0.07      6.3%        5.4%  0.67      1/4    2020:-31.3% 2021:-28.9% 2022:-5.3% 2023:+21.6%
 ETC/ETH     85 1.87 35.3%   0.91  33.8% -49.5%    43.76      0.38      5.5%        5.7%  0.75      3/4  2020:+57.0% 2021:+106.1% 2022:+13.5% 2023:-12.7%
 XLM/XRP     93 1.06 32.3%   0.08  -6.3% -73.2%    47.54      0.02      5.9%        7.6%  0.67      1/4    2020:+39.6% 2021:-33.1% 2022:-8.2% 2023:-10.0%
ATOM/DOT     77 1.04 37.7%   0.16  -1.2% -47.0%    39.15      0.04      4.9%        4.7%  0.63      2/4    2020:-9.9% 2021:+31.1% 2022:+20.0% 2023:-32.9%
AVAX/SOL     71 1.38 43.7%   0.50  13.8% -44.5%    37.18      0.24      4.7%        1.4%  0.57      4/4     2020:+7.9% 2021:+23.1% 2022:+7.8% 2023:+17.2%
NEAR/SOL     75 0.78 33.3%  -0.30 -26.6% -81.6%    39.00     -0.14      4.9%        1.9%  0.55      0/4    2020:-22.0% 2021:-43.8% 2022:-2.0% 2023:-32.3%
UNI/LINK     86 0.89 32.6%  -0.12  -9.8% -69.7%    43.73     -0.05      5.5%        5.5%  0.57      1/4   2020:+46.9% 2021:-31.1% 2022:-16.7% 2023:-21.4%

== Sanidade h2_descoberta ==
                             variante trades   pf sharpe  cagr  maxdd                                         por_ano
        base (atraso 1 barra = regra) 635.00 1.87   1.79 39.0% -17.5% 2020:+56.5% 2021:+54.2% 2022:+13.8% 2023:+36.2%
           sinal atrasado +1 barra(s) 635.00 1.93   1.88 41.0% -18.4% 2020:+58.9% 2021:+58.8% 2022:+15.4% 2023:+35.7%
           sinal atrasado +2 barra(s) 635.00 1.93   1.87 40.2% -18.6% 2020:+56.4% 2021:+59.7% 2022:+15.6% 2023:+33.9%
           sinal atrasado +5 barra(s) 635.00 1.94   1.86 40.0% -18.7% 2020:+56.0% 2021:+63.0% 2022:+15.9% 2023:+30.4%
          sinal atrasado +23 barra(s) 635.00 1.81   1.65 34.6% -23.5% 2020:+53.1% 2021:+52.6% 2022:+16.4% 2023:+20.6%
             embaralhado: média de 30 473.00 1.07   0.15  1.0% -36.9%                                             nan
            embaralhado: máximo de 30    nan 1.65   1.36 27.3%   nan%                                             nan
embaralhados com Sharpe >= base: 0/30    nan  nan    nan  nan%   nan%                                             nan

== H3 reversão/momento cross-sectional (descoberta) ==
                             variante sharpe   cagr   maxdd giro_ano bruto_ano custo_ano funding_ano anos_pos                                          por_ano
    H3 xs-rev L=4h H=4h k=3 spot_perp  -9.36 -99.4% -100.0%  3471.19      0.15    514.1%        6.1%      0/4  2020:-97.4% 2021:-99.9% 2022:-98.4% 2023:-99.6%
         H3 xs-rev L=4h H=4h k=3 perp  -7.84 -98.7% -100.0%  3469.43      0.10    425.0%        0.7%      0/4  2020:-94.4% 2021:-99.9% 2022:-96.0% 2023:-99.1%
    H3 xs-mom L=4h H=4h k=3 spot_perp  -9.54 -99.5% -100.0%  3470.65     -0.16    509.8%        5.4%      0/4  2020:-99.6% 2021:-98.5% 2022:-99.9% 2023:-99.4%
         H3 xs-mom L=4h H=4h k=3 perp  -8.00 -98.9% -100.0%  3469.43     -0.10    425.0%       -0.7%      0/4  2020:-99.1% 2021:-96.7% 2022:-99.7% 2023:-98.4%
    H3 xs-rev L=4h H=4h k=5 spot_perp -10.96 -98.1% -100.0%  2640.06      0.03    395.6%        4.8%      0/4  2020:-75.9% 2021:-99.7% 2022:-97.9% 2023:-99.3%
         H3 xs-rev L=4h H=4h k=5 perp  -9.32 -96.6% -100.0%  2638.63     -0.01    328.1%        0.5%      0/4  2020:-68.9% 2021:-99.4% 2022:-95.2% 2023:-98.5%
    H3 xs-mom L=4h H=4h k=5 spot_perp -10.54 -98.2% -100.0%  2639.58     -0.04    392.9%        4.3%      0/4  2020:-76.7% 2021:-98.3% 2022:-99.7% 2023:-99.0%
         H3 xs-mom L=4h H=4h k=5 perp  -8.93 -96.5% -100.0%  2638.63      0.01    328.1%       -0.5%      0/4  2020:-70.5% 2021:-96.7% 2022:-99.4% 2023:-97.7%
   H3 xs-rev L=24h H=4h k=3 spot_perp  -6.24 -96.2% -100.0%  1551.71     -0.84    233.6%        6.6%      0/4  2020:-93.9% 2021:-99.2% 2022:-91.5% 2023:-94.8%
        H3 xs-rev L=24h H=4h k=3 perp  -5.45 -94.4% -100.0%  1550.59     -0.84    190.4%        1.4%      0/4  2020:-91.4% 2021:-99.0% 2022:-85.8% 2023:-92.2%
   H3 xs-mom L=24h H=4h k=3 spot_perp  -2.62 -77.6%  -99.8%  1551.21      0.83    225.0%        5.2%      0/4  2020:-70.1% 2021:-34.4% 2022:-92.6% 2023:-82.5%
        H3 xs-mom L=24h H=4h k=3 perp  -2.09 -70.0%  -99.6%  1550.59      0.84    190.4%       -1.4%      0/4  2020:-61.5% 2021:-22.5% 2022:-89.2% 2023:-75.0%
   H3 xs-rev L=24h H=4h k=5 spot_perp  -6.32 -88.6% -100.0%  1109.25     -0.49    167.7%        5.5%      0/4  2020:-63.8% 2021:-96.5% 2022:-86.4% 2023:-90.4%
        H3 xs-rev L=24h H=4h k=5 perp  -5.54 -85.3% -100.0%  1108.55     -0.49    138.1%        1.4%      0/4  2020:-59.2% 2021:-95.8% 2022:-79.5% 2023:-87.0%
   H3 xs-mom L=24h H=4h k=5 spot_perp  -3.22 -69.1%  -99.6%  1108.93      0.49    164.1%        4.1%      0/4  2020:-19.9% 2021:-50.7% 2022:-89.5% 2023:-78.1%
        H3 xs-mom L=24h H=4h k=5 perp  -2.65 -61.9%  -99.0%  1108.55      0.49    138.1%       -1.4%      0/4  2020:-14.0% 2021:-44.6% 2022:-85.2% 2023:-70.2%
  H3 xs-rev L=24h H=24h k=3 spot_perp  -1.65 -66.8%  -98.8%   573.97     -0.16     84.4%        6.4%      0/4  2020:-72.6% 2021:-70.9% 2022:-65.3% 2023:-56.3%
       H3 xs-rev L=24h H=24h k=3 perp  -1.48 -63.5%  -98.3%   573.65     -0.15     69.8%        0.5%      0/4  2020:-70.4% 2021:-72.0% 2022:-57.4% 2023:-50.2%
  H3 xs-mom L=24h H=24h k=3 spot_perp  -1.08 -55.6%  -97.2%   574.00      0.16     84.0%        5.9%      0/4  2020:-16.4% 2021:-72.7% 2022:-56.8% 2023:-60.7%
       H3 xs-mom L=24h H=24h k=3 perp  -0.96 -52.5%  -96.3%   573.65      0.15     69.8%       -0.5%      0/4  2020:-11.5% 2021:-74.1% 2022:-50.5% 2023:-55.2%
  H3 xs-rev L=24h H=24h k=5 spot_perp  -1.95 -55.1%  -96.1%   434.22     -0.14     64.6%        5.1%      0/4  2020:-37.0% 2021:-67.1% 2022:-59.1% 2023:-52.3%
       H3 xs-rev L=24h H=24h k=5 perp  -1.77 -52.2%  -95.0%   433.82     -0.14     53.7%        0.5%      0/4  2020:-34.2% 2021:-68.8% 2022:-52.4% 2023:-46.6%
  H3 xs-mom L=24h H=24h k=5 spot_perp  -1.22 -41.3%  -91.0%   434.05      0.14     64.5%        4.6%      0/4   2020:-1.6% 2021:-42.4% 2022:-52.1% 2023:-56.4%
       H3 xs-mom L=24h H=24h k=5 perp  -1.08 -38.2%  -89.1%   433.82      0.14     53.7%       -0.5%      1/4   2020:+0.5% 2021:-46.1% 2022:-45.0% 2023:-51.1%
  H3 xs-rev L=72h H=24h k=3 spot_perp  -1.86 -68.4%  -99.1%   347.98     -0.54     51.9%        6.9%      0/4  2020:-68.6% 2021:-78.3% 2022:-64.1% 2023:-59.2%
       H3 xs-rev L=72h H=24h k=3 perp  -1.81 -67.5%  -98.9%   347.80     -0.55     42.5%        1.2%      0/4  2020:-68.5% 2021:-80.2% 2022:-60.0% 2023:-55.7%
  H3 xs-mom L=72h H=24h k=3 spot_perp   0.19  -3.2%  -72.9%   347.85      0.55     50.4%        5.7%      1/4   2020:+33.8% 2021:-3.2% 2022:-16.3% 2023:-19.0%
       H3 xs-mom L=72h H=24h k=3 perp   0.22  -1.9%  -68.5%   347.80      0.55     42.5%       -1.2%      1/4   2020:+37.1% 2021:-14.6% 2022:-9.2% 2023:-13.0%
  H3 xs-rev L=72h H=24h k=5 spot_perp  -1.43 -48.4%  -93.5%   250.33     -0.26     38.0%        5.8%      0/4  2020:-27.3% 2021:-61.6% 2022:-53.8% 2023:-45.3%
       H3 xs-rev L=72h H=24h k=5 perp  -1.39 -47.7%  -93.2%   250.30     -0.26     31.5%        1.3%      0/4  2020:-26.4% 2021:-65.6% 2022:-49.5% 2023:-41.7%
  H3 xs-mom L=72h H=24h k=5 spot_perp  -0.15 -13.7%  -63.0%   250.38      0.27     37.4%        4.6%      1/4   2020:+3.8% 2021:-12.0% 2022:-14.2% 2023:-29.3%
       H3 xs-mom L=72h H=24h k=5 perp  -0.16 -13.9%  -58.8%   250.30      0.26     31.5%       -1.3%      1/4    2020:+5.6% 2021:-23.2% 2022:-9.5% 2023:-25.3%
 H3 xs-rev L=168h H=24h k=3 spot_perp  -1.78 -66.1%  -99.0%   236.88     -0.65     36.0%        7.6%      0/4  2020:-65.3% 2021:-81.1% 2022:-58.7% 2023:-51.4%
      H3 xs-rev L=168h H=24h k=3 perp  -1.81 -66.4%  -99.0%   236.78     -0.66     29.5%        1.3%      0/4  2020:-66.7% 2021:-83.5% 2022:-54.6% 2023:-49.3%
 H3 xs-mom L=168h H=24h k=3 spot_perp   0.72  27.9%  -49.4%   236.88      0.66     34.8%        6.3%      3/4    2020:+62.8% 2021:+75.0% 2022:+1.0% 2023:-7.0%
      H3 xs-mom L=168h H=24h k=3 perp   0.68  24.9%  -46.0%   236.78      0.66     29.5%       -1.3%      3/4    2020:+58.2% 2021:+49.1% 2022:+7.0% 2023:-3.4%
 H3 xs-rev L=168h H=24h k=5 spot_perp  -1.94 -53.7%  -96.0%   167.65     -0.51     25.7%        6.2%      0/4  2020:-32.4% 2021:-71.7% 2022:-54.1% 2023:-48.0%
      H3 xs-rev L=168h H=24h k=5 perp  -1.97 -54.3%  -96.1%   167.60     -0.51     21.3%        1.4%      0/4  2020:-32.3% 2021:-75.6% 2022:-51.0% 2023:-46.2%
 H3 xs-mom L=168h H=24h k=5 spot_perp   0.87  28.5%  -27.3%   167.66      0.52     25.2%        4.9%      4/4   2020:+22.7% 2021:+99.5% 2022:+11.4% 2023:+0.1%
      H3 xs-mom L=168h H=24h k=5 perp   0.80  25.2%  -29.9%   167.60      0.51     21.3%       -1.4%      4/4   2020:+21.5% 2021:+66.9% 2022:+17.5% 2023:+3.1%
H3 xs-rev L=168h H=168h k=3 spot_perp  -0.59 -31.2%  -83.9%    83.61     -0.22     12.9%        8.5%      0/4   2020:-11.5% 2021:-52.7% 2022:-44.5% 2023:-3.7%
     H3 xs-rev L=168h H=168h k=3 perp  -0.70 -34.6%  -86.5%    83.75     -0.22     10.8%        1.6%      0/4   2020:-16.8% 2021:-61.2% 2022:-41.1% 2023:-3.9%
H3 xs-mom L=168h H=168h k=3 spot_perp   0.38   7.5%  -54.7%    83.58      0.23     12.8%        6.9%      2/4   2020:-5.2% 2021:+41.0% 2022:+27.9% 2023:-21.9%
     H3 xs-mom L=168h H=168h k=3 perp   0.22   0.0%  -55.2%    83.75      0.22     10.8%       -1.6%      2/4  2020:-11.8% 2021:+13.3% 2022:+28.2% 2023:-21.9%
H3 xs-rev L=168h H=168h k=5 spot_perp  -0.69 -24.7%  -78.9%    62.48     -0.20      9.5%        6.9%      1/4  2020:+16.6% 2021:-43.5% 2022:-34.5% 2023:-25.7%
     H3 xs-rev L=168h H=168h k=5 perp  -0.81 -27.5%  -81.9%    62.56     -0.20      8.0%        1.7%      1/4  2020:+17.1% 2021:-53.6% 2022:-31.2% 2023:-26.2%
H3 xs-mom L=168h H=168h k=5 spot_perp   0.51  12.1%  -38.1%    62.44      0.21      9.5%        5.2%      3/4   2020:-21.0% 2021:+63.1% 2022:+16.2% 2023:+5.6%
     H3 xs-mom L=168h H=168h k=5 perp   0.32   5.5%  -39.3%    62.56      0.20      8.0%       -1.7%      3/4   2020:-22.4% 2021:+30.9% 2022:+15.9% 2023:+5.3%
H3 xs-rev L=720h H=168h k=3 spot_perp  -0.87 -52.9%  -96.1%    42.62     -0.56      6.3%        8.7%      0/4  2020:-44.0% 2021:-82.1% 2022:-14.2% 2023:-42.6%
     H3 xs-rev L=720h H=168h k=3 perp  -0.96 -55.6%  -96.9%    42.68     -0.56      5.2%        1.8%      0/4   2020:-47.4% 2021:-85.5% 2022:-9.8% 2023:-43.5%
H3 xs-mom L=720h H=168h k=3 spot_perp   0.93  47.4%  -52.5%    42.59      0.56      6.2%        6.8%      3/4 2020:+55.9% 2021:+143.3% 2022:-12.2% 2023:+41.7%
     H3 xs-mom L=720h H=168h k=3 perp   0.79  35.9%  -55.2%    42.68      0.56      5.2%       -1.8%      3/4  2020:+48.6% 2021:+87.5% 2022:-11.7% 2023:+38.9%
H3 xs-rev L=720h H=168h k=5 spot_perp  -0.95 -41.8%  -90.1%    29.57     -0.48      4.5%        8.8%      0/4  2020:-26.1% 2021:-66.9% 2022:-13.2% 2023:-46.1%
     H3 xs-rev L=720h H=168h k=5 perp  -1.06 -44.7%  -91.9%    29.60     -0.48      3.7%        3.0%      0/4   2020:-26.8% 2021:-73.3% 2022:-9.9% 2023:-47.0%
H3 xs-mom L=720h H=168h k=5 spot_perp   1.08  47.6%  -44.0%    29.55      0.48      4.4%        5.8%      3/4  2020:+33.7% 2021:+140.4% 2022:-6.4% 2023:+58.1%
     H3 xs-mom L=720h H=168h k=5 perp   0.90  35.9%  -44.4%    29.60      0.48      3.7%       -3.0%      3/4   2020:+30.2% 2021:+78.9% 2022:-5.5% 2023:+54.9%

== H4 previsibilidade bruta BTC(t) -> alt(t+1), em bps por sinal (descoberta) ==
moeda  corr_prox  corr_rel  n>0.5%  bps>0.5%  rel_bps>0.5%  n>1.0%  bps>1.0%  rel_bps>1.0%  n>2.0%  bps>2.0%  rel_bps>2.0%
  ADA     -0.038    -0.035    9240    -5.938        -5.084    3437    -7.536        -5.994     798   -25.717       -14.801
 ATOM     -0.024    -0.017    9209    -5.359        -4.568    3432    -3.328        -1.849     798   -12.855        -1.939
 AVAX     -0.031    -0.037    7854    -5.318        -5.669    2945    -7.206        -7.692     652   -14.767       -10.533
  BCH     -0.009     0.005    9407    -2.767        -1.932    3489     0.193         1.647     805    -2.258         8.287
  BNB     -0.022    -0.011    9202    -3.306        -2.525    3430    -1.930        -0.486     797    -4.975         5.791
  BTC     -0.019       NaN    9407    -0.835         0.000    3489    -1.454         0.000     805   -10.545         0.000
 DOGE     -0.026    -0.027    8169    -2.488        -2.529    3030    -2.262        -2.200     665   -13.871        -9.080
  DOT     -0.029    -0.035    7991    -4.259        -4.550    2984    -3.957        -4.219     657   -14.584        -9.556
  ETC     -0.033    -0.029    9306    -6.101        -5.238    3450    -2.949        -1.425     801    -7.718         3.114
  ETH     -0.021    -0.010    9407    -1.193        -0.358    3489     0.006         1.460     805   -11.281        -0.736
  FIL     -0.019    -0.021    7767    -3.628        -4.125    2909    -4.764        -5.270     646    -3.112         1.454
 LINK     -0.031    -0.027    9301    -6.480        -5.624    3450    -5.094        -3.569     801   -14.128        -3.296
  LTC     -0.030    -0.026    9319    -5.180        -4.517    3451    -3.413        -2.040     798    -9.438         1.474
 NEAR     -0.027    -0.031    7770    -5.218        -5.712    2910    -5.269        -5.755     647   -11.640        -6.989
  SOL     -0.025    -0.029    7842    -2.306        -2.837    2935    -2.835        -3.414     648   -19.072       -14.460
  TRX     -0.018    -0.005    9275    -3.007        -2.319    3437    -0.707         0.749     797    -1.804         9.369
  UNI     -0.005    -0.005    7864    -1.720        -2.056    2949     3.389         2.901     652     0.149         4.383
  XLM     -0.039    -0.034    9246    -5.853        -5.168    3430    -5.294        -3.823     796   -14.689        -3.419
  XRP     -0.027    -0.019    9343    -4.550        -3.871    3465    -4.536        -3.155     800   -16.631        -5.718

== H4 líder-seguidor, cesta de 8 alts x BTC, tudo perp (descoberta) ==
                  variante sharpe   cagr   maxdd giro_ano bruto_ano custo_ano funding_ano anos_pos                                         por_ano
H4 thr=0.5% hold=1h dir=+1 -18.89 -98.3% -100.0%  3667.69     -0.35    366.8%       -0.1%      0/4 2020:-98.1% 2021:-99.8% 2022:-97.9% 2023:-87.4%
H4 thr=0.5% hold=1h dir=-1 -17.05 -96.5% -100.0%  3667.69      0.35    366.8%        0.1%      0/4 2020:-95.1% 2021:-99.2% 2022:-97.2% 2023:-86.8%
H4 thr=0.5% hold=4h dir=+1 -13.44 -96.5% -100.0%  2794.64     -0.51    279.5%       -0.3%      0/4 2020:-96.9% 2021:-99.5% 2022:-94.6% 2023:-82.8%
H4 thr=0.5% hold=4h dir=-1 -10.23 -90.1% -100.0%  2794.64      0.51    279.5%        0.3%      0/4 2020:-86.0% 2021:-95.3% 2022:-93.4% 2023:-77.4%
H4 thr=1.0% hold=1h dir=+1 -10.12 -79.0%  -99.8%  1476.61     -0.07    147.7%       -0.0%      0/4 2020:-75.2% 2021:-93.7% 2022:-77.0% 2023:-45.8%
H4 thr=1.0% hold=1h dir=-1  -9.43 -75.9%  -99.7%  1476.61      0.07    147.7%        0.0%      0/4 2020:-72.1% 2021:-91.4% 2022:-74.6% 2023:-45.1%
H4 thr=1.0% hold=4h dir=+1  -6.98 -74.4%  -99.6%  1201.99     -0.14    120.2%       -0.1%      0/4 2020:-69.1% 2021:-91.1% 2022:-72.2% 2023:-44.1%
H4 thr=1.0% hold=4h dir=-1  -5.65 -66.1%  -98.7%  1201.99      0.14    120.2%        0.1%      0/4 2020:-64.5% 2021:-82.3% 2022:-65.2% 2023:-39.8%
H4 thr=2.0% hold=1h dir=+1  -4.88 -32.4%  -79.1%   369.89     -0.02     37.0%       -0.0%      0/4 2020:-27.2% 2021:-52.7% 2022:-32.6% 2023:-10.2%
H4 thr=2.0% hold=1h dir=-1  -4.33 -29.9%  -75.9%   369.89      0.02     37.0%        0.0%      0/4 2020:-29.2% 2021:-46.9% 2022:-27.5% 2023:-11.5%
H4 thr=2.0% hold=4h dir=+1  -2.46 -26.8%  -71.4%   319.40      0.01     31.9%        0.1%      0/4 2020:-22.8% 2021:-40.8% 2022:-25.4% 2023:-16.0%
H4 thr=2.0% hold=4h dir=-1  -2.53 -29.1%  -75.5%   319.40     -0.01     31.9%       -0.1%      0/4  2020:-28.2% 2021:-47.7% 2022:-30.0% 2023:-3.7%

== Referências (validação) ==
             variante sharpe  cagr  maxdd                 por_ano
BTC comprar e segurar   1.00 43.9% -32.0% 2024:+121.3% 2025:-6.3%
                caixa   0.00  0.0%   0.0%                        

== VALIDAÇÃO H2 ==
                              variante trades   pf   win sharpe  cagr  maxdd giro_ano bruto_ano custo_ano funding_ano expos anos_pos                                         por_ano
  [1] H2 trend 336/168, 8 pares [desc]    635 1.87 41.3%   1.79 39.0% -17.5%    40.54      0.37      5.1%        4.4%  0.68      4/4 2020:+56.5% 2021:+54.2% 2022:+13.8% 2023:+36.2%
 [1] H2 trend 336/168, 8 pares [VALID]    393 1.02 33.1%  -0.19 -3.5% -20.2%    48.98      0.01      6.1%        3.1%  0.73      1/2                           2024:+2.6% 2025:-9.3%
 [2] H2 trend 336/168, 16 pares [desc]   1314 1.43 37.2%   1.31 20.8% -17.8%    42.00      0.22      5.3%        4.5%  0.66      4/4  2020:+31.8% 2021:+33.9% 2022:+5.8% 2023:+14.3%
[2] H2 trend 336/168, 16 pares [VALID]    786 0.90 31.9%  -0.68 -7.3% -18.4%    48.91     -0.04      6.1%        2.6%  0.72      0/2                          2024:-10.4% 2025:-4.1%

== VALIDAÇÃO H3 (controle: momento cross-sectional) ==
                            variante sharpe  cagr  maxdd giro_ano bruto_ano custo_ano funding_ano anos_pos                                         por_ano
 [3] xs-mom L=720h H=168h k=5 [desc]   1.08 47.6% -44.0%    29.55      0.48      4.4%        5.8%      3/4 2020:+33.7% 2021:+140.4% 2022:-6.4% 2023:+58.1%
[3] xs-mom L=720h H=168h k=5 [VALID]   0.05 -3.9% -42.5%    36.99      0.04      5.4%        3.4%      1/2                          2024:+4.0% 2025:-11.3%

== H2 [2] por par (validação) ==
variante trades   pf   win sharpe   cagr  maxdd giro_ano bruto_ano custo_ano funding_ano expos anos_pos                 por_ano
 ETH/BTC     48 1.34 39.6%   0.51   7.9% -12.6%    47.81      0.12      6.0%        3.2%  0.74      1/2  2024:-7.5% 2025:+25.9%
 LTC/BTC     59 0.25 15.3%  -1.91 -42.9% -71.0%    58.59     -0.50      7.3%        3.7%  0.77      0/2 2024:-36.6% 2025:-48.6%
 BNB/BTC     46 0.81 26.1%  -0.44 -10.0% -27.4%    45.96     -0.05      5.7%        1.4%  0.70      0/2  2024:-18.9% 2025:-0.2%
 XRP/BTC     48 1.62 31.2%   0.62  17.5% -46.6%    48.37      0.36      6.1%        3.5%  0.73      1/2 2024:+98.4% 2025:-30.4%
 ADA/BTC     48 1.31 37.5%   0.39   7.8% -33.9%    47.92      0.21      6.0%        3.4%  0.74      1/2 2024:+36.2% 2025:-14.7%
LINK/BTC     44 0.98 36.4%   0.06  -2.8% -44.3%    43.69      0.02      5.5%        3.4%  0.74      0/2   2024:-2.1% 2025:-3.5%
 SOL/BTC     51 0.78 35.3%  -0.86 -21.0% -45.7%    50.80     -0.18      6.3%        2.7%  0.71      0/2 2024:-29.3% 2025:-11.8%
 SOL/ETH     49 1.43 46.9%   0.29   4.3% -38.7%    48.72      0.10      6.1%        3.2%  0.71      1/2 2024:-10.5% 2025:+21.6%
 BCH/BTC     55 0.45 23.6%  -1.34 -33.5% -57.8%    54.96     -0.33      6.9%        0.8%  0.65      0/2  2024:-52.9% 2025:-6.1%
 BCH/LTC     45 0.82 26.7%  -0.31 -12.9% -44.0%    44.44     -0.07      5.6%        1.4%  0.63      1/2 2024:-33.8% 2025:+14.7%
 ETC/ETH     47 0.82 25.5%  -0.31 -11.4% -34.0%    46.72     -0.06      5.8%        3.5%  0.75      0/2  2024:-8.3% 2025:-14.4%
 XLM/XRP     53 0.87 28.3%  -0.12  -9.9% -40.1%    53.32     -0.02      6.7%        2.1%  0.67      0/2  2024:-12.3% 2025:-7.4%
ATOM/DOT     53 0.29 18.9%  -1.84 -31.7% -55.2%    51.63     -0.31      6.4%        1.0%  0.73      0/2 2024:-47.2% 2025:-11.7%
AVAX/SOL     44 0.93 38.6%  -0.17  -8.0% -32.4%    44.16     -0.02      5.5%        2.2%  0.69      0/2   2024:-7.5% 2025:-8.5%
NEAR/SOL     46 1.11 45.7%   0.24   2.3% -37.8%    45.65      0.09      5.7%        2.6%  0.71      1/2   2024:-4.7% 2025:+9.8%
UNI/LINK     50 1.08 42.0%   0.10  -4.4% -57.0%    49.81      0.05      6.2%        3.7%  0.76      1/2 2024:-21.1% 2025:+15.8%
```
