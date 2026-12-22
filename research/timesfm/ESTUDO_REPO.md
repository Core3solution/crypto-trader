# Estudo do TimesFM para o projeto crypto-trader

Data: 2026-12-22. Clone analisado: `/home/user/google-research/timesfm` (commit ea457bd, segundo o pedido).

**Como ler as fontes.** Caminhos sem prefixo são relativos à raiz do clone, lidos diretamente. **[busca]** quer dizer que só vi um resumo devolvido pelo mecanismo de busca (arxiv.org, huggingface.co, research.google e docs.cloud.google.com não são acessíveis daqui): o texto pode estar parafraseado, então confira o original antes de citar. **[página]** quer dizer página aberta por mim (leitura feita por um extrator automático). Nenhum código do repositório foi executado; torch não está instalado nesta máquina, portanto **os trechos de código abaixo não foram testados**.

## Resumo

- Não achei evidência de que o TimesFM sem ajuste preveja **direção** de preço melhor que o passeio aleatório. O acerto fica perto de 50%, e precisamos de 54%.
- Há evidência fraca a mista de que ele ajude em **dispersão** (quantis, volatilidade, VaR). Contra GARCH e log-HAR bem feitos, na melhor hipótese empata.
- Para qualquer uso ligado a dinheiro, o caminho é o **2.5 (Apache-2.0)**. Os pesos 3.0 locais são não comerciais.
- O período de teste 2025-10 a 2026-06 é posterior ao lançamento do 2.5, mas **não** ao do 3.0.

## A. API (lida no código)

### A.1 TimesFM 2.5, PyTorch, CPU

```python
import numpy as np, torch, timesfm   # pip install -e ".[torch]"

m = timesfm.TimesFM_2p5_200M_torch.from_pretrained(
    "google/timesfm-2.5-200m-pytorch", torch_compile=False)   # ou um diretório local
m.compile(timesfm.ForecastConfig(
    max_context=1024, max_horizon=128, per_core_batch_size=1,
    normalize_inputs=True, use_continuous_quantile_head=True,
    fix_quantile_crossing=True, force_flip_invariance=True,
    infer_is_positive=False))
point, quant = m.forecast(horizon=15, inputs=[serie_1d])
# point: (n, 15)   quant: (n, 15, 10)
```

Não há argumento de dispositivo: usa `cuda:0` se houver, senão CPU (`src/timesfm/timesfm_2p5/timesfm_2p5_torch.py`).

| Flag (`src/timesfm/configs.py`) | Padrão | O que o código faz |
|---|---|---|
| `max_context` | 0 | Janela fixa. Série maior é cortada (ficam os pontos finais); menor recebe zeros à esquerda, mascarados. Arredondado para múltiplo de 32. **Definir sempre.** |
| `max_horizon` | 0 | Horizonte compilado; arredondado para múltiplo de 128. **Definir sempre.** |
| `per_core_batch_size` | 1 | Multiplicado pelo nº de GPUs. O lote é completado com séries falsas, então um lote grande para poucas séries desperdiça CPU. |
| `normalize_inputs` | False | z-score da janela antes do modelo, desfeito no fim (além do RevIN interno). |
| `use_continuous_quantile_head` | False | Substitui q10-q40 e q60-q90 por: mediana + espalhamento da cabeça de quantis. Só até horizonte 1024. |
| `force_flip_invariance` | True | Roda x e -x e faz a média antissimétrica, invertendo a ordem dos quantis. **Dobra o custo.** |
| `infer_is_positive` | True | Se **toda** a janela for >= 0, corta a saída em 0. |
| `fix_quantile_crossing` | False | Torna q10..q90 monotônicos a partir da mediana. Não mexe no índice 0. |
| `return_backcast` | False | Prefixa a reconstrução do contexto; obrigatório para XReg. |
| `output_quantiles` | None | Devolve só os quantis pedidos (**o índice 0 some e as posições mudam**). |
| `window_size` | 0 | Não implementado (TODO no código). |

**Armadilhas para nós**
1. `infer_is_positive`: retornos ou `log(p/p_atual)` podem cair numa janela toda >= 0 (preço atual é o mínimo da janela). A previsão é então cortada em 0 e a probabilidade de queda some. **Usar `False`.** Com log-preço (sempre positivo) o corte não atrapalha.
2. `normalize_inputs=True` calcula média e desvio **incluindo os zeros de preenchimento** (código de `_compiled_decode`). Manter `len(série) >= max_context`.

