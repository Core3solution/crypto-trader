"""Registro de estratégias (config/estrategias.json) e critério de evidência.

Somente leitura: nada aqui muda `status`. Promover uma estratégia é edição manual do
JSON, com revisão. Qualquer coisa fora do formato esperado dá ValueError.
"""
from __future__ import annotations

import dataclasses
import json
import math
import re
from datetime import date
from pathlib import Path

import pandas as pd

from ..backtest import Strategy
from ..indicators import daily_regime
from ..strategies import STRATEGIES, RegimeFiltered, RegimeSwitch
from .tipos import EntradaEstrategia, EvidenciaEstrategia

_CAMINHO = Path(__file__).resolve().parents[2] / "config" / "estrategias.json"
_VERSAO = 1
_COMPOSICOES = ("simples", "regime_filtro", "regime_switch")
_STATUS = ("em_papel", "aprovada", "aposentada")
_LADOS = ("long",)  # conta à vista: não vende a descoberto
_PARAMETROS_INTERNOS = ("side", "name")  # decididos pela composição, não pelo JSON

_MIN_TRADES = 30
_MIN_PROFIT_FACTOR = 1.3
_MAX_DRAWDOWN_PCT = 15.0


def carregar(caminho: Path | str = _CAMINHO) -> list[EntradaEstrategia]:
    """Lê e valida o registro inteiro; uma entrada ruim invalida o arquivo."""
    try:
        texto = Path(caminho).read_text(encoding="utf-8")
        raiz = json.loads(texto, object_pairs_hook=_sem_chave_repetida)
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as erro:
        raise ValueError(f"não consegui ler o registro de estratégias ({type(erro).__name__})") from None

    _conferir_campos(raiz, ("versao", "estrategias"), "registro")
    if type(raiz["versao"]) is not int or raiz["versao"] != _VERSAO:
        raise ValueError(f"versao do registro não suportada (esperada {_VERSAO})")
    if not isinstance(raiz["estrategias"], list):
        raise ValueError("estrategias deve ser uma lista")

    entradas = [_ler_entrada(item) for item in raiz["estrategias"]]
    ids = [e.id for e in entradas]
    if len(ids) != len(set(ids)):
        raise ValueError("id de estratégia repetido no registro")
    return entradas


def tem_evidencia(e: EntradaEstrategia) -> tuple[bool, str]:
    """True só com os números mínimos E status "aprovada". O texto explica o 1º que falhou."""
    ev = e.evidencia
    if ev.trades_fora_amostra < _MIN_TRADES:
        return False, f"{ev.trades_fora_amostra} de {_MIN_TRADES} trades fora da amostra"
    # comparações "positivas": None e NaN reprovam
    if not (ev.expectativa_r is not None and ev.expectativa_r > 0):
        return False, "expectativa em R ausente ou não positiva"
    if not (ev.profit_factor is not None and ev.profit_factor >= _MIN_PROFIT_FACTOR):
        return False, f"profit factor ausente ou abaixo de {_MIN_PROFIT_FACTOR}"
    if not (ev.drawdown_max_pct is not None and ev.drawdown_max_pct < _MAX_DRAWDOWN_PCT):
        return False, f"drawdown máximo ausente ou a partir de {_MAX_DRAWDOWN_PCT:.0f}%"
    if e.status != "aprovada":
        return False, f"status é '{e.status}', não 'aprovada'"
    return True, "evidência aprovada"


def construir(e: EntradaEstrategia, btc: pd.DataFrame) -> Strategy:
    """Monta a estratégia como `paper.build_candidate`. `btc` define o regime."""
    fabrica = _fabrica(e.classe)
    if e.composicao == "simples":
        return fabrica(**e.parametros)
    if e.composicao == "regime_filtro":
        return RegimeFiltered(fabrica(**e.parametros), daily_regime(btc, e.regime_dias))
    if e.composicao == "regime_switch":
        return RegimeSwitch(fabrica(**e.parametros), fabrica(**e.parametros, side="short"),
                            daily_regime(btc, e.regime_dias))
    raise ValueError(f"composicao inválida: {e.composicao!r}")


# ---- validação -------------------------------------------------------------------------

def _sem_chave_repetida(pares: list[tuple[str, object]]) -> dict:
    d = dict(pares)
    if len(d) != len(pares):
        raise ValueError("chave repetida no registro de estratégias")
    return d


def _conferir_campos(obj: object, esperados: tuple[str, ...], onde: str) -> None:
    if not isinstance(obj, dict):
        raise ValueError(f"{onde}: esperado um objeto JSON")
    sobrando = sorted(set(obj) - set(esperados))
    if sobrando:
        raise ValueError(f"{onde}: campo desconhecido: {', '.join(sobrando)}")
    faltando = sorted(set(esperados) - set(obj))
    if faltando:
        raise ValueError(f"{onde}: campo faltando: {', '.join(faltando)}")


def _nomes(classe: type) -> tuple[str, ...]:
    return tuple(f.name for f in dataclasses.fields(classe))


def _texto(valor: object, campo: str) -> str:
    if not isinstance(valor, str) or not valor.strip():
        raise ValueError(f"{campo} deve ser um texto não vazio")
    return valor


