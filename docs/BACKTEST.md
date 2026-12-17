# Fase 1: dados e backtest

## Como rodar

```bash
python -m pip install -e ".[dev]"

# 1) baixar candles (endpoint público da Binance, sem chave)
python -m trader_core.data fetch BTCUSDT,ETHUSDT,SOLUSDT,DOGEUSDT,PEPEUSDT 1h --since 2024-01-01

# 2) rodar o backtest (relatório em reports/, fora do Git)
python -m trader_core.run_backtest --symbols BTCUSDT,ETHUSDT,SOLUSDT --interval 1h --strategy breakout
python -m trader_core.run_backtest --symbols BTCUSDT,ETHUSDT,SOLUSDT --interval 1h --strategy pullback

# teste do fluxo sem internet (dados sintéticos, NÃO avaliam estratégia)
python -m trader_core.run_backtest --synthetic
```

Opções úteis: `--split AAAA-MM-DD` (data exata de início do teste fora da amostra),
`--regime N` (só opera com o BTC fechando o dia acima da média de N dias),
`--param chave=valor` (muda um parâmetro da estratégia; uma mudança por vez),
`--strategy trend` (seguidor de tendência com saída pela mínima de N barras),
`--since/--until AAAA-MM-DD`, `--oos 0.3` (fração final usada
como teste fora da amostra), `--brl-per-usdt 5.5` (cotação para converter os
R$ 500; use a do dia).

## Módulos

| Arquivo | O que faz |
|---|---|
| `trader_core/data.py` | Baixa candles de `data-api.binance.vision` (só dados de mercado), pagina, descarta candle ainda aberto, guarda cache CSV em `data/klines/` |
| `trader_core/indicators.py` | ATR, máxima das N barras anteriores, média, RSI, volume 24h. Nada olha o futuro |
| `trader_core/strategies.py` | `breakout` (rompimento com volume, a favor da tendência) e `pullback` (sobrevenda em tendência de alta). Parâmetros padrão, sem otimização |
| `trader_core/backtest.py` | Motor barra a barra, várias moedas ao mesmo tempo, com o risk gate real |
| `trader_core/metrics.py` | Expectativa em R, acerto, payoff, profit factor, drawdown, taxas, MFE/MAE |
| `trader_core/run_backtest.py` | Divide dentro/fora da amostra e escreve o relatório + CSV dos trades |

## Regras de execução do backtest

Escolhidas para o backtest errar para o lado pessimista:

- O sinal usa só a barra já fechada; a compra é na **abertura da barra seguinte**.
- **Toda entrada passa por `risk.check_order`** com o estado da conta naquele
  momento (perda diária/semanal, drawdown, perdas seguidas, trades por dia,
  posições abertas, R:R depois de taxas, volume 24h). O tamanho é o do risk gate.
- Taxa de 0,1% por lado e slippage de 0,05% (grandes) / 0,5% (meme) em toda compra e venda.
- Abertura abaixo do stop sai na abertura (gap, perde mais de 1R). Barra que toca
  stop e alvo conta como stop.
- Ao bater o drawdown de 15%, o sistema para até o fim do período, como no real.
- Spread histórico não existe nos candles: usa 0,02% fixo (ajustável).

## Limites conhecidos

- Candles de 1h não mostram a ordem dos preços dentro da barra; por isso a regra
  "stop primeiro". Em timeframe menor o resultado fica mais preciso.
- Liquidez do livro de ofertas não é simulada: ordens de R$ 50-150 são pequenas
  para BTC/ETH/SOL, mas podem escorregar mais em meme coins pequenas.
- Meme coins de DEX não estão aqui (só pares da Binance). O paper trading de DEX
  e o copy trade entram nas fases 3 e 4.
- Backtest bom não garante resultado. Critério para seguir: fora da amostra, com
  ≥ 30 trades, expectativa > 0, profit factor ≥ 1,3 e drawdown < 15%.

## Protocolo de iteração (para não ajustar ao passado)

- Desenvolvimento: `--since 2024-01-01 --until 2026-08-01 --split 2025-08-01`
  (treino jan/2024 a jul/2025, validação ago/2025 a jul/2026).
- Período final separado: ago/2026 em diante. Rodar **uma vez**, só com a versão
  escolhida na validação: `--since 2024-01-01 --split 2026-08-01`.
- O filtro de regime usa o BTC desde 2023 para aquecer a média:
  `python -m trader_core.data fetch BTCUSDT 4h --since 2023-01-01`.

## Simulação em papel (desde 17/12/2026)

`python -m trader_core.paper --brl-per-usdt <cotação>` roda a candidata congelada
(rompimento diário, compra com BTC acima da média de 50 dias e vende abaixo, 12 moedas)
a partir de 17/12/2026 e escreve `journal/paper/ULTIMO.md`. Não envia ordens. Rodar
depois de 00:00 UTC. Mudar qualquer parâmetro reinicia a contagem dos 30 trades.
