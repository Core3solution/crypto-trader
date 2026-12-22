# TimesFM: o que ele faz e o que mudou no nosso sistema (2026-12-22)

Estudo pedido pelo Gustavo: usar o repositório `google-research/timesfm` como base para entender
e melhorar as previsões e probabilidades do sistema atual. Somente pesquisa; nada aqui envia ordens.

Código, dados e resultados completos: `research/timesfm/` (ver o `README.md` de lá).
Estudo do repositório (API, licença, dados de treino, evidências publicadas): `research/timesfm/ESTUDO_REPO.md`.

## Conclusão

O TimesFM 2.5, usado como vem (sem treino nosso), **não melhora** nenhuma das três partes testadas:

| Uso | Resultado do TimesFM | Referência nossa | Veredito |
|---|---|---|---|
| Direção do ETH em 5 e 15 min (binárias) | 50,3% a 51,6% de acerto em 26 mil pontos; 51% a 53% nos 10% mais confiantes | Regras atuais: 54% a 58%; break-even 54,05% | Reprovado |
| Filtro das regras (só entrar quando ele concorda) | Concorda: 54,3% a 58,3%. Discorda: 53,2% a 61,8%. Sem padrão | Regra sem filtro: 54,2% a 58,8% | Reprovado |
| Como atributo a mais na regressão logística | AUC 0,549 com ou sem ele (15 min) | AUC 0,549 | Sem ganho |
| Faixa de preço (quantis 10% a 90%), 1 min e 1 h | Cobertura 73% a 79% (alvo 80%); erro 1% a 6% maior em 7 de 8 casos | Volatilidade EWMA: cobertura 77% a 82% | Reprovado |
| Diário, 12 moedas, 1, 5 e 10 dias | Direção 49,6% a 54,0%; erro dos quantis até 6% maior | EWMA e quantis históricos | Reprovado |

Com histórico longo (2.048 minutos em vez de 512, amostra de 6,5 mil pontos) a direção continua em
50% a 52% e a faixa de preço empata com a EWMA (erro 0,5% maior). O resultado bate com o que foi
publicado por terceiros: modelos desse tipo ficam perto de 50% em direção de preço e empatam ou
perdem de GARCH/HAR em volatilidade quando usados sem ajuste.

O modelo funciona: numa senoide ele acerta 4 casas decimais e num passeio aleatório a faixa de 80%
sai do tamanho teórico. O problema é o dado, não a ferramenta: preço de cripto no curto prazo tem
pouquíssima estrutura que um modelo genérico consiga aproveitar.

## Como foi testado

- Modelo: `google/timesfm-2.5-200m-pytorch` (Apache-2.0), CPU, entrada = log dos fechamentos,
  cabeça de quantis contínua, `infer_is_positive=False`, invariância a inversão ligada.
- Dados: Binance spot. 1 min (ETH, BTC), 1 h (ETH, BTC), diário (12 moedas).
- Treino das nossas referências: 2023-01 a 2025-09. Teste: 2025-10-01 a 2026-06-30, dividido em
  A (até fev/2026) e B (mar a jun/2026). O TimesFM 2.5 saiu em set/2025 (pesos de 02/10/2025),
  então o teste é posterior ao treino dele.
- **O holdout de 2026-07 em diante continua trancado**: nada foi baixado nem olhado.
- Entrada um candle depois do sinal, como no `lab.py`. Controles para o minuto extra que o TimesFM
  enxerga, versões sem sobreposição de apostas e limite inferior de Wilson em tudo.
- Volume: 93 mil previsões com contexto 512 e 10,8 mil com contexto 2048 (a rodada de 2048 foi
  amostrada: 1 a cada 4 quartos de hora e 1 a cada 8 disparos; ETH 1 h com 2048 não foi rodado).

## O que aproveitamos

1. **Bancada de comparação** (`research/timesfm/`): qualquer modelo novo entra pela interface
   `prever(contextos, horizonte)` e sai comparado com as regras atuais nos mesmos pontos.
2. **Faixa de preço esperada**: a conta simples de volatilidade EWMA (lambda 0,94) já entrega
   faixas de 80% bem calibradas (77% a 82% de cobertura). Serve para stop, tamanho de posição e
   para o agente informar "faixa esperada" sem depender de modelo pesado.
3. **Medição nova das regras atuais** em período que o modelo logístico não viu (15 min, todos os
   disparos): z15 56,4% (A) e 58,0% (B); F1 55,8% e 58,3%; MOD 54,7% e 58,3%. O MOD ficou no
   limite do break-even entre out/2025 e fev/2026 (Wilson 53,8%). O MOD daqui foi recriado pela
   fórmula do vigia, porque o arquivo do modelo ao vivo não estava disponível.

## O que não fazer

- Não usar o TimesFM 3.0 baixado para operar: os pesos têm licença não comercial e sem uso em
  produção. O 2.5 é livre (Apache-2.0).
- Não colocar o TimesFM no caminho das ordens. Ele também é lento em CPU: 24 previsões por segundo
  com 512 pontos de histórico e 5 com 2048.

## Caminhos que sobraram (não testados)

- Ajuste fino (LoRA) do 2.5 em cripto: precisa de GPU; a literatura mostra ganho de calibração,
  não de direção.
- TimesFM 3.0 com covariáveis (volume, BTC como guia), só como pesquisa.
- Séries que não são preço (clima, demanda, tráfego): é onde esse tipo de modelo é forte.
