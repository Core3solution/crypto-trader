# Máquina do Tempo como filtro das binárias de ETH: protocolo (fixado em 2026-12-20, antes de rodar)

Pergunta: filtrar as regras já aprovadas com a Máquina do Tempo (porte do trader-timemachine em
`trader_core/maquina_tempo.py`) aumenta o acerto fora da amostra? Payout 85%, empate 54,05%.

## Regras base (sempre CONTRA o movimento, entrada no fechamento do candle seguinte, produto Binária da IQ)
- R1 `rompe240`: ETHUSDT 1m, fechamento acima da maior máxima dos 240 candles anteriores (primeiro candle na condição) -> PUT; espelho -> CALL.
- R2 `z15`: ETHUSDT 1m, |retorno de 15 min| / (desvio 1m dos 60 min anteriores x raiz 15) > 2,5 -> aposta contra.
- Vencimento: próxima marca de 15 min com >= 5 min de folga. Apostas sem sobreposição dentro da mesma regra. Empate fora.

## Filtros (14 variantes no total = 7 filtros x 2 regras; nenhum outro)
- MC50: Monte Carlo (10.000 sessões, seed 19, pool 60 dias, janela +-2 min) dá chance de ganho >= 50%.
- MC52: idem, >= 52%.
- H60: acerto da própria regra nas apostas vencidas dos últimos 60 dias >= 54,05%.
- H60x56: idem >= 56%.
- H30: últimos 30 dias >= 54,05%.
- H60dir: últimos 60 dias, só apostas da mesma direção (CALL ou PUT), >= 54,05%.
- MC50+H60: os dois juntos.
O histórico é calculado sobre as apostas da regra SEM filtro (o que ela teria feito), contando só apostas já vencidas no momento do sinal.

## Janelas
- Descoberta 2023-01-01 a 2024-12-31: escolher no máximo 2 finalistas (filtro com n >= 300 e ganho >= 1 pp sobre a regra sem filtro).
- Validação 2025-01-01 a 2026-06-30: finalista passa se ganho >= 1 pp sobre a base no mesmo período, Wilson inferior > 54,05% e ganho em pelo menos 2 de 3 semestres.
- Holdout TRANCADO 2026-07-01 a 2026-12-19: aberto uma única vez, só para quem passar na validação.
  Aviso honesto: as regras base já foram vistas em 2026 (estudos anteriores); o que o holdout testa é o efeito do FILTRO, que nunca foi olhado ali.
- Também relatado: acerto exigindo movimento a favor > 2 bp (risco de cotação da IQ diferente da Binance).

## Registro da descoberta (2026-12-20, antes de rodar a validação)
Resultado da descoberta em `resultado_desc.csv`. Monte Carlo puro (MC50, MC52, MC50+H60) piorou as duas regras.
Finalistas escolhidas (uma por regra, o maior ganho com o parâmetro mais simples):
- R1_rompe240 + H60 (56,71% -> 57,78%, +1,07 pp, 10,5 apostas/dia). H60x56 dava +1,13 pp mas corta 16% das apostas a mais.
- R2_z15 + H30 (57,05% -> 58,06%, +1,01 pp, 5,6 apostas/dia).
Só essas duas vão para a validação.

## Validação (2026-12-20)
As duas finalistas falharam (ganho exigido >= 1 pp): R1+H60 57,21% vs base 57,18% (+0,03 pp); R2+H30 57,38% vs 57,34% (+0,04 pp).
Holdout NÃO aberto: nada passou. 2026-07..2026-12-19 continua intocado para este filtro.
