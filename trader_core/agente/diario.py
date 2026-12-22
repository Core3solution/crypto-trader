"""Diário do agente em SQLite e reconstrução do `risk.AccountState`.

Datas gravadas em ISO-8601 UTC (`2026-12-22T00:05:00+00:00`); valores em USDT.
O patrimônio vem só daqui, nunca do saldo da corretora. `estado_da_conta` segue
as mesmas regras do `Backtester`.
"""
from __future__ import annotations

import json
import math
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

from .. import risk
from ..backtest import kind_of
from .tipos import Avaliacao, Execucao, Sinal

ROOT = Path(__file__).resolve().parents[2]

# Faixa plausível do dólar: a cotação define o capital em USDT e, com ele, o tamanho das ordens.
BRL_POR_USDT_MIN = 3.0
BRL_POR_USDT_MAX = 10.0

_ESQUEMA = """
CREATE TABLE IF NOT EXISTS conta (
    id INTEGER PRIMARY KEY CHECK (id = 1),
    criado_em TEXT NOT NULL,
    capital_brl REAL NOT NULL,
    brl_por_usdt REAL NOT NULL,
    fonte_cotacao TEXT NOT NULL,
    capital_usdt REAL NOT NULL,
    pico_equity REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS propostas (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    em TEXT NOT NULL,
    estrategia_id TEXT NOT NULL,
    simbolo TEXT NOT NULL,
    tipo TEXT NOT NULL,
    lado TEXT,
    candle_ts TEXT,
    entrada REAL,
    stop REAL,
    alvo REAL,
    spread_pct REAL,
    volume_24h_usd REAL,
    rr_liquido REAL,
    p_acerto REAL,
    ev_r REAL,
    qtd REAL,
    notional REAL,
    perda_max REAL,
    decidido_por TEXT,
    resultado TEXT NOT NULL CHECK (resultado IN ('aprovada', 'eliminada', 'bloqueada')),
    criterio_eliminatorio INTEGER,
    motivos_json TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS trades (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    proposta_id INTEGER REFERENCES propostas (id),
    estrategia_id TEXT NOT NULL,
    simbolo TEXT NOT NULL,
    tipo TEXT NOT NULL,
    lado TEXT NOT NULL,
    candle_ts TEXT NOT NULL,
    id_cliente TEXT NOT NULL UNIQUE,
    estado TEXT NOT NULL CHECK (estado IN ('enviando', 'aberto', 'fechado', 'cancelado')),
    aberto_em TEXT NOT NULL,
    entrada_planejada REAL NOT NULL,
    entrada_exec REAL,
    qtd REAL NOT NULL,
    qtd_liquida REAL,
    stop REAL NOT NULL,
    alvo REAL NOT NULL,
    max_barras INTEGER,
    risco_planejado REAL NOT NULL,
    taxas REAL NOT NULL DEFAULT 0,
    id_protecao TEXT,
    fechado_em TEXT,
    saida_exec REAL,
    motivo_saida TEXT,
    pnl REAL,
    r_multiplo REAL,
    mfe_r REAL,
    mae_r REAL,
    p_prevista REAL,
    regime_btc TEXT,
    UNIQUE (estrategia_id, simbolo, candle_ts)
);
CREATE TABLE IF NOT EXISTS eventos (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    em TEXT NOT NULL,
    tipo TEXT NOT NULL,
    detalhe_json TEXT NOT NULL
);
"""


def _utc(momento: datetime) -> datetime:
    if momento.tzinfo is None:
        raise ValueError("data sem fuso horário")
    return momento.astimezone(timezone.utc)


def _iso(momento: datetime) -> str:
    return _utc(momento).isoformat()


def abrir(caminho: Path | str = ROOT / "journal" / "agente.sqlite") -> sqlite3.Connection:
    """Abre o diário, criando pasta e esquema se preciso. Aceita ":memory:"."""
    if str(caminho) != ":memory:":
        Path(caminho).parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(caminho)
    con.row_factory = sqlite3.Row
    con.executescript(_ESQUEMA)
    return con