**Limites** (`timesfm_2p5_base.py`): patch de entrada 32, de saída 128; `max_context + max_horizon <= 16384`; cabeça contínua até 1024. Horizontes acima de 128 são autorregressivos sobre a mediana.

**Quantis 2.5:** último eixo com 10 posições: `0` = média (cabeça pontual, segundo `timesfm-forecasting/SKILL.md` e `references/api_reference.md`), `1..9` = q10..q90, `5` = mediana. `point` é o índice 5, **não** a média.

### A.2 Covariáveis no 2.5 (XReg)

`pip install "timesfm[xreg]"` (jax + scikit-learn), `return_backcast=True`, método `forecast_with_covariates(...)`. É uma **regressão linear ridge** ajustada dentro do contexto, fora da rede: `xreg_mode="xreg + timesfm"` (padrão: regressão e depois TimesFM nos resíduos) ou `"timesfm + xreg"`. Aceita covariáveis dinâmicas e estáticas, numéricas e categóricas. As dinâmicas precisam cobrir **contexto + horizonte** (valores futuros conhecidos). Não há covariável só-passada; volume, funding etc. precisariam entrar defasados. (`timesfm_2p5_base.py`, `src/timesfm/utils/xreg_lib.py`)

### A.3 TimesFM 3.0, PyTorch, CPU

```python
from timesfm3 import TimesFM3Forecaster

f = TimesFM3Forecaster.from_pretrained(
    "google/timesfm-3.0-pytorch", device="cpu", per_core_batch_size=4)
o = f.predict(alvo,                        # (T,) ou (variáveis, T)
              horizon=15,
              past_only_covariates=po,     # (k, T) ou None
              past_future_covariates=pf,   # (w, T+horizon) ou None
              return_quantiles=True, make_positive=False)
# o.forecast: (15,) ou (V, 15)     o.quantiles: (15, 9) ou (V, 15, 9)
```

- **Quantis:** 9 posições, `0..8` = q10..q90, mediana = índice **4**. Não há índice de média. **É diferente do 2.5.**
- **Argumentos de `predict`/`predict_batch`** (`src/timesfm3/torch/timesfm3_forecaster.py`): `use_symmetric_averaging` (False; (f(x) - f(-x))/2, inclusive nas covariáveis; dobra o custo), `make_positive` (False; equivale ao `infer_is_positive`), `sort_quantiles` (True), `use_znorm` (False; z-score por canal na janela), `padding_mode` (`"none"` ou `"edge"`; `edge` repete o último valor futuro das covariáveis até fechar o patch).
- **Atenção:** `TimesFM3Evaluator` muda os padrões para `use_symmetric_averaging=True`, `make_positive=True`, `return_quantiles=True` (`torch/evaluator.py`). É o que os exemplos do README usam. Para retornos, usar `TimesFM3Forecaster` ou passar `make_positive=False`.
- **`ModelConfig`:** `checkpoint_path`, `per_core_batch_size`=4, `device`, patches 32 (entrada) e 64 (saída), `use_stitching`, `use_linear_detrending` (limiar 0,5: remove a tendência linear se o desvio residual cair abaixo de 50% do original), `use_iterative_cpm_revin`, `use_frozen_running_stats`=False, `use_variate_attention`=True, `value_clip`=1e20, `input_transform`, `use_sdpa`, `local_files_only`, `revision`. Ao carregar de diretório ou do hub, o `config.json` sobrescreve os parâmetros de arquitetura.
- **Limites:** contexto máximo 15360 (o excesso é cortado). Não achei limite de horizonte no código; a decodificação é de uma passada só (não autorregressiva). NaNs são interpolados.
- **Multivariado e covariáveis:** nativos, por atenção entre variáveis; covariáveis só-passadas e passado+futuro. Todos os itens de um lote precisam ter o mesmo número de alvos. O `Evaluator` divide em blocos de até 32 variáveis; `TransformerConfig.max_variates`=32.

### A.4 Como tirar P(alta) em 15 minutos

