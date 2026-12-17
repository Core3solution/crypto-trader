# Busca de estratégia lucrativa: resultado das 5 frentes (17/12/2026)

Protocolo em `research/PROTOCOLO.md`. Histórico da Binance desde 2019 (spot de 23 moedas, 8 pares
cruzados, perpétuos e funding de 19 moedas). Ideias criadas em 2020-2023 (descoberta), julgadas em
2024-2025 (validação), custos sempre incluídos. **2026 não foi tocado**: nenhuma frente produziu
candidata, então a rodada única de confirmação não foi gasta.

## Veredito por frente

| Frente | Variantes na descoberta | Viram a validação | Melhor na descoberta | A mesma na validação | Veredito |
|---|---|---|---|---|---|
| Reversão à média comprada (`reversao/`) | 804 | 4 | Queda extrema em 4h: PF 2,24, +190% | -13%, perdeu em 2025 | Reprovada |
| Rotação por força relativa e tendência de carteira (`rotacao/`) | 1.500 | 7 | Rotação K=5 com filtro do BTC: Sharpe 1,87 | Sharpe 0,12, -9% a.a. | Reprovada |
| Carry de funding neutro (`carry/`) | 156 | 2 | 10,6 a 11,9% a.a. em dólar | 5,3% a.a. (2025: 2,3 a 2,9%) | Funciona, mas rende igual a caixa |
| Sazonalidade e rompimento de abertura, ORB (`intradia/`) | ~2.600 | 5 | ORB Ásia 60 min: PF 1,36 | PF 0,87 | Reprovada |
| Pares e valor relativo (`pares/`) | 97 | 3 | Tendência do spread: Sharpe 1,79 | Sharpe -0,19 | Reprovada |

Referência: comprar e segurar BTC fez Sharpe 1,0 nas duas janelas (+121% em 2024, -6% em 2025),
com quedas de 77% e 32% no caminho.

## O que aprendemos

1. **Padrão de preço público não sustenta lucro depois de custos nesta escala.** Em ~5.100 variantes,
   tudo que brilhou em 2020-2023 sumiu em 2024-2025, inclusive o que passou em todos os testes de
   sanidade (atraso de sinal, embaralhamento, vizinhança de parâmetros). O ganho antigo era, em
   grande parte, a alta geral das altcoins de 2020-2021.
2. **O ORB original do day-trader-skill não se transfere para cripto**: perde nos seis anos, porque
   a faixa de 15 minutos (0,2 a 0,5% do preço) é do tamanho do custo de ida e volta (0,3%).
3. **Custos decidem.** Qualquer ideia com giro alto morre: reversão de 4h entre moedas tem +15% a.a.
   bruto contra 514% a.a. de custos.
4. **O filtro de regime (BTC acima da média) protege, mas não cria lucro**; em 2025 nem protegeu.
5. **O carry de funding é a única renda real e estável** (todos os anos positivos, drawdown < 1,5%),
   mas hoje paga 2 a 5% a.a. em dólar: R$ 10 a R$ 30 por ano em R$ 500, menos que o CDI, com risco
   de liquidação do short se o preço dispara. Não vale a complexidade nesse capital.
6. **A mais próxima de passar**: tendência comprada com alvo de volatilidade em 21 moedas
   (validação: Sharpe 0,90, +10% a.a., drawdown 11%). Falha o critério por pouco, perde do BTC e
   não cabe na conta (posições de ~0,8 USDT contra ordem mínima de 5 USDT).

## O que sobra como caminho

- **Rompimento com troca de regime (compra na alta, vende na queda)**, da outra frente de trabalho
  (PR 1): única candidata positiva em treino, validação e período final, mas com amostra pequena
  (25 a 42 trades por janela) e lucro final concentrado nos shorts. Precisa de teste ao vivo em
  simulação, não de mais ajuste no passado.
- **Copy trade de carteiras na blockchain (fomo.family)**: é uma vantagem de informação, não de
  padrão de preço, e por isso não é refutada por esta pesquisa. Não dá para fazer backtest honesto
  com os dados que temos; o teste é o modo sombra de 2 semanas já planejado.
- **Critério daqui em diante**: o único período realmente limpo é o futuro. Toda candidata vai para
  simulação ao vivo até 30 trades antes de qualquer conversa sobre dinheiro real.

## Como reproduzir

```bash
python research/fetch_data.py spot /caminho/dados && python research/fetch_data.py futures /caminho/dados
# copie para data/research/ só o que é anterior a 2026-01-01
python research/<frente>/run.py     # 1 a 3 minutos cada
```
