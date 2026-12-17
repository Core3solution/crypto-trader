# Protocolo da pesquisa de estratégias (17/12/2026)

Objetivo: achar uma estratégia com vantagem real, depois de custos, para uma conta de R$ 500
(~87,6 USDT, ordem mínima 5 USDT), só em simulação. Achar "nada funciona" é um resultado válido
e deve ser relatado com a mesma honestidade.

## Dados (data/research/, via research/common.py)
- Spot 1h desde 2019: 23 moedas contra USDT + pares ETHBTC, SOLBTC, BNBBTC, XRPBTC, LTCBTC, ADABTC, LINKBTC, SOLETH.
- Spot 15m: BTCUSDT, ETHUSDT, SOLUSDT.
- Futuros perpétuos 1h (`perp_1h`) e funding a cada 8h (`funding`) de 19 moedas, desde 2020.
- Os arquivos terminam em 31/12/2025. **2026 está trancado**: não baixe, não leia
  /home/user/research-data, não chame API de dados. Só o coordenador roda 2026, uma vez.
- Viés de sobrevivência: a lista é de moedas grandes de hoje e de 2021 (EOS, MATIC, FIL, DOT, ATOM
  entram como "perdedoras"). Considere isso ao interpretar.

## Janelas
- Descoberta: 2020-01-01 a 2023-12-31 (aqui pode explorar).
- Validação: 2024-01-01 a 2025-12-31. Olhe o mínimo de vezes possível: escolha parâmetros na
  descoberta e só então rode a validação. Conte e relate quantas variantes viram a validação.

## Regras de simulação
- Sinal só com barra FECHADA; execução na ABERTURA da barra seguinte. Nenhum indicador olha o futuro.
- Custos por lado (common.side_cost): spot 0,10% + slippage 0,05% (0,5% em DOGE/SHIB/PEPE);
  perpétuo 0,05% + slippage 0,05%. Funding real nos perpétuos (short recebe quando a taxa é positiva).
- Sem alavancagem acima de 1x. Stop e alvo na mesma barra = conta como stop.
- Teste de sanidade obrigatório: atrase o sinal em +1 barra e confira que o resultado não desaba
  nem melhora de forma absurda; embaralhe os sinais (mesma frequência, datas aleatórias) e compare.

## Critério para indicar candidata
Na validação (e também positiva na descoberta): >= 30 trades (ou >= 24 meses para carteiras),
profit factor >= 1,3 ou Sharpe >= 1,0, drawdown máximo < 15% do capital no tamanho proposto,
resultado positivo em pelo menos 2/3 dos anos, e vizinhança de parâmetros estável (mudar cada
parâmetro em +-25% não inverte o sinal do resultado). Compare sempre com comprar e segurar BTC e com caixa.

## Entrega de cada frente
Pasta research/<frente>/ com os scripts (reprodutíveis: `python research/<frente>/run.py`) e
RELATORIO.md em português com: hipótese e por que deveria existir vantagem; tabela de TODAS as
variantes testadas (descoberta e validação lado a lado); testes de sanidade; resultado por ano;
no máximo 2 candidatas com regras e parâmetros fixos, escritos de forma que outra pessoa
reimplemente sem ambiguidade; e limitações. Não edite nada fora da sua pasta, não use git.
