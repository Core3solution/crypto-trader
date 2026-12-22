"""Contexto macro para o agente: séries do BCB (SGS), regime do BTC e resumos de estudos.

Tudo que toca a rede recebe `get_json` (tipo `data.GetJson`), então os testes usam um falso.
Texto de estudo é DADO não confiável: é só lido e devolvido como string, nunca interpretado.
"""
from __future__ import annotations

import math
from datetime import timedelta, date, datetime, timezone
from pathlib import Path

import pandas as pd

from trader_core import indicators

BCB_URL = "https://api.bcb.gov.br/dados/serie/bcdata.sgs.{codigo}/dados/ultimos/{ultimos}"
BCB_URL_PERIODO = "https://api.bcb.gov.br/dados/serie/bcdata.sgs.{codigo}/dados"
SERIES = {"dolar": 1, "selic": 432, "ipca": 433}   # 1 = dólar; 432 = meta Selic; 433 = IPCA
ULTIMOS = 10   # o BCB recusa pedidos de mais de 20 observações
JANELA_DIAS = 45
REGIME_DIAS = 50


def _utc(agora: datetime) -> datetime:
    return agora.astimezone(timezone.utc) if agora.tzinfo else agora.replace(tzinfo=timezone.utc)


def serie_sgs(codigo: int, ultimos: int, get_json, hoje: date) -> list[tuple[date, float]]:
    """Últimas `ultimos` observações da série SGS `codigo`, em ordem crescente de data.

    Descarta datas posteriores a `hoje` e itens malformados. Resposta que não é lista levanta ValueError.
    """
    url = BCB_URL.format(codigo=codigo, ultimos=ultimos)
    resposta = get_json(url, {"formato": "json"})
    if not isinstance(resposta, list):
        raise ValueError("resposta do BCB fora do formato esperado")
    saida = _observacoes(resposta, hoje)
    if not saida and resposta:
        # A meta Selic (432) vem com semanas de datas futuras: as "últimas" podem ser todas
        # posteriores a hoje. Nesse caso pede o período que termina hoje.
        periodo = get_json(BCB_URL_PERIODO.format(codigo=codigo), {
            "formato": "json",
            "dataInicial": (hoje - timedelta(days=JANELA_DIAS)).strftime("%d/%m/%Y"),
            "dataFinal": hoje.strftime("%d/%m/%Y"),
        })
        if not isinstance(periodo, list):
            raise ValueError("resposta do BCB fora do formato esperado")
        saida = _observacoes(periodo, hoje)[-ultimos:]
    return saida


def _observacoes(resposta: list, hoje: date) -> list[tuple[date, float]]:
    saida: list[tuple[date, float]] = []
    for item in resposta:
        try:
            data = datetime.strptime(item["data"], "%d/%m/%Y").date()
            valor = float(str(item["valor"]).replace(",", "."))
        except (KeyError, TypeError, ValueError):
            continue
        if not math.isfinite(valor) or data > hoje:
            continue
        saida.append((data, valor))
    saida.sort(key=lambda par: par[0])
    return saida


def _ultimo_valor(get_json, codigo: int, hoje: date) -> dict:
    try:
        observacoes = serie_sgs(codigo, ULTIMOS, get_json, hoje)
    except Exception as exc:  # noqa: BLE001 - uma série que falha não derruba as outras
        return {"indisponivel": f"{type(exc).__name__}: série do BCB indisponível no momento"}
    if not observacoes:
        return {"indisponivel": "sem dados válidos na série do BCB"}
    data, valor = observacoes[-1]
    return {"valor": valor, "data": data.isoformat()}


def _regime_btc(btc: pd.DataFrame, agora: datetime) -> dict:
    """Regime diário do BTC usando só candles até `agora` (sem olhar o futuro)."""
    if btc is None or btc.empty:
        return {"indisponivel": "sem candles do BTC"}
    ts_agora = pd.Timestamp(_utc(agora))
    ate = btc[btc["ts"] <= ts_agora]
    diario = ate.set_index("ts")["close"].resample("1D").last().dropna()
    completos = diario[diario.index < ts_agora.floor("1D")]
    if len(completos) < REGIME_DIAS:
        return {"indisponivel": f"menos de {REGIME_DIAS} dias completos de candles do BTC"}
    valor = indicators.daily_regime(ate, REGIME_DIAS).asof(ts_agora)
    if pd.isna(valor):
        return {"indisponivel": f"regime do BTC sem valor para {REGIME_DIAS} dias"}
    return {"alta": bool(valor), "dias": REGIME_DIAS}


def ler_estudos(dir_estudos: Path | None, limite_bytes: int = 20000, max_arquivos: int = 10) -> list[dict]:
    """Lê `.md` da pasta e subpastas, só em modo leitura.

    Recusa qualquer arquivo cujo caminho real saia da pasta (symlink para fora). Pasta None ou
    inexistente devolve lista vazia. `confiavel` é sempre False.
    """
    if dir_estudos is None:
        return []
    base = Path(dir_estudos)
    if not base.is_dir():
        return []
    base_real = base.resolve()
    saida: list[dict] = []
    for caminho in sorted(base.rglob("*.md")):
        if len(saida) >= max_arquivos:
            break
        try:
            real = caminho.resolve()
            if not real.is_relative_to(base_real) or not real.is_file():
                continue
            with open(real, "rb") as arq:
                bruto = arq.read(limite_bytes)
        except OSError:
            continue
        saida.append({
            "arquivo": caminho.relative_to(base).as_posix(),
            "texto": bruto.decode("utf-8", errors="replace"),
            "confiavel": False,
        })
    return saida


def panorama(get_json, btc: pd.DataFrame, agora: datetime, dir_estudos: Path | None) -> dict:
    """Panorama macro para o agente. Cada parte falha sozinha, sem derrubar as demais."""
    hoje = _utc(agora).date()
    return {
        "dolar": _ultimo_valor(get_json, SERIES["dolar"], hoje),
        "selic": _ultimo_valor(get_json, SERIES["selic"], hoje),
        "ipca": _ultimo_valor(get_json, SERIES["ipca"], hoje),
        "regime_btc": _regime_btc(btc, agora),
        "estudos": ler_estudos(dir_estudos),
        "em": agora.isoformat(),
    }