def _data(valor: object, campo: str) -> str:
    if isinstance(valor, str) and re.fullmatch(r"\d{4}-\d{2}-\d{2}", valor):
        try:
            date.fromisoformat(valor)
            return valor
        except ValueError:
            pass
    raise ValueError(f"{campo} deve ser uma data AAAA-MM-DD")


def _inteiro(valor: object, campo: str) -> int:
    if type(valor) is not int or valor < 0:  # type(): bool não vale
        raise ValueError(f"{campo} deve ser um inteiro a partir de zero")
    return valor


def _numero(valor: object, campo: str, minimo: float = -math.inf,
            maximo: float = math.inf) -> float | None:
    if valor is None:
        return None
    if type(valor) not in (int, float) or not math.isfinite(valor) or not minimo <= valor <= maximo:
        raise ValueError(f"{campo} deve ser null ou um número válido")
    return float(valor)


def _fabrica(classe: object) -> type:
    if not isinstance(classe, str) or classe not in STRATEGIES:
        raise ValueError(f"classe desconhecida: {classe!r}")
    fabrica = STRATEGIES[classe]
    if hasattr(fabrica, "exit_signal"):
        raise ValueError(f"classe {classe!r} recusada: usa exit_signal (saída que a OCO não executa)")
    return fabrica


def _parametros(valor: object, fabrica: type) -> dict:
    if not isinstance(valor, dict):
        raise ValueError("parametros deve ser um objeto JSON")
    padroes = {f.name: f.default for f in dataclasses.fields(fabrica)
               if f.name not in _PARAMETROS_INTERNOS}
    for nome, v in valor.items():
        if nome not in padroes:
            raise ValueError(f"parâmetro desconhecido: {nome}")
        if nome == "max_bars" and v is None:
            continue
        aceitos = (int,) if type(padroes[nome]) is int else (int, float)
        if type(v) not in aceitos or not math.isfinite(v) or v <= 0:
            raise ValueError(f"parâmetro inválido: {nome}")
    return dict(valor)


def _simbolos(valor: object) -> tuple[str, ...]:
    if (not isinstance(valor, list) or not valor
            or not all(isinstance(s, str) and re.fullmatch(r"[A-Z0-9]{2,20}USDT", s) for s in valor)
            or len(valor) != len(set(valor))):
        raise ValueError("simbolos deve ser uma lista, sem repetição, no formato BTCUSDT")
    return tuple(valor)


def _ler_evidencia(obj: object) -> EvidenciaEstrategia:
    _conferir_campos(obj, _nomes(EvidenciaEstrategia), "evidencia")
    return EvidenciaEstrategia(
        tipo=_texto(obj["tipo"], "tipo"),
        onde=_texto(obj["onde"], "onde"),
        inicio=_data(obj["inicio"], "inicio"),
        trades_fora_amostra=_inteiro(obj["trades_fora_amostra"], "trades_fora_amostra"),
        expectativa_r=_numero(obj["expectativa_r"], "expectativa_r"),
        taxa_acerto=_numero(obj["taxa_acerto"], "taxa_acerto", 0.0, 1.0),
        profit_factor=_numero(obj["profit_factor"], "profit_factor", 0.0),
        drawdown_max_pct=_numero(obj["drawdown_max_pct"], "drawdown_max_pct", 0.0, 100.0),
        atualizado_em=_data(obj["atualizado_em"], "atualizado_em"))


def _ler_entrada(obj: object) -> EntradaEstrategia:
    _conferir_campos(obj, _nomes(EntradaEstrategia), "estratégia")
    fabrica = _fabrica(obj["classe"])

    intervalo = obj["intervalo"]
    if not isinstance(intervalo, str) or not re.fullmatch(r"[1-9]\d*[mhdw]", intervalo):
        raise ValueError(f"intervalo inválido: {intervalo!r}")

    composicao = obj["composicao"]
    if composicao not in _COMPOSICOES:
        raise ValueError(f"composicao inválida: {composicao!r}")
    if composicao == "regime_switch" and "side" not in _nomes(fabrica):
        raise ValueError(f"classe {obj['classe']!r} não tem lado short: não serve para regime_switch")

    regime_dias = _inteiro(obj["regime_dias"], "regime_dias")
    if (composicao == "simples") != (regime_dias == 0):
        raise ValueError("regime_dias deve ser 0 na composição simples e maior que 0 nas demais")

    lados = obj["lados_executaveis"]
    if lados != list(_LADOS):
        raise ValueError('lados_executaveis deve ser ["long"]: a conta à vista não vende a descoberto')

    if obj["status"] not in _STATUS:
        raise ValueError(f"status inválido: {obj['status']!r} (use {', '.join(_STATUS)})")

    return EntradaEstrategia(
        id=_texto(obj["id"], "id"),
        descricao=_texto(obj["descricao"], "descricao"),
        classe=obj["classe"],
        parametros=_parametros(obj["parametros"], fabrica),
        intervalo=intervalo,
        composicao=composicao,
        regime_dias=regime_dias,
        simbolos=_simbolos(obj["simbolos"]),
        historico_desde=_data(obj["historico_desde"], "historico_desde"),
        lados_executaveis=tuple(lados),
        status=obj["status"],
        evidencia=_ler_evidencia(obj["evidencia"]))
