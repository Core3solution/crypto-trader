# Rodada 2 (23/12/2026): padrões por mercado para apoiar o agente

Protocolo: `research/PROTOCOLO_R2.md`. Dados públicos da Binance: 567 pares contra USDT em diário
(138 já retirados da corretora, sem viés de sobrevivência), 1h com volume comprador agressor de 23
moedas e posicionamento dos futuros de 10 moedas. Descoberta 2020-2023, validação 2024-2025.
**2026 continua trancado.** Planejado e conferido pelo orquestrador (Fable); executado por três
agentes Sonnet.

| Frente | Pasta | Células medidas | Resultado |
|---|---|---|---|
| Catálogo de padrões por mercado | `padroes/` | 984 + 552 de cruzamento | Nenhum padrão de compra robusto; 2 células frágeis em grandes; 16 situações a evitar |
| Estrutura de cada mercado | `estrutura/` | 3.000 pares stop x alvo + calibrações | Risco é estável e calibrável; nenhum par stop/alvo dá lucro sozinho |
| Fluxo e posicionamento | `fluxo/` | 736 | Efeitos reais e pequenos em 4h e 24h; servem como filtro de "não compre", não como sinal |

Conferência independente do orquestrador (script próprio, limiares diferentes) do achado principal
de fluxo, excesso em 24h: preço e open interest sobem -0,40 (t -2,4) / -0,52 (t -3,1); preço e open
interest caem +0,82 (t 4,8) / +0,56 (t 2,9). Mesmo sinal e tamanho que a frente relatou.

O que vai para o agente está em `base_agente/PADROES_POR_MERCADO.md` (formato .md que o comando
`estudar` já lê pelo ESTUDOS_DIR).

## Leitura
1. A rodada confirma a de 17/12 por outro caminho: padrões de gráfico não criam vantagem de compra
   depois de custos, em nenhum tipo de moeda, mesmo sem viés de sobrevivência.
2. O que os dados dão de útil é defensivo: quando não comprar, que stop não é ruído, qual a faixa
   esperada e em quais mercados o custo inviabiliza a operação.
3. Moedas médias, pequenas e memes têm retorno mediano de -50% em um ano (2024-2025) e 13 a 15% de
   chance de sumir ou cair 90%. O agente deve ficar em moedas grandes enquanto não houver sinal próprio.
4. A única hipótese de compra que vale acompanhar em simulação é a capitulação em moedas grandes
   (preço e open interest caindo forte): positiva em todos os anos, mas com margem pequena demais
   para aprovar.

## Pendências conhecidas
- Bug de coleta corrigido em `fetch_r2.py` (moedas terminadas em "UP", como JUP e SYRUP, ficavam de
  fora); as frentes rodaram sem elas.
- `config/limits.json` assume slippage de 0,05% fora de memes; o estudo usa 0,15% em médias e 0,50%
  em pequenas. Fica como sugestão para quem mantém o agente.
- A validação de 2024-2025 já foi vista por estas três frentes: qualquer ajuste novo nelas deixa de
  ser teste fora da amostra.
