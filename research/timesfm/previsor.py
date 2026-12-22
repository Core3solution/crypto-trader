"""Interface única de previsão: prever(contextos, horizonte) -> (pontual [N,H], quantis [N,H,9]).

`contextos` são FECHAMENTOS em unidade de preço; a saída volta em unidade de preço. A
transformação para o modelo fica aqui dentro:

  espaco="log" (padrão): entra log(c) - log(c_último). Em log, um mesmo movimento percentual
      tem o mesmo tamanho em qualquer nível de preço; o modelo é invariante a a*x+b, então
      subtrair o último valor não muda a previsão e preserva precisão em float32.
  espaco="preco": entra c - c_último (variante com preço cru).

Escolhas do TimesFM 2.5 (lidas em timesfm_2p5_torch.py / configs.py):
  use_continuous_quantile_head=True  a cabeça de quantis contínua substitui a dispersão dos
      quantis (centrada na mediana da cabeça pontual); é a que o autor indica para evitar
      colapso dos quantis. Vale até horizonte 1024.
  fix_quantile_crossing=True  garante q10 <= ... <= q90 (necessário para montar a CDF).
  force_flip_invariance=True  faz a média de f(x) e -f(-x): remove viés de alta/baixa do
      modelo, o que importa para P(alta). Custa o DOBRO do tempo (TFM_FLIP=0 desliga).
  infer_is_positive=False  o padrão (True) corta a saída em zero quando a entrada é toda
      >= 0; aqui a entrada é relativa ao último preço (pode ser negativa), então o corte
      distorceria os quantis.
  normalize_inputs=True  padronização recomendada pelo autor; não muda a escala da saída.
  torch_compile=False  evita depender de compilador na máquina.
"""
import os
import numpy as np

HUB_25 = "google/timesfm-2.5-200m-pytorch"
HUB_30 = "google/timesfm-3.0-pytorch"


def _transformar(c, espaco):
    c = np.asarray(c, dtype=np.float64)
    if espaco == "log":
        return (np.log(c) - np.log(c[-1])).astype(np.float32), c[-1]
    return (c - c[-1]).astype(np.float32), c[-1]


def _destransformar(x, ultimos, espaco):
    u = ultimos.reshape((-1,) + (1,) * (x.ndim - 1))
    return u * np.exp(x) if espaco == "log" else u + x


class _Base:
    def __init__(self, contexto=512, lote=32, espaco="log"):
        assert espaco in ("log", "preco")
        self.contexto, self.lote, self.espaco = contexto, lote, espaco

    def prever(self, contextos, horizonte, covariaveis=None):
        pares = [_transformar(c[-self.contexto:], self.espaco) for c in contextos]
        x = [p[0] for p in pares]
        u = np.array([p[1] for p in pares])
        pontual, quantis = self._modelo(x, horizonte, covariaveis)
        return _destransformar(pontual, u, self.espaco), _destransformar(quantis, u, self.espaco)


