"""Registro de estratégias e critério de evidência (T2)."""
import copy
import dataclasses
import json
from pathlib import Path

import pandas as pd
import pytest

from trader_core import paper
from trader_core.agente import registro
from trader_core.synthetic import synthetic_bars

ROOT = Path(__file__).resolve().parents[1]
REAL = ROOT / "config" / "estrategias.json"


@pytest.fixture
def dados():
    return json.loads(REAL.read_text(encoding="utf-8"))


def _gravar(tmp_path, conteudo):
    caminho = tmp_path / "estrategias.json"
    texto = conteudo if isinstance(conteudo, str) else json.dumps(conteudo)
    caminho.write_text(texto, encoding="utf-8")
    return caminho


def _com(dados, **campos):
    d = copy.deepcopy(dados)
    d["estrategias"][0].update(campos)
    return d


def _com_evidencia(dados, **campos):
    d = copy.deepcopy(dados)
    d["estrategias"][0]["evidencia"].update(campos)
    return d


def _trocar_evidencia(entrada, **campos):
    return dataclasses.replace(entrada, evidencia=dataclasses.replace(entrada.evidencia, **campos))


def test_json_real_carrega_e_bate_com_a_candidata():
    [e] = registro.carregar()
    c = paper.CANDIDATE
    assert e.id == "rompimento_diario_regime_btc"
    assert e.classe == c["strategy"]
    assert e.parametros == {}
    assert e.intervalo == c["interval"]
    assert e.composicao == "regime_switch"
    assert e.regime_dias == c["regime"]
    assert e.simbolos == tuple(c["symbols"])
    assert e.historico_desde == c["history_since"]
    assert e.lados_executaveis == ("long",)
    assert e.status == "em_papel"
    assert e.evidencia.tipo == "papel"
    assert e.evidencia.inicio == c["start"]
    assert e.evidencia.trades_fora_amostra == 0
    assert e.evidencia.expectativa_r is None


def test_json_real_nao_tem_evidencia():
    [e] = registro.carregar(REAL)
    ok, motivo = registro.tem_evidencia(e)
    assert ok is False
    assert motivo.startswith("0 de 30 ")


def test_evidencia_completa_e_aprovada_passa(entrada_aprovada):
    assert registro.tem_evidencia(entrada_aprovada)[0] is True


@pytest.mark.parametrize("campos", [
    {"trades_fora_amostra": 29},
    {"expectativa_r": None}, {"expectativa_r": 0.0}, {"expectativa_r": float("nan")},
    {"profit_factor": None}, {"profit_factor": 1.29}, {"profit_factor": float("nan")},
    {"drawdown_max_pct": None}, {"drawdown_max_pct": 15.0}, {"drawdown_max_pct": float("nan")},
])
def test_aprovada_sem_numeros_nao_passa(entrada_aprovada, campos):
    ok, motivo = registro.tem_evidencia(_trocar_evidencia(entrada_aprovada, **campos))
    assert ok is False and motivo


def test_limites_exatos_passam(entrada_aprovada):
    e = _trocar_evidencia(entrada_aprovada, trades_fora_amostra=30, profit_factor=1.3,
                          drawdown_max_pct=14.99)
    assert registro.tem_evidencia(e)[0] is True


def test_numeros_bons_sem_status_aprovada_nao_passam(entrada_aprovada):
    ok, motivo = registro.tem_evidencia(dataclasses.replace(entrada_aprovada, status="em_papel"))
    assert ok is False and "em_papel" in motivo


