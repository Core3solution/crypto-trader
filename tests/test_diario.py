import copy
import json
import random
import sqlite3
from datetime import datetime, timedelta, timezone

import pytest

from trader_core import backtest, risk
from trader_core.agente import diario
from trader_core.agente.tipos import Avaliacao, Execucao, Ficha, Sinal

from .conftest import make_bars
from .fakes import AGORA, cotacao

UTC = timezone.utc
CAPITAL_BRL, BRL_USDT = 500.0, 5.0


@pytest.fixture
def conta(con):
    diario.iniciar_conta(con, CAPITAL_BRL, BRL_USDT, "teste", AGORA)
    return con


def sinal(simbolo="BTCUSDT", candle_ts=AGORA - timedelta(days=1), max_barras=10):
    return Sinal(estrategia_id="e1", simbolo=simbolo, lado="long", tipo="major",
                 candle_ts=candle_ts, valido_ate=candle_ts + timedelta(days=2), fechamento=100.0,
                 stop=95.0, alvo=115.0, max_barras=max_barras, nota="", executavel=True)


def execucao(qtd, preco, em, taxa=0.0, lado="compra", simbolo="BTCUSDT", liquida=None):
    return Execucao(id_ordem="1", id_cliente="x", simbolo=simbolo, lado=lado, qtd=qtd,
                    qtd_liquida=qtd if liquida is None else liquida, preco_medio=preco,
                    taxa_usdt=taxa, em=em, estado="executada")


_seq = iter(range(10_000))


def abrir_aberto(con, em=AGORA, qtd=0.2, preco=100.0, taxa=0.02, simbolo="BTCUSDT"):
    n = next(_seq)
    tid = diario.abrir_trade(con, None, sinal(simbolo, em - timedelta(days=1, seconds=n)),
                             qtd, 1.0, f"ag-{n}", em)
    diario.confirmar_entrada(con, tid, execucao(qtd, preco, em, taxa, simbolo=simbolo), "lista-1")
    return tid


def ida_e_volta(con, pnl, em):
    """Trade sem taxa aberto e fechado em `em` com o pnl pedido."""
    tid = abrir_aberto(con, em=em, qtd=1.0, preco=50.0, taxa=0.0)
    diario.fechar_trade(con, tid, execucao(1.0, 50.0 + pnl, em, lado="venda"), "stop", None, None)
    return tid