class TimesFM25(_Base):
    """TimesFM 2.5 PyTorch em CPU. `pesos` = pasta local, arquivo .safetensors ou id do hub."""

    def __init__(self, contexto=512, lote=32, espaco="log", pesos=None, flip=None):
        super().__init__(contexto, lote, espaco)
        import timesfm
        self.pesos = pesos or os.environ.get("TFM_PESOS", HUB_25)
        self.flip = flip if flip is not None else os.environ.get("TFM_FLIP", "1") == "1"
        self.tfm = self._carregar(timesfm)
        self._compilado = None

    def _carregar(self, timesfm):
        cls = timesfm.TimesFM_2p5_200M_torch
        if os.path.exists(self.pesos):
            m = cls(torch_compile=False)
            m.load_checkpoint(self.pesos)  # pasta: só precisa de model.safetensors
            return m
        return cls.from_pretrained(self.pesos, torch_compile=False)

    def _compilar(self, horizonte):
        import timesfm
        hmax = 128 * ((horizonte + 127) // 128)
        if self._compilado != hmax:
            self.tfm.compile(timesfm.ForecastConfig(
                max_context=self.contexto, max_horizon=hmax, per_core_batch_size=self.lote,
                normalize_inputs=True, use_continuous_quantile_head=True,
                fix_quantile_crossing=True, force_flip_invariance=self.flip,
                infer_is_positive=False))
            self._compilado = hmax

    def _modelo(self, x, horizonte, covariaveis):
        if covariaveis is not None:
            raise ValueError("este lab não usa covariáveis no TimesFM 2.5")
        self._compilar(horizonte)
        _, q = self.tfm.forecast(horizon=horizonte, inputs=x)
        # colunas da saída: 0 = média da cabeça pontual, 1..9 = quantis 0,1..0,9 (5 = mediana)
        return q[..., 5].astype(np.float64), q[..., 1:10].astype(np.float64)


class TimesFM25Aleatorio(TimesFM25):
    """Mesma arquitetura com pesos ALEATÓRIOS: só testa o encanamento e mede velocidade."""

    def __init__(self, contexto=512, lote=32, espaco="log", flip=None):
        super().__init__(contexto, lote, espaco, pesos="aleatorio", flip=flip)

    def _carregar(self, timesfm):
        import torch
        torch.manual_seed(0)
        m = timesfm.TimesFM_2p5_200M_torch(torch_compile=False)
        m.model.eval()
        return m


class TimesFM3(_Base):
    """TimesFM 3.0 (opcional). `covariaveis`: lista de arrays [k, L] só do passado."""

    def __init__(self, contexto=512, lote=32, espaco="log", pesos=None, flip=None, aleatorio=False):
        super().__init__(contexto, lote, espaco)
        from timesfm3.torch.timesfm3_forecaster import (
            TimesFM3Forecaster, _ModelConfig, _make_torch_model)
        self.flip = flip if flip is not None else os.environ.get("TFM_FLIP", "1") == "1"
        if aleatorio:
            import torch
            torch.manual_seed(0)
            self.fc = TimesFM3Forecaster.__new__(TimesFM3Forecaster)
            self.fc.config = _ModelConfig(per_core_batch_size=lote, device="cpu")
            self.fc.device = torch.device("cpu")
            self.fc.model = _make_torch_model(self.fc.config).eval()
            self.pesos = "aleatorio"
        else:
            self.pesos = pesos or os.environ.get("TFM3_PESOS", HUB_30)
            self.fc = TimesFM3Forecaster.from_pretrained(self.pesos, device="cpu", per_core_batch_size=lote)

    def _modelo(self, x, horizonte, covariaveis):
        cov = None
        if covariaveis is not None:
            cov = [np.atleast_2d(k)[:, -len(xi):].astype(np.float32) for k, xi in zip(covariaveis, x)]
        saida = list(self.fc.predict_batch(
            x, horizon=horizonte, past_only_covariates=cov, return_quantiles=True,
            use_symmetric_averaging=self.flip, make_positive=False, sort_quantiles=True))
        q = np.stack([s.quantiles for s in saida]).astype(np.float64)
        return np.stack([s.forecast for s in saida]).astype(np.float64), q


def criar(nome, **kw):
    """nome: tfm25 | aleatorio | tfm3 | tfm3-aleatorio"""
    if nome == "tfm25":
        return TimesFM25(**kw)
    if nome == "aleatorio":
        return TimesFM25Aleatorio(**kw)
    if nome == "tfm3":
        return TimesFM3(**kw)
    if nome == "tfm3-aleatorio":
        return TimesFM3(aleatorio=True, **kw)
    raise ValueError(nome)


def prever(contextos, horizonte, modelo="tfm25", **kw):
    """Atalho de conveniência (carrega o modelo a cada chamada)."""
    return criar(modelo, **kw).prever(contextos, horizonte)