def _conta(con: sqlite3.Connection) -> sqlite3.Row:
    conta = con.execute("SELECT * FROM conta WHERE id = 1").fetchone()
    if conta is None:
        raise ValueError("conta não iniciada no diário")
    return conta


def iniciar_conta(con: sqlite3.Connection, capital_brl: float, brl_por_usdt: float, fonte: str,
                  agora: datetime) -> float:
    """Congela capital e cotação na primeira vez; depois devolve o capital já gravado."""
    atual = con.execute("SELECT capital_usdt FROM conta WHERE id = 1").fetchone()
    if atual is not None:
        return atual["capital_usdt"]
    if not all(math.isfinite(v) and v > 0 for v in (capital_brl, brl_por_usdt)):
        raise ValueError("capital e cotação precisam ser números positivos")
    if not BRL_POR_USDT_MIN <= brl_por_usdt <= BRL_POR_USDT_MAX:
        raise ValueError(f"cotação do dólar fora da faixa de {BRL_POR_USDT_MIN} a {BRL_POR_USDT_MAX}")
    capital = capital_brl / brl_por_usdt
    with con:
        con.execute("INSERT INTO conta VALUES (1, ?, ?, ?, ?, ?, ?)",
                    (_iso(agora), capital_brl, brl_por_usdt, fonte, capital, capital))
    return capital


def id_cliente(con: sqlite3.Connection, proposta_id: int) -> str:
    """Id da ordem de compra, único entre diários.

    Leva o instante de criação da conta: um diário recriado recomeça as propostas em 1 e, sem
    isso, adotaria ordens antigas da corretora. Com os sufixos da saída e da OCO, cabe nos 36
    caracteres da Binance.
    """
    criada = datetime.fromisoformat(_conta(con)["criado_em"])
    return f"ag{int(criada.timestamp() * 1000):x}-{proposta_id}"


def _inserir(con: sqlite3.Connection, tabela: str, campos: dict) -> int:
    colunas = ", ".join(campos)
    marcas = ", ".join("?" * len(campos))
    with con:
        cur = con.execute(f"INSERT INTO {tabela} ({colunas}) VALUES ({marcas})", tuple(campos.values()))
    return cur.lastrowid


def registrar_avaliacao(con: sqlite3.Connection, av: Avaliacao, agora: datetime) -> int:
    """Grava a proposta. Resultado "bloqueada" é o risk gate (critério 4)."""
    f, s = av.ficha, av.ficha.sinal
    sizing = av.veredito.sizing if av.veredito else None
    criterio = av.eliminada_no_criterio
    resultado = "aprovada" if criterio is None else "bloqueada" if criterio == 4 else "eliminada"
    return _inserir(con, "propostas", {
        "em": _iso(agora), "estrategia_id": av.estrategia_id, "simbolo": f.simbolo, "tipo": f.tipo,
        "lado": s.lado if s else None, "candle_ts": _iso(s.candle_ts) if s else None,
        "entrada": f.entrada, "stop": f.stop, "alvo": f.alvo,
        "spread_pct": f.cotacao.spread_pct, "volume_24h_usd": f.cotacao.volume_24h_usd,
        "rr_liquido": f.rr_liquido, "p_acerto": f.p_acerto, "ev_r": f.ev_r,
        "qtd": sizing.qty if sizing else None, "notional": sizing.notional if sizing else None,
        "perda_max": sizing.max_loss if sizing else None,
        "decidido_por": sizing.decided_by if sizing else None,
        "resultado": resultado, "criterio_eliminatorio": criterio,
        "motivos_json": json.dumps(list(av.motivos), ensure_ascii=False),
    })