@pytest.mark.parametrize("mudanca, trecho", [
    (lambda d: _com(d, classe="martingale"), "classe"),
    (lambda d: _com(d, composicao="outra"), "composicao"),
    (lambda d: _com(d, status="liberada"), "status"),
    (lambda d: _com(d, intervalo="1x"), "intervalo"),
    (lambda d: _com(d, extra=1), "desconhecido"),
    (lambda d: _com_evidencia(d, extra=1), "desconhecido"),
    (lambda d: {**d, "extra": 1}, "desconhecido"),
    (lambda d: {**d, "versao": 2}, "versao"),
    (lambda d: _com(d, parametros={"alavancagem": 5}), "desconhecido"),
    (lambda d: _com(d, parametros={"side": "short"}), "desconhecido"),
    (lambda d: _com(d, parametros={"lookback": "20"}), "lookback"),
    (lambda d: _com(d, parametros={"lookback": 0}), "lookback"),
    (lambda d: _com(d, lados_executaveis=["long", "short"]), "lados_executaveis"),
    (lambda d: _com(d, simbolos=[]), "simbolos"),
    (lambda d: _com(d, simbolos=["BTC/USDT"]), "simbolos"),
    (lambda d: _com(d, simbolos=["BTCUSDT", "BTCUSDT"]), "simbolos"),
    (lambda d: _com(d, regime_dias=0), "regime_dias"),
    (lambda d: _com(d, composicao="simples"), "regime_dias"),
    (lambda d: _com(d, classe="pullback"), "short"),
    (lambda d: _com(d, historico_desde="01/01/2023"), "historico_desde"),
    (lambda d: _com_evidencia(d, trades_fora_amostra=-1), "trades_fora_amostra"),
    (lambda d: _com_evidencia(d, trades_fora_amostra=True), "trades_fora_amostra"),
    (lambda d: _com_evidencia(d, profit_factor="1.5"), "profit_factor"),
    (lambda d: _com_evidencia(d, taxa_acerto=55), "taxa_acerto"),
    (lambda d: _com_evidencia(d, drawdown_max_pct=-1), "drawdown_max_pct"),
    (lambda d: {**d, "estrategias": d["estrategias"] * 2}, "repetido"),
])
def test_validacao_estrita(tmp_path, dados, mudanca, trecho):
    with pytest.raises(ValueError, match=trecho):
        registro.carregar(_gravar(tmp_path, mudanca(dados)))


@pytest.mark.parametrize("onde", ["entrada", "evidencia"])
def test_campo_faltando_da_erro(tmp_path, dados, onde):
    alvo = dados["estrategias"][0]
    if onde == "entrada":
        del alvo["status"]
    else:
        del alvo["evidencia"]["profit_factor"]
    with pytest.raises(ValueError, match="faltando"):
        registro.carregar(_gravar(tmp_path, dados))


def test_estrategia_com_exit_signal_e_recusada(tmp_path, dados, entrada_aprovada):
    with pytest.raises(ValueError, match="exit_signal"):
        registro.carregar(_gravar(tmp_path, _com(dados, classe="trend")))
    with pytest.raises(ValueError, match="exit_signal"):
        registro.construir(dataclasses.replace(entrada_aprovada, classe="trend"),
                           synthetic_bars(100))


@pytest.mark.parametrize("texto", [
    "{", "[]",
    '{"versao": 1, "estrategias": [], "versao": 1}',
    '{"versao": 1, "estrategias": {}}',
])
def test_json_malformado_da_erro(tmp_path, texto):
    with pytest.raises(ValueError):
        registro.carregar(_gravar(tmp_path, texto))


def test_numero_nao_finito_da_erro(tmp_path, dados):
    texto = json.dumps(_com_evidencia(dados, profit_factor=float("inf")))
    with pytest.raises(ValueError, match="profit_factor"):
        registro.carregar(_gravar(tmp_path, texto))


def test_arquivo_ausente_da_erro(tmp_path):
    with pytest.raises(ValueError, match="FileNotFoundError"):
        registro.carregar(tmp_path / "nao_existe.json")


def _sinais(estrategia, df):
    d = estrategia.prepare(df.copy())
    return [estrategia.signal(d, i) for i in range(len(d))]


def test_construir_gera_os_mesmos_sinais_da_candidata():
    [e] = registro.carregar()
    btc = synthetic_bars(12000, seed=0)
    lados = set()
    for semente in (1, 2, 3):
        df = synthetic_bars(12000, seed=semente)
        esperado = _sinais(paper.build_candidate(btc), df)
        assert _sinais(registro.construir(e, btc), df) == esperado
        lados |= {s.side for s in esperado if s is not None}
    assert lados == {"long", "short"}


def test_construir_respeita_composicao_e_parametros(entrada_aprovada):
    btc = synthetic_bars(100)
    simples = registro.construir(dataclasses.replace(
        entrada_aprovada, composicao="simples", regime_dias=0, parametros={"lookback": 10}), btc)
    assert (type(simples).__name__, simples.lookback) == ("Breakout", 10)
    filtro = registro.construir(dataclasses.replace(
        entrada_aprovada, composicao="regime_filtro"), btc)
    assert type(filtro).__name__ == "RegimeFiltered" and filtro.bear is False
    assert isinstance(filtro.regime, pd.Series)


@pytest.mark.parametrize("campos", [{"classe": "x"}, {"composicao": "x"}])
def test_construir_recusa_entrada_invalida(entrada_aprovada, campos):
    with pytest.raises(ValueError):
        registro.construir(dataclasses.replace(entrada_aprovada, **campos), synthetic_bars(100))


def test_nao_existe_funcao_que_mude_status():
    publicas = {n for n, v in vars(registro).items()
                if not n.startswith("_") and callable(v) and getattr(v, "__module__", "") == registro.__name__}
    assert publicas == {"carregar", "tem_evidencia", "construir"}