Os quantis são **marginais por passo**. Não se pode somar quantis de retornos de 1 min para obter o retorno de 15 min. Alimentar (log-)preço e ler os quantis do passo 15, interpolando a distribuição acumulada no preço atual; ou reamostrar para 15 min e prever 1 passo. Como só há q10..q90, as caudas (VaR 1% ou 5%) não saem diretamente. Os passos acima são sugestão minha, ainda não testada.

## B. Pesos aleatórios e carga local

**Sim**, os dois podem ser instanciados sem download. Serve para testar o pipeline e medir tempo; a saída não significa nada.

```python
# 2.5
import numpy as np, torch, timesfm
torch.manual_seed(0)
m = timesfm.TimesFM_2p5_200M_torch(torch_compile=False)
m.model.to(m.model.device).eval()
m.compile(timesfm.ForecastConfig(max_context=512, max_horizon=128,
                                 per_core_batch_size=1, infer_is_positive=False))
p, q = m.forecast(15, [np.random.randn(512).astype(np.float32)])
```

```python
# 3.0 (usa função privada _make_torch_model; pode mudar entre versões)
import numpy as np, torch
from timesfm3.torch import timesfm3_forecaster as tf
torch.manual_seed(0)
f = tf.TimesFM3Forecaster.__new__(tf.TimesFM3Forecaster)
f.config = tf.ModelConfig(device="cpu", per_core_batch_size=1)
f.device = torch.device("cpu")
f.model = tf._make_torch_model(f.config)
o = f.predict(np.random.randn(512).astype(np.float32), horizon=15, return_quantiles=True)
# alternativa: f.model.save_pretrained("dir") e depois from_pretrained("dir")
```

No 2.5 as escalas RMSNorm começam em zero de propósito (`src/timesfm/torch/normalization.py`). O custo de cálculo deve ser representativo, mas isso é inferência minha.

**Carga a partir de diretório (pesos copiados à mão):**

```python
# 2.5: o diretório precisa de model.safetensors (config.json é opcional no código)
m = timesfm.TimesFM_2p5_200M_torch.from_pretrained("/caminho/tfm25", torch_compile=False)
# 3.0: diretório com config.json + model.safetensors
f = TimesFM3Forecaster.from_pretrained("/caminho/tfm30", device="cpu")
# 3.0 também aceita um arquivo .safetensors / .pth solto
```

Usar `HF_HUB_OFFLINE=1`. Arquivos a baixar em outra máquina: `config.json` e `model.safetensors` do repositório no Hugging Face. Anotar a revisão (hash) usada.

## C. Licenças

| Item | Licença | Fonte |
|---|---|---|
| Código | Apache-2.0 | `LICENSE`, `README.md`, `pyproject.toml` |
| Pesos até 2.5 | Apache-2.0 (uso comercial permitido) | `README.md`, "License notice for pretrained weights" |
| Pesos 3.0 baixados | `timesfm-non-commercial-license-v1.0` | idem |
| 3.0 via Google Cloud (BigQuery ML) | Termos do Google Cloud; comercial permitido | idem |

Texto literal do `README.md`: os pesos 3.0 são "restricted to non-commercial, non-production use. Commercial or production use of downloaded / self-hosted weights is **not permitted**."

Trechos da licença obtidos por **[busca]** em https://huggingface.co/google/timesfm-3.0-pytorch/blob/main/LICENSE (**parafraseados pelo buscador; redação exata não verificada**):
- "Non-Commercial Purpose": teste, avaliação ou pesquisa não ligados a ganho comercial, implantação em produção ou geração de receita.
- Não é propósito não comercial: qualquer atividade que gere receita; interação direta ou indireta com usuários finais ou sistemas de produção; treinar, ajustar ou destilar outros modelos para uso comercial.
- "Outputs" não incluem componentes do modelo (versões ajustadas, pesos, parâmetros).
- Concessão não exclusiva, revogável, só para os propósitos não comerciais.

**Operar dinheiro próprio com 3.0 auto-hospedado é "uso comercial ou de produção"?** Minha leitura (não é parecer jurídico): **muito provavelmente não é permitido**. O objetivo da operação é gerar receita, e o sinal ao vivo é um sistema de produção, mesmo sem clientes. O fato de ser pessoa física com capital próprio não parece criar exceção.
- Backtest e estudo puramente exploratório: parecem caber em "testing, evaluation, or research".
- Zona cinzenta: pesquisa feita para depois operar; paper trading contínuo.
- Usar saídas do 3.0 como atributo da nossa regressão logística que depois opere cai no item de treinar outros modelos.
- **Desconhecido:** a redação completa, definições de "production" e "You", tratamento das saídas, lei aplicável.