def abrir_trade(con: sqlite3.Connection, proposta_id: int | None, sinal: Sinal, qtd: float,
                risco_planejado: float, id_cliente: str, agora: datetime) -> int:
    """Grava o trade como "enviando", antes de a ordem sair.

    `entrada_planejada` e `p_prevista` vêm da proposta; sem ela, usa o fechamento do sinal.
    Sinal repetido ou `id_cliente` repetido levanta `sqlite3.IntegrityError`.
    """
    proposta = con.execute("SELECT entrada, p_acerto FROM propostas WHERE id = ?",
                           (proposta_id,)).fetchone()
    return _inserir(con, "trades", {
        "proposta_id": proposta_id, "estrategia_id": sinal.estrategia_id, "simbolo": sinal.simbolo,
        "tipo": kind_of(sinal.simbolo), "lado": sinal.lado, "candle_ts": _iso(sinal.candle_ts),
        "id_cliente": id_cliente, "estado": "enviando", "aberto_em": _iso(agora),
        "entrada_planejada": proposta["entrada"] if proposta else sinal.fechamento,
        "qtd": qtd, "stop": sinal.stop, "alvo": sinal.alvo, "max_barras": sinal.max_barras,
        "risco_planejado": risco_planejado,
        "p_prevista": proposta["p_acerto"] if proposta else None,
    })


def _trade_em(con: sqlite3.Connection, trade_id: int, estado: str) -> sqlite3.Row:
    trade = con.execute("SELECT * FROM trades WHERE id = ?", (trade_id,)).fetchone()
    if trade is None:
        raise ValueError(f"trade {trade_id} não existe")
    if trade["estado"] != estado:
        raise ValueError(f"trade {trade_id} está '{trade['estado']}', esperado '{estado}'")
    return trade


def _atualizar_trade(con: sqlite3.Connection, trade_id: int, campos: dict) -> None:
    atribuicoes = ", ".join(f"{c} = ?" for c in campos)
    with con:
        con.execute(f"UPDATE trades SET {atribuicoes} WHERE id = ?", (*campos.values(), trade_id))


def confirmar_entrada(con: sqlite3.Connection, trade_id: int, ex: Execucao,
                      id_protecao: str | None) -> None:
    """"enviando" -> "aberto". `qtd` é a bruta comprada; `qtd_liquida`, a que dá para vender."""
    _trade_em(con, trade_id, "enviando")
    _atualizar_trade(con, trade_id, {
        "estado": "aberto", "aberto_em": _iso(ex.em), "entrada_exec": ex.preco_medio,
        "qtd": ex.qtd, "qtd_liquida": ex.qtd_liquida, "taxas": ex.taxa_usdt,
        "id_protecao": id_protecao,
    })


def gravar_protecao(con: sqlite3.Connection, trade_id: int, id_protecao: str) -> None:
    """Grava o id da OCO achada na corretora. Só em trade "aberto" que ainda não tem um."""
    if _trade_em(con, trade_id, "aberto")["id_protecao"] is not None:
        raise ValueError(f"trade {trade_id} já tem proteção")
    if not id_protecao:
        raise ValueError("id da proteção vazio")
    _atualizar_trade(con, trade_id, {"id_protecao": id_protecao})


def fechar_trade(con: sqlite3.Connection, trade_id: int, ex: Execucao, motivo: str,
                 mfe_r: float | None, mae_r: float | None) -> None:
    """"aberto" -> "fechado". pnl = qtd × (saída − entrada) − taxas, como no backtest."""
    t = _trade_em(con, trade_id, "aberto")
    taxas = t["taxas"] + ex.taxa_usdt
    pnl = t["qtd"] * (ex.preco_medio - t["entrada_exec"]) - taxas
    _atualizar_trade(con, trade_id, {
        "estado": "fechado", "fechado_em": _iso(ex.em), "saida_exec": ex.preco_medio,
        "motivo_saida": motivo, "taxas": taxas, "pnl": pnl,
        "r_multiplo": pnl / t["risco_planejado"] if t["risco_planejado"] else 0.0,
        "mfe_r": mfe_r, "mae_r": mae_r,
    })


