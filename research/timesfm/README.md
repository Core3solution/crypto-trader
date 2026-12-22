# tfm-lab: TimesFM contra os modelos simples atuais (dados da Binance)

Somente pesquisa/simulação: nada aqui envia ordens. **Os pesos do TimesFM ainda não foram
usados**; o que existe hoje são as linhas de base e um teste de fumaça com pesos aleatórios.

## Como rodar quando os pesos chegarem

```sh
cd research/timesfm
TFM_PESOS=/caminho/pasta_dos_pesos ./rodar_tudo.sh
# resultado: resultados/COMPARACAO.md (e um CSV por experimento/configuração)
```

`TFM_PESOS` (TimesFM 2.5 PyTorch, `google/timesfm-2.5-200m-pytorch`): pasta com
**`model.safetensors`** (é o único arquivo lido; também vale o caminho do próprio arquivo).
TimesFM 3.0 (opcional, `google/timesfm-3.0-pytorch`): pasta com **`config.json` e
`model.safetensors`**:

```sh
TFM3_PESOS=/caminho .venv/bin/python rodar_timesfm.py --modelo tfm3 [--covariaveis]
.venv/bin/python comparar.py
```

A rodada é retomável (cache em `cache/`, partes de 512 pontos): pode interromper e repetir o
comando. São horas de CPU; rode com `nohup` ou em um terminal que fique aberto.

Opções úteis de `rodar_timesfm.py`: `--contextos 512` (primeira resposta em ~1 h),
`--passo-regras 3` e `--passo-quarto 3` (subamostras; o `comparar.py` usa os mesmos pontos),
`--fim sinal`, `--espaco preco`, `--lote`, `TFM_FLIP=0`.

## Tempo medido (4 núcleos, lote 32, inversão de sinal ligada)

| modelo | contexto 512 | contexto 2048 |
|---|---|---|
| TimesFM 2.5 | ~24-27 séries/s | ~6 séries/s |
| TimesFM 3.0 | ~18 séries/s | ~5,5 séries/s |

Lote 128 não ajuda (2.5: 24,2 e 4,3 séries/s). Estimativa da rodada completa do 2.5:
contexto 512 ≈ 65 min (93 mil séries); contexto 2048 ≈ 4 h (90 mil). Só o E1: ≈ 35 min + 2 h 15.
Com `--passo-regras 3`, o E1 cai para ≈ 25 min + 1 h 35.

## Onde o contexto termina (proteção contra vazamento)

`t` = abertura do candle. Sinal no candle `m`; entrada `e = m+1`; vencimento `s = e+h`.

- **1 minuto, padrão (`--fim entrada`)**: o último valor do contexto é o **fechamento do candle
  de entrada, `c[m+1]`, no instante `t[m+1] + 60 s`**. O alvo é `c[m+1+h]`.
- `--fim sinal`: termina em `c[m]` (instante `t[m] + 60 s`), que é o que a regra conhece; a
  previsão é de `h+1` passos e `P(alta)` é em relação a `c[m]`, não ao preço de entrada.
- 1 hora: termina no fechamento da barra `i`; alvo `c[i+24]`. Diário: termina no fechamento do
  dia `i`; alvos `c[i+1]`, `c[i+5]`, `c[i+10]`.

**Ressalva importante:** com `--fim entrada` o TimesFM (e o filtro de concordância) vê um
minuto a mais que as regras e as 9 features, e só conhece o preço de entrada no instante em que
teria de entrar. Por isso há controles que usam essa mesma informação sem TimesFM:
`controle_fade_1min`, `<regra>+filtro_controle_1min` e `9feat+ret1_refit_A`. Um ganho do
TimesFM só conta se superar esses controles; confirme também com `--fim sinal`.

## Períodos e definições

- TREINO 2023-01-01 a 2025-09-30 (só para ajustar o MOD). TESTE 2025-10-01 a 2026-06-30,
  dividido em TESTE_A (até 2026-02-28) e TESTE_B (a partir de 2026-03-01).
- **A partir de 2026-07-01 é holdout trancado**: `baixar.py` manda `endTime` em todo pedido e
  há teste que confere os arquivos.
- Quarto de hora: o candle de sinal fecha em múltiplo de 15 min.
- z15: fade quando |z15| > 2,5. F1: `rompe` de 240 candles. MOD: p >= 0,56 ou <= 0,44.
  As três são avaliadas separadamente (o vigia ao vivo dá prioridade z15 > F1 > MOD) e com
  vencimento em 5/15 min após a entrada (ao vivo é o próximo quarto de hora).
- `P(alta)`: CDF interpolada nos 9 quantis; fora de [q10, q90] vale 0,05/0,95.
- Entrada do modelo: log dos fechamentos menos o log do último (ver `previsor.py`, que também
  explica as opções do `ForecastConfig`).
- Empilhado: regressão logística ajustada nos quartos de hora do TESTE_A e medida no TESTE_B
  (quartos de hora e, como filtro, nos disparos das regras).

## Cuidados ao ler os números

- Disparos em minutos seguidos se sobrepõem: use `_sem_sobreposicao` para julgar o Wilson.
- Muitas combinações (regra x horizonte x contexto x filtro x período): alguma vai parecer boa
  por sorte. Decida antes qual comparação vale e exija o mesmo sinal em TESTE_A e TESTE_B.
- Acerto acima de 54,05% aqui não inclui atraso de execução, diferença entre o preço da
  Binance e o da corretora de binárias, nem mudança de payout.
- Pane da Binance em 24/03/2023: candles parados geram z5/z15/z60 da ordem de -1e7. O `MOD`
  remove essas linhas do treino; `MOD_sem_filtro_treino` não remove. Vale conferir o modelo
  usado ao vivo (`modelo_eth.pkl`, não disponível aqui).

## Arquivos

`baixar.py`, `comum.py` (períodos, regras, métricas), `avaliacao.py` (E1, E2, E3),
`previsor.py`, `rodar_baselines.py`, `rodar_timesfm.py`, `comparar.py`, `rodar_tudo.sh`,
`medir_velocidade.py`, `tests/` (`.venv/bin/python -m pytest`), `resultados/` (`BASELINES.md`,
CSVs, `fumaca/` = pesos aleatórios, **sem valor**).

Ambiente: `.venv` com Python 3.13, torch 2.16, scikit-learn 1.10 e
`pip install -e /home/user/google-research/timesfm`.
`ESTUDO_REPO.md` é de outro trabalho e não faz parte deste lab.
