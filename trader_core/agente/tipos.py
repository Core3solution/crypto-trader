"""Dataclasses e Protocol compartilhados pelo agente. Sem lógica."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Protocol, runtime_checkable

from .. import risk

TAXA_ESTIMADA = "taxa_estimada"  # `Execucao.estado` quando a corretora não informou a taxa


@dataclass(frozen=True)
class Cotacao:
    simbolo: str
    bid: float
    ask: float
    ultimo: float
    spread_pct: float
    volume_24h_usd: float
    fonte: str  # "demo"|"publica"
    em: datetime


@dataclass(frozen=True)
class Sinal:
    estrategia_id: str
    simbolo: str
    lado: str
    tipo: str
    candle_ts: datetime
    valido_ate: datetime
    fechamento: float
    stop: float
    alvo: float
    max_barras: int | None
    nota: str
    executavel: bool
    motivo_nao_executavel: str = ""
    atr: float | None = None


@dataclass(frozen=True)
class EvidenciaEstrategia:
    tipo: str
    onde: str
    inicio: str
    trades_fora_amostra: int
    expectativa_r: float | None
    taxa_acerto: float | None
    profit_factor: float | None
    drawdown_max_pct: float | None
    atualizado_em: str


@dataclass(frozen=True)
class EntradaEstrategia:
    id: str
    descricao: str
    classe: str
    parametros: dict
    intervalo: str
    composicao: str
    regime_dias: int
    simbolos: tuple[str, ...]
    historico_desde: str
    lados_executaveis: tuple[str, ...]
    status: str
    evidencia: EvidenciaEstrategia


@dataclass(frozen=True)
class Ficha:
    simbolo: str
    tipo: str
    cotacao: Cotacao
    sinal: Sinal | None
    entrada: float
    stop: float | None
    alvo: float | None
    risco_unit: float | None
    ganho_unit: float | None
    custo_ida_volta_pct: float
    rr_liquido: float | None
    p_acerto: float | None
    ev_r: float | None
    avisos: tuple[str, ...]


@dataclass(frozen=True)
class Avaliacao:
    ficha: Ficha
    estrategia_id: str
    eliminada_no_criterio: int | None  # None = aprovada nos 4
    motivos: tuple[str, ...]
    veredito: risk.Verdict | None


@dataclass(frozen=True)
class Execucao:
    id_ordem: str
    id_cliente: str
    simbolo: str
    lado: str
    qtd: float
    qtd_liquida: float
    preco_medio: float
    taxa_usdt: float
    em: datetime
    estado: str  # "executada"|TAXA_ESTIMADA


@dataclass(frozen=True)
class Protecao:
    id_lista: str
    qtd: float
    stop: float
    alvo: float


@dataclass(frozen=True)
class ResultadoExecucao:
    enviado: bool
    motivos: tuple[str, ...]
    avaliacao: Avaliacao | None
    trade_id: int | None
    entrada: Execucao | None
    protecao: Protecao | None


@runtime_checkable
class Corretora(Protocol):
    def cotar(self, simbolo: str) -> Cotacao: ...
    def arredondar_qtd(self, simbolo: str, qtd: float) -> float: ...  # sempre para baixo
    def notional_minimo(self, simbolo: str) -> float: ...
    def comprar_mercado(self, simbolo: str, qtd: float, id_cliente: str) -> Execucao: ...
    def proteger_oco(self, simbolo: str, qtd: float, stop: float, alvo: float,
                     id_cliente: str) -> Protecao: ...
    def buscar_protecao(self, simbolo: str, id_cliente: str) -> str | None:
        """id_lista da OCO em andamento com este id de cliente; None se não achou."""
        ...
    def consultar_protecao(self, simbolo: str, id_lista: str) -> tuple[str, Execucao | None]:
        """Estado: "aberta"|"stop"|"alvo"|"cancelada"."""
        ...
    def cancelar_protecao(self, simbolo: str, id_lista: str) -> None: ...
    def vender_mercado(self, simbolo: str, qtd: float, id_cliente: str) -> Execucao: ...
    def buscar_por_id_cliente(self, simbolo: str, id_cliente: str) -> Execucao | None: ...