def cancelar_trade(con: sqlite3.Connection, trade_id: int, motivo: str) -> None:
    """"enviando" -> "cancelado": a ordem nunca foi executada."""
    _trade_em(con, trade_id, "enviando")
    _atualizar_trade(con, trade_id, {"estado": "cancelado", "motivo_saida": motivo})


def trades(con: sqlite3.Connection, estado: str | None = None) -> list[sqlite3.Row]:
    """Linhas da tabela `trades`, na ordem de criação."""
    if estado is None:
        return con.execute("SELECT * FROM trades ORDER BY id").fetchall()
    return con.execute("SELECT * FROM trades WHERE estado = ? ORDER BY id", (estado,)).fetchall()


def simbolos_abertos(con: sqlite3.Connection) -> list[str]:
    """Símbolos com posição: os mesmos trades que `estado_da_conta` conta como abertos."""
    return sorted({t["simbolo"] for e in ("enviando", "aberto") for t in trades(con, e)})


def ja_operado(con: sqlite3.Connection, estrategia_id: str, simbolo: str,
               candle_ts: datetime) -> bool:
    """Vale em qualquer estado, inclusive cancelado: um sinal só é tentado uma vez."""
    return con.execute(
        "SELECT 1 FROM trades WHERE estrategia_id = ? AND simbolo = ? AND candle_ts = ?",
        (estrategia_id, simbolo, _iso(candle_ts))).fetchone() is not None


def registrar_evento(con: sqlite3.Connection, tipo: str, detalhe: dict, agora: datetime) -> None:
    _inserir(con, "eventos", {
        "em": _iso(agora), "tipo": tipo,
        "detalhe_json": json.dumps(detalhe, ensure_ascii=False, default=str),
    })


def estado_da_conta(con: sqlite3.Connection, agora: datetime,
                    precos: dict[str, float]) -> risk.AccountState:
    """Reconstrói o estado a partir do diário, sem gravar nada."""
    conta = _conta(con)
    hoje = _utc(agora).date()
    semana = hoje.isocalendar()[:2]
    st = risk.AccountState(start_equity=conta["capital_usdt"], equity=0.0, peak_equity=0.0,
                           cash=conta["capital_usdt"])

    valor_abertos = 0.0
    for t in trades(con):
        if t["estado"] == "cancelado":
            continue
        if datetime.fromisoformat(t["aberto_em"]).date() == hoje:
            st.trades_today += 1
        if t["estado"] == "fechado":
            continue
        preco = t["entrada_exec"] if t["entrada_exec"] is not None else t["entrada_planejada"]
        notional = t["qtd"] * preco
        st.cash -= notional + t["taxas"]
        valor_abertos += t["qtd"] * precos.get(t["simbolo"], preco)
        st.open_positions.append((t["simbolo"], t["tipo"], notional))

    # empate de horário: ordem por símbolo, como a linha do tempo do backtest
    for t in con.execute("SELECT pnl, fechado_em FROM trades WHERE estado = 'fechado' "
                         "ORDER BY fechado_em, simbolo, id"):
        quando = datetime.fromisoformat(t["fechado_em"])
        st.cash += t["pnl"]
        if quando.date() == hoje:
            st.pnl_today += t["pnl"]
        if quando.date().isocalendar()[:2] == semana:
            st.pnl_week += t["pnl"]
        if t["pnl"] < 0:
            st.consecutive_losses += 1
            st.last_loss_at = quando
        else:
            st.consecutive_losses = 0

    st.equity = st.cash + valor_abertos
    st.peak_equity = max(conta["pico_equity"], st.equity)
    return st


def atualizar_pico(con: sqlite3.Connection, equity: float) -> None:
    """O pico só sobe."""
    with con:
        con.execute("UPDATE conta SET pico_equity = MAX(pico_equity, ?) WHERE id = 1", (equity,))