def test_esquema_idempotente_e_cria_pasta(tmp_path):
    caminho = tmp_path / "journal" / "agente.sqlite"
    a = diario.abrir(caminho)
    diario.iniciar_conta(a, CAPITAL_BRL, BRL_USDT, "teste", AGORA)
    a.close()
    b = diario.abrir(caminho)
    tabelas = {r["name"] for r in b.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    assert {"conta", "propostas", "trades", "eventos"} <= tabelas
    assert b.execute("SELECT COUNT(*) FROM conta").fetchone()[0] == 1
    b.close()


def test_iniciar_conta_nao_sobrescreve(con):
    assert diario.iniciar_conta(con, 500, 5.0, "a", AGORA) == pytest.approx(100.0)
    assert diario.iniciar_conta(con, 9000, 4.0, "b", AGORA) == pytest.approx(100.0)
    r = con.execute("SELECT * FROM conta").fetchone()
    assert (r["capital_brl"], r["brl_por_usdt"], r["fonte_cotacao"]) == (500, 5.0, "a")


@pytest.mark.parametrize("cotacao_brl", [0, -5, float("nan"), float("inf")])
def test_iniciar_conta_recusa_cotacao_invalida(con, cotacao_brl):
    with pytest.raises(ValueError):
        diario.iniciar_conta(con, 500, cotacao_brl, "a", AGORA)


def test_estado_sem_conta_falha(con):
    with pytest.raises(ValueError):
        diario.estado_da_conta(con, AGORA, {})


def test_estado_sem_trades(conta):
    st = diario.estado_da_conta(conta, AGORA, {})
    assert (st.start_equity, st.equity, st.peak_equity, st.cash) == (100.0,) * 4
    assert st.open_positions == []
    assert (st.trades_today, st.pnl_today, st.pnl_week, st.consecutive_losses) == (0, 0.0, 0.0, 0)
    assert st.last_loss_at is None


def test_estado_com_um_aberto(conta):
    abrir_aberto(conta)
    st = diario.estado_da_conta(conta, AGORA, {"BTCUSDT": 110.0})
    assert st.cash == pytest.approx(100 - 20 - 0.02)
    assert st.equity == pytest.approx(st.cash + 22)
    assert st.open_positions == [("BTCUSDT", "major", pytest.approx(20.0))]
    assert st.trades_today == 1
    sem_preco = diario.estado_da_conta(conta, AGORA, {})
    assert sem_preco.equity == pytest.approx(sem_preco.cash + 20)


def test_enviando_conta_como_aberto(conta):
    diario.abrir_trade(conta, None, sinal("DOGEUSDT"), 0.2, 1.0, "ag-env", AGORA)
    st = diario.estado_da_conta(conta, AGORA, {})
    assert st.open_positions == [("DOGEUSDT", "meme", pytest.approx(20.0))]  # fechamento do sinal
    assert st.cash == pytest.approx(80.0)
    assert st.equity == pytest.approx(100.0)
    assert st.trades_today == 1


def test_fechar_um_ganho(conta):
    tid = abrir_aberto(conta)
    fim = AGORA + timedelta(hours=2)
    diario.fechar_trade(conta, tid, execucao(0.2, 110.0, fim, 0.022, "venda"), "alvo", 2.0, -0.5)
    t = diario.trades(conta, "fechado")[0]
    assert t["pnl"] == pytest.approx(2 - 0.042)
    assert t["r_multiplo"] == pytest.approx(2 - 0.042)
    assert t["taxas"] == pytest.approx(0.042)
    assert (t["saida_exec"], t["motivo_saida"], t["mfe_r"], t["mae_r"]) == (110.0, "alvo", 2.0, -0.5)
    assert t["fechado_em"] == "2026-12-22T02:05:00+00:00"
    st = diario.estado_da_conta(conta, fim, {})
    assert st.cash == pytest.approx(100 + 2 - 0.042) == pytest.approx(st.equity)
    assert st.pnl_today == st.pnl_week == pytest.approx(2 - 0.042)
    assert st.open_positions == [] and st.consecutive_losses == 0


def test_tres_perdas_e_ganho_zera(conta):
    for h in range(3):
        ida_e_volta(conta, -1.0, AGORA + timedelta(hours=h))
    st = diario.estado_da_conta(conta, AGORA + timedelta(hours=3), {})
    assert st.consecutive_losses == 3
    assert st.last_loss_at == AGORA + timedelta(hours=2)
    assert st.pnl_today == pytest.approx(-3.0)
    assert st.cash == pytest.approx(97.0)
    ida_e_volta(conta, 0.0, AGORA + timedelta(hours=4))  # empate não é perda
    st = diario.estado_da_conta(conta, AGORA + timedelta(hours=5), {})
    assert st.consecutive_losses == 0
    assert st.last_loss_at == AGORA + timedelta(hours=2)


def test_fechamentos_no_mesmo_instante_seguem_o_simbolo(conta):
    sol = abrir_aberto(conta, qtd=1.0, preco=50.0, taxa=0.0, simbolo="SOLUSDT")
    btc = abrir_aberto(conta, qtd=1.0, preco=50.0, taxa=0.0)
    diario.fechar_trade(conta, sol, execucao(1.0, 49.0, AGORA, lado="venda"), "stop", None, None)
    diario.fechar_trade(conta, btc, execucao(1.0, 51.0, AGORA, lado="venda"), "alvo", None, None)
    assert diario.estado_da_conta(conta, AGORA, {}).consecutive_losses == 1  # SOL vem depois de BTC


def test_virada_de_dia_e_de_semana(conta):
    domingo = datetime(2026, 12, 27, 23, 0, tzinfo=UTC)
    ida_e_volta(conta, -1.0, domingo - timedelta(days=1))  # sábado
    ida_e_volta(conta, -2.0, domingo)
    st = diario.estado_da_conta(conta, domingo + timedelta(minutes=30), {})
    assert (st.trades_today, st.pnl_today, st.pnl_week) == (1, -2.0, -3.0)
    segunda = domingo + timedelta(hours=1)
    st = diario.estado_da_conta(conta, segunda, {})
    assert (st.trades_today, st.pnl_today, st.pnl_week) == (0, 0.0, 0.0)
    assert st.consecutive_losses == 2
    # fuso diferente: 20h05 em UTC-4 é o mesmo instante que 00h05 UTC de segunda
    local = segunda.astimezone(timezone(timedelta(hours=-4)))
    assert diario.estado_da_conta(conta, local, {}).trades_today == 0


def test_pico_persiste_e_estado_nao_grava(tmp_path):
    caminho = tmp_path / "d.sqlite"
    a = diario.abrir(caminho)
    diario.iniciar_conta(a, 500, 5.0, "t", AGORA)
    abrir_aberto(a)
    antes = a.total_changes
    assert diario.estado_da_conta(a, AGORA, {"BTCUSDT": 200.0}).peak_equity > 100
    assert a.total_changes == antes
    assert diario.estado_da_conta(a, AGORA, {}).peak_equity == 100.0
    diario.atualizar_pico(a, 130.0)
    diario.atualizar_pico(a, 90.0)
    a.close()
    b = diario.abrir(caminho)
    assert diario.estado_da_conta(b, AGORA, {}).peak_equity == 130.0
    b.close()


def test_ja_operado_e_unique(conta):
    s = sinal()
    assert not diario.ja_operado(conta, "e1", "BTCUSDT", s.candle_ts)
    tid = diario.abrir_trade(conta, None, s, 0.2, 1.0, "ag-1", AGORA)
    assert diario.ja_operado(conta, "e1", "BTCUSDT", s.candle_ts)
    assert diario.ja_operado(conta, "e1", "BTCUSDT",
                             s.candle_ts.astimezone(timezone(timedelta(hours=-3))))
    assert not diario.ja_operado(conta, "e1", "ETHUSDT", s.candle_ts)
    with pytest.raises(sqlite3.IntegrityError):
        diario.abrir_trade(conta, None, s, 0.2, 1.0, "ag-2", AGORA)
    with pytest.raises(sqlite3.IntegrityError):
        diario.abrir_trade(conta, None, sinal("ETHUSDT"), 0.2, 1.0, "ag-1", AGORA)
    diario.cancelar_trade(conta, tid, "recusada")
    assert diario.ja_operado(conta, "e1", "BTCUSDT", s.candle_ts)  # cancelado também conta


def test_cancelado_nao_entra_no_estado(conta):
    tid = diario.abrir_trade(conta, None, sinal(), 0.2, 1.0, "ag-1", AGORA)
    diario.cancelar_trade(conta, tid, "ordem recusada")
    t = diario.trades(conta)[0]
    assert (t["estado"], t["motivo_saida"]) == ("cancelado", "ordem recusada")
    st = diario.estado_da_conta(conta, AGORA, {})
    assert (st.cash, st.trades_today, st.open_positions) == (100.0, 0, [])


def test_transicoes_invalidas(conta):
    tid = diario.abrir_trade(conta, None, sinal(), 0.2, 1.0, "ag-1", AGORA)
    venda = execucao(0.2, 100.0, AGORA, lado="venda")
    with pytest.raises(ValueError):
        diario.fechar_trade(conta, tid, venda, "stop", None, None)
    diario.confirmar_entrada(conta, tid, execucao(0.2, 101.0, AGORA, liquida=0.1998), None)
    t = diario.trades(conta, "aberto")[0]
    assert (t["entrada_exec"], t["qtd"], t["qtd_liquida"], t["id_protecao"]) == (101.0, 0.2, 0.1998, None)
    with pytest.raises(ValueError):
        diario.confirmar_entrada(conta, tid, venda, None)
    with pytest.raises(ValueError):
        diario.cancelar_trade(conta, tid, "x")
    diario.fechar_trade(conta, tid, venda, "stop", None, None)
    with pytest.raises(ValueError):
        diario.fechar_trade(conta, tid, venda, "stop", None, None)
    with pytest.raises(ValueError):
        diario.cancelar_trade(conta, 999, "x")


def test_data_sem_fuso_e_recusada(conta):
    with pytest.raises(ValueError):
        diario.estado_da_conta(conta, datetime(2026, 12, 22), {})
    with pytest.raises(ValueError):
        diario.registrar_evento(conta, "x", {}, datetime(2026, 12, 22))


def _avaliacao(criterio=None, com_sinal=True):
    s = sinal() if com_sinal else None
    ficha = Ficha(simbolo="BTCUSDT", tipo="major", cotacao=cotacao("BTCUSDT", 100.0), sinal=s,
                  entrada=100.01, stop=95.0, alvo=115.0, risco_unit=5.3, ganho_unit=14.7,
                  custo_ida_volta_pct=0.3, rr_liquido=2.7, p_acerto=0.45, ev_r=0.6, avisos=())
    sizing = risk.Sizing(0.19, 19.0, 1.0, "risk_per_trade_pct")
    veredito = risk.Verdict(criterio is None, [], sizing)
    return Avaliacao(ficha=ficha, estrategia_id="e1", eliminada_no_criterio=criterio,
                     motivos=() if criterio is None else ("motivo",), veredito=veredito)


@pytest.mark.parametrize("criterio,resultado",
                         [(None, "aprovada"), (1, "eliminada"), (3, "eliminada"), (4, "bloqueada")])
def test_registrar_avaliacao(conta, criterio, resultado):
    pid = diario.registrar_avaliacao(conta, _avaliacao(criterio), AGORA)
    r = conta.execute("SELECT * FROM propostas WHERE id=?", (pid,)).fetchone()
    assert (r["resultado"], r["criterio_eliminatorio"]) == (resultado, criterio)
    assert (r["entrada"], r["qtd"], r["notional"], r["perda_max"], r["decidido_por"]) == (
        100.01, 0.19, 19.0, 1.0, "risk_per_trade_pct")
    assert (r["lado"], r["candle_ts"]) == ("long", "2026-12-21T00:05:00+00:00")
    assert json.loads(r["motivos_json"]) == ([] if criterio is None else ["motivo"])


def test_trade_herda_entrada_e_p_da_proposta(conta):
    pid = diario.registrar_avaliacao(conta, _avaliacao(), AGORA)
    diario.abrir_trade(conta, pid, sinal(), 0.19, 1.0, f"ag-{pid}", AGORA)
    t = diario.trades(conta, "enviando")[0]
    assert (t["proposta_id"], t["entrada_planejada"], t["p_prevista"]) == (pid, 100.01, 0.45)
    assert (t["stop"], t["alvo"], t["max_barras"], t["risco_planejado"]) == (95.0, 115.0, 10, 1.0)


def test_avaliacao_sem_sinal_nem_veredito(conta):
    av = _avaliacao(1, com_sinal=False)
    av = Avaliacao(av.ficha, av.estrategia_id, 1, av.motivos, None)
    diario.registrar_avaliacao(conta, av, AGORA)
    r = conta.execute("SELECT * FROM propostas").fetchone()
    assert (r["lado"], r["candle_ts"], r["qtd"]) == (None, None, None)


def test_registrar_evento(conta):
    diario.registrar_evento(conta, "falha_oco", {"trade": 1, "quando": AGORA}, AGORA)
    r = conta.execute("SELECT * FROM eventos").fetchone()
    assert (r["tipo"], r["em"]) == ("falha_oco", "2026-12-22T00:05:00+00:00")
    assert json.loads(r["detalhe_json"])["trade"] == 1


class _Periodica:
    name = "periodica"

    def prepare(self, df):
        return df

    def signal(self, df, i):
        if i % 3:
            return None
        c = float(df["close"].iloc[i])
        return backtest.Signal(stop=c * 0.98, target=c * 1.05, max_bars=12)


def _passeio(semente, n=600):
    rnd = random.Random(semente)
    preco, linhas = 100.0, []
    for _ in range(n):
        o = preco
        preco = o * (1 + rnd.gauss(0, 0.012))
        linhas.append((o, max(o, preco) * 1.004, min(o, preco) * 0.996, preco))
    return make_bars(linhas)


def test_paridade_com_backtester(conta, limits, monkeypatch):
    """Repassa os trades do Backtester no diário e compara o estado barra a barra."""
    fotos = {}
    original = backtest.check_order

    def espiao(lim, st, ordem):
        fotos[(ordem.now, ordem.symbol)] = copy.deepcopy(st)
        return original(lim, st, ordem)

    monkeypatch.setattr(backtest, "check_order", espiao)
    dados = {"BTCUSDT": _passeio(1), "ETHUSDT": _passeio(2), "SOLUSDT": _passeio(3)}
    res = backtest.Backtester(limits, 100.0).run(dados, _Periodica())

    taxa = limits.fees["taker_pct"] / 100
    entradas = {(t.entry_time.to_pydatetime(), t.symbol): t for t in res.trades}
    saidas = {(t.exit_time.to_pydatetime(), t.symbol): t for t in res.trades
              if t.exit_reason != "fim dos dados"}
    linha = sorted((ts.to_pydatetime(), s, float(c))
                   for s, d in dados.items() for ts, c in zip(d["ts"], d["close"]))
    ids, ultimo, comparadas = {}, {}, []
    for ts, sym, fechamento in linha:
        if (ts, sym) in fotos:
            esperado = fotos[(ts, sym)]
            st = diario.estado_da_conta(conta, ts, ultimo)
            for campo in ("start_equity", "equity", "peak_equity", "cash", "pnl_today", "pnl_week"):
                assert getattr(st, campo) == pytest.approx(getattr(esperado, campo)), (campo, ts, sym)
            assert (st.trades_today, st.consecutive_losses, st.last_loss_at) == (
                esperado.trades_today, esperado.consecutive_losses, esperado.last_loss_at), (ts, sym)
            assert st.open_positions == [(s, k, pytest.approx(n)) for s, k, n in esperado.open_positions]
            comparadas.append(esperado)
        if t := entradas.get((ts, sym)):
            tid = diario.abrir_trade(conta, None, sinal(sym, ts - timedelta(hours=1)), t.qty,
                                     t.planned_risk, f"ag-{sym}-{ts.isoformat()}", ts)
            diario.confirmar_entrada(conta, tid, execucao(t.qty, t.entry_price, ts,
                                                          t.qty * t.entry_price * taxa), None)
            ids[(sym, t.entry_time)] = tid
        if t := saidas.get((ts, sym)):
            venda = execucao(t.qty, t.exit_price, ts, t.qty * t.exit_price * taxa, "venda")
            diario.fechar_trade(conta, ids[(sym, t.entry_time)], venda, t.exit_reason,
                                t.mfe_r, t.mae_r)
        ultimo[sym] = fechamento
        diario.atualizar_pico(conta, diario.estado_da_conta(conta, ts, ultimo).equity)

    # a amostra precisa exercitar o que interessa
    assert any(f.open_positions for f in comparadas)
    assert any(f.consecutive_losses >= 3 for f in comparadas)
    assert any(f.pnl_today for f in comparadas) and any(f.pnl_week for f in comparadas)
    assert any(t.pnl > 0 for t in res.trades) and any(t.pnl < 0 for t in res.trades)
    fechados = {r["id"]: r for r in diario.trades(conta, "fechado")}
    for t in res.trades:
        if t.exit_reason != "fim dos dados":
            r = fechados[ids[(t.symbol, t.entry_time)]]
            assert (r["pnl"], r["r_multiplo"]) == (pytest.approx(t.pnl), pytest.approx(t.r_multiple))


@pytest.mark.parametrize("taxa", [0.0001, 2.99, 10.01, 5000.0])
def test_iniciar_conta_recusa_cotacao_fora_da_faixa_sem_gravar(con, taxa):
    with pytest.raises(ValueError):
        diario.iniciar_conta(con, 500, taxa, "a", AGORA)
    assert con.execute("SELECT COUNT(*) FROM conta").fetchone()[0] == 0


@pytest.mark.parametrize("taxa", [3.0, 10.0])
def test_iniciar_conta_aceita_os_extremos_da_faixa(con, taxa):
    assert diario.iniciar_conta(con, 500, taxa, "a", AGORA) == pytest.approx(500 / taxa)


def test_id_cliente_muda_quando_o_diario_e_recriado(conta):
    outro = diario.abrir(":memory:")
    diario.iniciar_conta(outro, CAPITAL_BRL, BRL_USDT, "teste", AGORA + timedelta(milliseconds=1))
    assert diario.id_cliente(conta, 1) == f"ag{int(AGORA.timestamp() * 1000):x}-1"
    assert diario.id_cliente(conta, 1) != diario.id_cliente(outro, 1)
    outro.close()


def test_id_cliente_cabe_no_limite_da_corretora(conta):
    from trader_core import broker
    for sufixo in ("", "-p", "-p-alvo", "-p-stop", "-s", "-s5"):
        broker.CorretoraDemo._validar_id(diario.id_cliente(conta, 999_999_999) + sufixo)


def test_id_cliente_exige_conta(con):
    with pytest.raises(ValueError):
        diario.id_cliente(con, 1)


def _aberto_sem_id(con):
    tid = diario.abrir_trade(con, None, sinal(), 0.2, 1.0, "ag-x", AGORA)
    diario.confirmar_entrada(con, tid, execucao(0.2, 100.0, AGORA), None)
    return tid


def test_gravar_protecao(conta):
    tid = _aberto_sem_id(conta)
    diario.gravar_protecao(conta, tid, "lista-9")
    [t] = diario.trades(conta)
    assert (t["estado"], t["id_protecao"]) == ("aberto", "lista-9")
    with pytest.raises(ValueError):   # nunca troca o id que já existe
        diario.gravar_protecao(conta, tid, "lista-10")
    assert diario.trades(conta)[0]["id_protecao"] == "lista-9"


@pytest.mark.parametrize("valor", ["", None])
def test_gravar_protecao_recusa_id_vazio(conta, valor):
    with pytest.raises(ValueError):
        diario.gravar_protecao(conta, _aberto_sem_id(conta), valor)


def test_gravar_protecao_so_em_trade_aberto(conta):
    tid = diario.abrir_trade(conta, None, sinal(), 0.2, 1.0, "ag-y", AGORA)
    with pytest.raises(ValueError):
        diario.gravar_protecao(conta, tid, "lista-1")
    with pytest.raises(ValueError):
        diario.gravar_protecao(conta, 999, "lista-1")


def test_simbolos_abertos(conta):
    abrir_aberto(conta, simbolo="SOLUSDT")
    ida_e_volta(conta, 1.0, AGORA)
    diario.abrir_trade(conta, None, sinal("ETHUSDT"), 0.2, 1.0, "ag-z", AGORA)
    assert diario.simbolos_abertos(conta) == ["ETHUSDT", "SOLUSDT"]
