# Rodada 2 (23/12/2026): padrões por mercado para apoiar o agente da Binance

Pedido do Gustavo: estudar padrões a fundo, por mercados específicos, cruzando estatísticas e
probabilidades de análises diferentes, e organizar o resultado para apoiar o agente (Binance Spot
Demo, só simulação, só comprado: futuros não estão disponíveis para residentes no Brasil).
Valem todas as regras de `research/PROTOCOLO.md`. O que muda:

## Objetivo
Não é "achar a estratégia vencedora" (a rodada de 17/12 testou ~5.100 variantes e nada sobreviveu).
É medir, com honestidade, QUANTO cada padrão muda a probabilidade e o retorno esperado em cada tipo
de mercado, e dizer onde não muda nada. Resultado nulo é resultado e deve ser relatado igual.

## Dados (data/r2/, sem nada de 2026)
- `daily/SYMBOL.csv`: candles diários de todos os pares contra USDT que já existiram na Binance,
  inclusive moedas retiradas da corretora (sem viés de sobrevivência), de 2017 a 31/12/2025.
  Colunas: ts, open, high, low, close, volume, quote_volume, trades, taker_buy_quote.
  Atenção: há arquivos de tokens que não são moedas (ações tokenizadas, sufixos estranhos); filtre
  por histórico mínimo (>= 120 dias) e volume.
- `flow/SYMBOL_1h.csv`: candles de 1h de 23 moedas com as mesmas colunas (taker_buy_quote = volume
  financeiro comprador agressor). `flow/SYMBOL_metrics.csv`: futuros, a cada 5 min desde ~2020-09/2021:
  sum_open_interest, sum_open_interest_value, count_toptrader_long_short_ratio,
  sum_toptrader_long_short_ratio, count_long_short_ratio, sum_taker_long_short_vol_ratio (10 moedas).
- Os dados antigos de `data/research/` (research/common.py) continuam disponíveis.

## Tipos de mercado (classificação SEM olhar o futuro)
Em cada data, ordene as moedas negociadas pela mediana do quote_volume dos 30 dias anteriores:
- grandes: 10 primeiras; médias: 11ª a 50ª; pequenas: as demais com mediana >= 1 milhão de USDT/dia;
  abaixo disso: fora (iliquidez).
- memes: rótulo à parte (lista fixa: DOGE, SHIB, PEPE, FLOKI, BONK, WIF, BOME, MEME, 1000SATS, PEOPLE,
  TURBO, NEIRO, DOGS, PNUT, 1000CAT, 1MBABYDOGE, BABYDOGE, MOG, BRETT, POPCAT, TRUMP, PENGU, FARTCOIN,
  ACT, GOAT, MOODENG, SPX, ELON, LUNC), reportado como quarto grupo, além do grupo por volume.
- Custo por lado (taxa 0,10% + slippage): grandes 0,15%; médias 0,25%; pequenas e memes 0,60%.
- Regime do BTC: fechamento diário do BTC acima/abaixo da média de 50 dias (o que o agente usa) e de 200.

## Janelas e estatística
- Descoberta 2020-01-01 a 2023-12-31; validação 2024-01-01 a 2025-12-31; 2026 trancado.
- Sinal na barra fechada, entrada na abertura seguinte.
- Sempre compare com a BASE do mesmo grupo, regime e período (retorno de uma data qualquer): o que
  importa é o excesso sobre a base, não o retorno bruto. Em mercado de alta tudo sobe.
- Sinais de moedas diferentes no mesmo dia são correlacionados: calcule o erro-padrão agrupando por
  dia (média diária dos sinais, depois t sobre os dias) e reporte também o número de dias distintos.
- Dê intervalo de confiança (Wilson para probabilidade, bootstrap por dia ou t agrupado para retorno).
- Com muitas células, controle descobertas falsas (Benjamini-Hochberg a 10%) e diga quantas células
  foram testadas. Um efeito só "vale" se tem o mesmo sinal na descoberta e na validação.

## Entrega de cada frente
Pasta research/<frente>/ com `run.py` reprodutível (poucos minutos), `RELATORIO.md` em português e
um CSV `out/tabela.csv` com uma linha por célula medida (colunas claras). Não edite nada fora da
sua pasta, não use git, não acesse a rede, não leia /home/user/research-data.
