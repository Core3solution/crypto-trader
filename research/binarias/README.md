# Estudo de opções binárias (2026-12-19)

Pergunta: algum sinal simples acerta a direção de BTC/ETH/SOL acima do empate de uma binária (55,6% com payout de 80%)?

Dados: candles de 1 min da Binance (data-api.binance.vision), 2024-01-01 a 2026-12-19. Não ficam no Git; baixe com:

    python fetch.py ETHUSDT 2024-01-01 2026-12-19 ETHUSDT.npy

Scripts (rodar nesta pasta, com os .npy ao lado):
- `binarias.py`: varredura de 264 variantes (momentum, sequência de cor, RSI, Bollinger; vencimentos 1/5/15/60 min). Saída em `binarias_resultados.csv`.
- `robust.py`: Bollinger 3 e RSI 20/80 com entrada 1 min atrasada e sem apostas sobrepostas.
- `spot.py`: o mesmo sinal no mercado à vista (retorno médio em pontos-base) e acerto por trimestre.
- `noise.py`: efeito de ruído e de viés de cotação da corretora no acerto.

Resultado: reversão após RSI(14) de 1 min < 20 ou > 80, vencimento 15 min, acerta 56-59% em ETH em 2024, 2025 e 2026,
mas o ganho médio no à vista é ~0,5 bp (taxa ~20 bp) e um viés de 2 bp na cotação derruba o acerto abaixo do empate.
Binárias são irregulares no Brasil (CVM). Conclusão: não operar; no máximo acompanhar em papel.

## Acompanhamento em papel (desde 2026-12-20 04:00 UTC)

Gustavo aprovou acompanhar o sinal de ETH sem conta e sem dinheiro, simulando o payout de 80% da IQ Option.
Código congelado em `trader_core/binarias_papel.py` (testes em `tests/test_binarias_papel.py`). Rodada diária:

    python -m trader_core.binarias_papel --out /mnt/project-files/crypto-trader/paper/binarias

Leitura: 300 apostas (~2,5 meses) para a primeira avaliação e 1.000 para a decisão. Passa só se o limite inferior
do intervalo de 95% ficar acima de 55,6%. Conferência: rodando o mesmo código em 2025 dá 58,0% em 1.456 apostas.
