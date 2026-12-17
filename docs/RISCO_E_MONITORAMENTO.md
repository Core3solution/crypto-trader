# Limites de risco, acompanhamento e regras de ajuste

Capital de teste: **R$ 500**. Na Binance Demo o saldo fictício é maior, mas o
sistema opera como se só existissem R$ 500 (`config/limits.json`), para que a
simulação reflita o que aconteceria com o dinheiro real.

## 1. Limites de perda

| Limite | Valor | Em reais | Por quê |
|---|---|---|---|
| Risco por trade (BTC, ETH, SOL e outras grandes) | 1% | R$ 5 | Com 1%, são precisos ~15 stops seguidos para atingir o limite de drawdown. Dá amostra suficiente para avaliar a estratégia antes de quebrar. |
| Risco por trade (meme coins) | 0,5% | R$ 2,50 | Meme coins têm gaps: o stop pode executar bem pior que o planejado. |
| Tamanho máximo de posição | 30% (grandes) / 10% (meme) | R$ 150 / R$ 50 | Mesmo com stop curto, nenhuma posição sozinha decide o mês. |
| Reserva mínima em caixa | 40% | R$ 200 | Sempre sobra caixa; evita "all in". |
| Posições abertas ao mesmo tempo | 3 (no máximo 1 meme) | | Cripto anda junto: 3 posições em altcoins são quase uma aposta só. |
| Trades por dia | 5 | | Mais trades = mais taxas e mais chance de operar por impulso. |
| Perda diária | 3% | R$ 15 | Atingiu, para o dia. |
| Perda semanal | 6% | R$ 30 | Atingiu, para até a revisão semanal. |
| Drawdown máximo | 15% | R$ 75 | Atingiu, o sistema desliga e só volta depois da revisão completa. |
| Perdas seguidas | 3 | | Pausa de 12 horas. |
| R:R mínimo depois de taxas | 1,5 | | Com taxa de 0,1% por lado + slippage, um R:R "bonito" no gráfico pode virar menos de 1 no bolso. O cálculo já desconta. |
| Spread máximo | 0,3% | | Spread alto é custo escondido. |
| Volume 24h mínimo | US$ 5 mi (grandes) / US$ 1 mi (meme) | | Sem liquidez, não há saída no stop. |
| Alavancagem, futuros, short, saque | proibidos | | Fora do escopo do teste. A chave de API nem tem permissão de saque. |

**Consequência importante do capital pequeno:** a Binance exige ordem mínima
de ~5 USDT (cerca de R$ 27-30). Com R$ 2,50 de risco numa meme coin, o stop
precisa ficar a no máximo ~9% da entrada, senão a ordem fica abaixo do mínimo
e o sistema bloqueia. Isso é intencional: stop largo em meme coin com capital
pequeno é aposta, não trade.

Filtros obrigatórios para meme coins de DEX (simulação própria): liquidez
mínima de US$ 100 mil, par com mais de 24 h, autoridade de mint e de freeze
revogadas, top 10 carteiras com no máximo 30% da oferta.

Tudo isso está implementado e testado em `trader_core/risk.py`
(`tests/test_risk.py`).

## 2. O que vamos acompanhar

Cada trade vai para o diário (SQLite) com: estratégia, ativo, horário, preço
planejado e executado, stop, alvo, tamanho, taxas, resultado, motivo da saída,
máxima favorável (MFE) e máxima adversa (MAE), e a probabilidade que a Time
Machine previu.

**Métricas de resultado** (sempre líquidas de taxas):
- Expectativa por trade em R (quanto se ganha, em média, por unidade de risco). É a métrica principal.
- Taxa de acerto e payoff (ganho médio ÷ perda média). Uma sozinha não diz nada.
- Profit factor (lucro bruto ÷ prejuízo bruto). Meta: ≥ 1,3.
- Drawdown máximo e tempo para se recuperar dele.
- Retorno sobre os R$ 500, por semana e acumulado.

**Métricas de execução:**
- Taxas como % do lucro bruto. Se passarem de ~30%, a estratégia opera demais ou com alvos curtos demais.
- Slippage real × estimado (preço planejado × executado).
- Tempo médio em posição.

**Métricas de qualidade da análise:**
- Calibração da Time Machine: dos trades que ela disse "60% de chance de alvo", ~60% bateram? Mede se a análise é assertiva de verdade (Brier score).
- Resultado por estratégia, por ativo, por horário e por regime de mercado (BTC em alta, lateral ou queda).
- Motivos de bloqueio do risk gate: muitos bloqueios do mesmo tipo mostram sinal mal calibrado.
- Divergência entre backtest e simulação ao vivo.

Relatório automático diário (curto) e semanal (completo).

## 3. Como vamos ajustar quando não estiver dando lucro

Regras para evitar o erro mais comum, que é mexer no sistema a cada perda até
ele "se encaixar" no passado e falhar no futuro:

1. **Amostra mínima:** nenhum parâmetro muda antes de 30 trades da estratégia. Com menos que isso, o resultado é ruído.
2. **Uma mudança por vez**, registrada no Git com o motivo, e validada em backtest fora da amostra (walk-forward) antes de voltar à demo.
3. **Revisão semanal** com o relatório. Fora dela, só mexemos em bugs.
4. **Nunca** aumentar risco para recuperar perda, nem afrouxar limite porque "agora vai".

Diagnóstico pelo sintoma:

| O que os dados mostram | Provável causa | Ajuste |
|---|---|---|
| Resultado bruto positivo, líquido negativo | Taxas e slippage comem o ganho | Menos trades, alvos maiores, ordens limit (maker), só pares mais líquidos |
| Muitos stops, e depois o preço vai a favor (MAE grande, MFE grande depois) | Stop curto demais, dentro do ruído | Aumentar o múltiplo de ATR do stop (o tamanho da posição cai junto) |
| MFE alto, mas saída com pouco lucro | Alvo longe demais ou sem proteção | Saída parcial em 1R e trailing stop no restante |
| Acerto baixo e MFE baixo | Entrada ruim | Exigir confirmação (volume, fechamento do candle, filtro de tendência do BTC) |
| Funciona com BTC em alta, perde em queda | Estratégia depende do regime | Filtro de regime: estratégia só liga no regime em que funciona |
| Time Machine otimista (prevê 60%, acontece 40%) | Simulação mal calibrada | Revisar janela de dados e custos da simulação; subir a probabilidade mínima exigida |
| Slippage real muito acima do estimado | Ativo ilíquido ou ordem a mercado em movimento rápido | Reduzir tamanho, trocar para limit, ou tirar o ativo da lista |
| Meme coins com perdas grandes isoladas | Gaps e rugs | Endurecer filtros anti-rug, reduzir o risco da categoria ou desligar |

**Quando desligar uma estratégia:** depois de 100 trades com expectativa ≤ 0
líquida, ela é aposentada, não ajustada de novo. Se nenhuma estratégia passar
nos critérios, a conclusão honesta é não ir para o dinheiro real.

**Critérios para ir ao real** (os mesmos do plano): ≥ 100 trades na demo,
expectativa > 0 e profit factor ≥ 1,3 líquidos, drawdown abaixo de 15%,
resultado ao vivo coerente com o backtest e nenhuma violação dos limites.