## D. Dados de pré-treino e datas de corte

**2.5** (model card, **[busca]**, https://huggingface.co/google/timesfm-2.5-200m-pytorch): GiftEvalPretrain; Wikimedia Pageviews (corte nov/2023); Google Trends (corte fim de 2022); dados sintéticos e aumentados. Não encontrei artigo próprio do 2.5; o card remete ao artigo arXiv 2310.10688.

**3.0** (model card e blog, **[busca]**, https://huggingface.co/google/timesfm-3.0-pytorch e https://research.google/blog/timesfm-3-a-zero-shot-foundation-model-for-multivariate-forecasting/): GiftEvalPretrain (sem os conjuntos que coincidem com o fev-bench), Wikipedia (nov/2023), Trends (fim de 2022), sintéticos; 330M parâmetros; mais de 1 trilhão de pontos. Não há artigo revisado (arXiv 2610.00589, **[busca]**).

**Há preços de ações ou cripto?**
- Nenhuma fonte que vi declara séries de preço de cripto. **Não verificado**: não obtive a lista completa do GiftEvalPretrain (88 conjuntos, cerca de 230 bilhões de pontos; arXiv 2410.10393, **[busca]**).
- Há conjuntos econômicos/financeiros: a TiRex cita `exchange_rate`, `fred_md`, `m4_quarterly`, `m4_yearly` num subconjunto do GiftEvalPretrain (**[busca]**). O M4 tem categoria financeira (`gift_eval/all_results.csv` marca M4 como "Econ/Fin"). O FRED-MD inclui S&P 500 e VIX mensais (colunas visíveis em `timesfm3-usage/benchmarks/fev_bench/fev_bench_results.csv`).
- Pageviews e Trends podem conter **atenção** sobre "bitcoin", mas não preço.

**Vazamento no nosso desenho (2025-10 a 2026-06; holdout 2026-07 a 2026-12)**

| Modelo | Lançamento (`README.md`) | Teste 2025-10..2026-06 | Holdout 2026-07..12 |
|---|---|---|---|
| 2.5 | 15/set/2025 | Posterior ao lançamento: limpo no tempo | Limpo |
| 3.0 | ago/2026 | **Sem garantia temporal**; só a composição declarada (cortes 2022-2023) | Jul-ago sem garantia; set-dez limpo |

Ressalvas: a limpeza do 2.5 supõe que os pesos não foram substituídos depois do lançamento (**não verificado**; conferir o histórico no Hugging Face). Para o 3.0 não há um corte global declarado. Holdout temporal não elimina "familiaridade de domínio" (arXiv 2609.10357, **[busca]**).

## E. Evidência independente

Quase tudo são preprints, repositórios ou blogs, e quase tudo veio de **[busca]** ou de leitura automatizada de página.

### Retornos e direção

| Fonte | Dados / regime | Resultado | Venceu a base? |
|---|---|---|---|
| Rahimikia et al., arXiv 2511.18578 | Retornos excedentes diários, 94 países; zero-shot, ajuste e pré-treino próprio | Zero-shot com R² fora da amostra negativo; CatBoost -0,03% e Chronos Small -0,59% (janela 512); acurácia pouco acima ou abaixo de 50-51% | **Não**. Pré-treino com dados financeiros melhora carteiras (antes de custos) |
| arXiv 2611.12141 (pré-registrado) | Futuros NQ/ES de 1 min; TimesFM 2.5, Chronos, Moirai, TiRex, Kronos; zero-shot | **0 de 160** células vencem "sem mudança" (5 a 120 min); 0/120 no holdout | **Não** |
| arXiv 2606.27100 | 5 ações dos EUA; contra passeio aleatório | Ganhos "raros e pequenos"; TimesFM 2.5 e Moirai 2.0 os mais consistentes | Marginal, minoria dos testes |
| arXiv 2607.12248 | Ações; TimesFM zero-shot e LoRA | Zero-shot pior que a taxa-base; LoRA só reduz erro pontual | **Não** |
| https://github.com/moneyheap/tsfm-stocks | 24 ações; TimesFM 3.0 | Direção 49,9%-51,1% contra 52,2% de "sempre sobe" | **Não** |
| Preferred Networks, arXiv 2412.09880 | TimesFM **ajustado** com 100M pontos de preços | Melhor que o original e que AR(1) em simulação; números não obtidos | Sim segundo os autores (não verificado; código em pfnet-research) |

### Cripto

| Fonte | Resultado |
|---|---|
| https://github.com/rickyegl/TFMBT **[página]**: BTC 1 min, 5-18/out/2026, 4.031 previsões de 5 min, zero-shot | Direção TimesFM 49,4%-50,3%; Kronos 50,9%-51,4%. RMSE TimesFM 0,5%-1,4% pior que passeio aleatório nas linhas que vi (o resumo cita até 4%). Kronos 7%-12% pior. **Pinball dos quantis q10-q90 cerca de 1,4% melhor** que passeio aleatório escalado por volatilidade. Só 2 semanas, um ativo. |
| https://jeromeetienne.github.io/blog/2026-06-15-post-06-pretrained.html **[busca]** | BTC, walk-forward: timesfm-2.5 48,6%; chronos-2 43,4%-47,5%. Blog informal. |
| https://github.com/souha12-pixel/volatility-forecasting **[busca]** | Volatilidade diária do BTC: Chronos-2 com menor erro que GARCH/HAR; VaR 95% e 99% aprovados. Repositório pequeno, não revisado. |

### Volatilidade, VaR, quantis

| Fonte | Resultado |
|---|---|
| arXiv 2607.05291: 9 modelos zero-shot, 50 ativos, volatilidade realizada | Como classe **não superam** log-HAR. TimesFM 2.5 só empata no horizonte diário e perde nos longos. Só o TTM fica abaixo do log-HAR em QLIKE em todos os horizontes, por pouco. Vários ganham em MSE mas não em QLIKE (subestimam variância). |
| https://github.com/filippovicentini/market-fm-bench **[página]**: 13 séries, QLIKE relativo ao ingênuo | 1/5/22 dias: GJR-GARCH 0,90/0,78/0,70; log-HAR com alavancagem 0,91/0,72/0,68; Chronos zero-shot ("Chronos-3" na página) 0,93/0,80/0,82. **Zero-shot perde**. Ajuste fino melhora calibração, não habilidade; média com log-HAR é o mais robusto. VaR 1% normal é violado em 1,9%-2,1% dos dias (correção conformal: 1,1%-1,4%). Sem ganho econômico. |
| Goel et al., arXiv 2410.11773: VaR, S&P 100, TimesFM (200M, versão antiga) | **Ajustado**: melhor razão violações reais/esperadas que GARCH e GAS; perda quantílica **empata** com o GAS. Zero-shot: subótimo. |
| Goel et al., arXiv 2505.11163: volatilidade realizada | TimesFM **ajustado incrementalmente** supera HAR/ARFIMA/RGARCH na maioria; base HAR simples, não log-HAR. |
| https://tommasozeri.github.io/research/foundation-models-commodity-futures/ **[busca]** | 15 commodities, zero-shot: VaR 1% com 1,0%-1,1% de violações (GARCH 1,1%-1,2%), ou seja, **paridade**. O TimesFM-3 não produz o quantil 1%. |

**Lag-Llama e Moirai** em cripto: não encontrei números confiáveis.

**Benchmarks oficiais** (`README.md`: 1º em GIFT-Eval entre modelos de fundação, fev-bench e TIME) são de domínios gerais. Não dizem nada sobre retorno de ativo.

## F. Ajuste fino

`timesfm-forecasting/examples/finetuning/finetune_lora.py` e `README.md`:
- Só **2.5**, na versão `google/timesfm-2.5-200m-transformers` (checkpoint diferente), via `transformers` + `peft` (+ accelerate, pandas, pyarrow, scikit-learn).
- LoRA r=4, cerca de 1,4M de 232M parâmetros. Padrões: contexto 64, horizonte 13, 5000 janelas, lote 32, 10 épocas (cerca de 1.560 passos), bfloat16.
- O script de exemplo baixa dados de vendas da internet e a validação usa a última janela de cada série de treino. Para finanças, refazer com divisão temporal e purga.
- Não há exemplo para o 3.0.

**Viabilidade (estimativa minha, não verificada; os documentos não dão tempos de treino):** em CPU de 4 núcleos, roda em tese com contexto curto, mas é lento; serve no máximo para teste de fumaça. Em GPU doméstica de 8-12 GB com LoRA, lote pequeno e contexto até cerca de 1024, parece realista.

## G. Custo de inferência em CPU

`timesfm-forecasting/references/system_requirements.md`, valores documentais, não medidos:
- Pesos 2.5 cerca de 800 MB; total cerca de 1,5 GB (lote pequeno) a 3 GB (grande). RAM = pesos + 0,5 GB + 0,2 MB x séries x contexto/1000.
- CPU mínima: contexto 512, lote 4, "~2-5 s por série de 100 pontos". CPU 16 GB: contexto 1024, lote 32. "CPU: 5-20x mais lento que GPU".
- 3.0: 330M parâmetros, cerca de 1,3 GB em float32 (meu cálculo). Só há benchmark em Apple M4 Max (`README.md`: 11 ms com lote 1, contexto 512), que **não** vale para nossa CPU.
- Opções: `torch_compile` (padrão True no 2.5), `torch.set_float32_matmul_precision("high")`, contexto menor, `force_flip_invariance=False` (metade do custo). No 2.5 o custo segue `max_context` mesmo com série curta; no 3.0 o contexto do lote é dinâmico.
- Para planejar: 2025-10..2026-06 são 273 dias, ou **26.208 janelas de 15 min por ativo**. A 1 s por janela seriam cerca de 7 h; medir antes com pesos aleatórios (seção B).

## H. Outras peças úteis

- **Skill de agente** (`timesfm-forecasting/SKILL.md`, `AGENTS.md`): boa referência de uso, com `scripts/check_system.py` e `scripts/forecast_csv.py`. Autor é um colaborador externo (metadata). Revisar antes de instalar. Imprecisões: chama q10-q90 de "90% CI" num trecho (é **80%**) e promete intervalos "calibrados", o que precisa ser medido nos nossos dados.
- **Detecção de anomalia** (`examples/anomaly-detection/detect_anomalies.py`): marca pontos fora de q20-q80 (aviso) e q10-q90 (crítico). Em preço, 20% dos pontos caem fora de q10-q90 mesmo com calibração perfeita; serviria como filtro de regime, a testar.
- **BigQuery** (`src/timesfm3/bigquery/timesfm3_forecaster.py`, `README.md`): mesma interface, sem pesos locais, uso comercial permitido. **Não devolve os 9 quantis**, só um intervalo por `confidence_level`. Preço (**[busca]**, https://cloud.google.com/bigquery/pricing): por token (1 ponto = 1 token) além da computação; entrada = S x (L x (N_alvo + N_passadas) + (L+H) x N_futuras); saída = S x H x (N_alvo + N_passadas). Valor por token e data de início da cobrança: **não verificados**. Envia nossos dados à nuvem e exige conta GCP.
- **XReg** (seção A.2) e **benchmarks** (`timesfm3-usage/benchmarks/`).

## Como isso se liga ao nosso sistema (sugestão)

1. **Sinal binário de 15 min:** não esperar ganho de direção. Teste barato e honesto: P(alta) do 2.5 zero-shot nas mesmas janelas do nosso modelo, comparando acerto, Brier e log-loss com a regressão atual e com 0,5. Só considerar como 10º atributo se melhorar fora da amostra com custos.
2. **Estratégia diária (tamanho e stops):** a pergunta mais promissora. Comparar os quantis do 2.5 com ATR, EWMA, GARCH/GJR e log-HAR por pinball, QLIKE e cobertura. A base simples vence em caso de empate.
3. **Disciplina:** fixar modelo, revisão e flags antes; um teste por vez; holdout fechado.
4. **Agente de oportunidades:** se usar previsões, só como informação; a ordem continua passando por `trader_core.risk.check_order`.

## Não verificado

- Texto integral e redação exata da licença do 3.0.
- Lista completa do GiftEvalPretrain e ausência de preços de cripto/ações nele.
- Corte global dos dados do 3.0; se os pesos do 2.5 foram alterados depois de set/2025.
- Artigos do arXiv e páginas marcadas **[busca]** (não abertos).
- Todo o código deste documento (não executado) e os tempos de CPU nesta máquina.
- Preço por token no BigQuery.
- Requisitos reais de ajuste fino.
