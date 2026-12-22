"""Execução na demo, só com `CorretoraFalsa`: nenhum teste toca a rede."""
import dataclasses
import inspect
import json
import sqlite3
from datetime import timedelta

import pandas as pd
import pytest

from trader_core import risk
from trader_core.agente import diario, execucao, selecao, trava
from trader_core.broker import ErroCorretora
from trader_core.limits import load_limits

from .conftest import ROOT, make_bars
from .fakes import AGORA, CorretoraFalsa, cotacao

DIA = timedelta(days=1)
ULTIMO = AGORA.replace(hour=0, minute=0) - DIA
N = 260
S = "ETHUSDT"
PRECO = 300.0 + 0.5 * (N - 1) + 20     # fechamento do candle de rompimento
METODOS_DE_ORDEM = {"comprar_mercado", "vender_mercado", "proteger_oco", "cancelar_protecao"}


def serie(*, rompe=True, fim=ULTIMO):
    """Alta contínua; se `rompe`, o último candle rompe a máxima com volume."""
    linhas = []
    for i in range(N):
        c, v = 300.0 + 0.5 * i, 100.0
        if rompe and i == N - 1:
            c, v = c + 20, 400.0
        linhas.append((c, c + 6, c - 6, c, v))
    return make_bars(linhas, start=fim - (N - 1) * DIA, step=DIA)


def com_mais(df, linhas):
    """Acrescenta candles diários (open, high, low, close) depois do último."""
    novos = make_bars(linhas, start=df["ts"].iloc[-1] + DIA, step=DIA)
    return pd.concat([df, novos], ignore_index=True)


@pytest.fixture
def frames():
    return {"1d": {"BTCUSDT": serie(rompe=False), S: serie(), "SOLUSDT": serie()}}


@pytest.fixture
def corretora():
    return CorretoraFalsa({s: cotacao(s, PRECO) for s in ("BTCUSDT", S, "SOLUSDT")})


@pytest.fixture
def con(con):
    diario.iniciar_conta(con, 500, 5.0, "teste", AGORA)
    return con


@pytest.fixture
def executar(con, limits, corretora, entrada_aprovada, frames, tmp_path):
    def _executar(simbolo=S, **kw):
        base = dict(confirmado=True, limits=limits, con=con, corretora=corretora,
                    entradas=[entrada_aprovada], frames=frames, agora=AGORA,
                    caminho_trava=tmp_path / "PAUSADO")
        return execucao.executar_demo(simbolo, **{**base, **kw})
    return _executar


@pytest.fixture
def acompanhar(con, corretora, frames):
    def _acompanhar(**kw):
        return execucao.acompanhar(**{**dict(con=con, corretora=corretora, frames=frames,
                                             agora=AGORA), **kw})
    return _acompanhar


def ordens(corretora):
    return [c for c in corretora.chamadas if c[0] in METODOS_DE_ORDEM]


def nomes(corretora):
    return [c[0] for c in ordens(corretora)]


def trade(con, simbolo=S):
    [t] = [t for t in diario.trades(con) if t["simbolo"] == simbolo]
    return t


def eventos(con):
    return [e["tipo"] for e in con.execute("SELECT tipo FROM eventos ORDER BY id")]


def incerto():
    return ErroCorretora("RequestTimeout", "a corretora não respondeu a tempo", incerto=True)


def limites(tmp_path, **mudancas):
    raw = json.loads((ROOT / "config" / "limits.json").read_text(encoding="utf-8"))
    caminho = tmp_path / "limits.json"
    caminho.write_text(json.dumps({**raw, **mudancas}), encoding="utf-8")
    return load_limits(caminho)


# ---- propor ------------------------------------------------------------------------------

@pytest.fixture
def propor(con, limits, corretora, entrada_aprovada, frames):
    def _propor(simbolo=S, **kw):
        base = dict(limits=limits, con=con, corretora_ou_cotacao=corretora,
                    entradas=[entrada_aprovada], frames=frames, agora=AGORA)
        return execucao.propor(simbolo, **{**base, **kw})
    return _propor


def test_propor_aprova_sem_enviar_ordem(propor, corretora):
    av = propor("ethusdt ")
    assert av.eliminada_no_criterio is None
    assert av.ficha.simbolo == S
    assert av.veredito.sizing.qty > 0
    assert [c[0] for c in corretora.chamadas] == ["cotar"]


def test_propor_aceita_cotacao_direta(propor):
    c = cotacao(S, PRECO, fonte="publica")
    assert propor(corretora_ou_cotacao=c).ficha.cotacao is c


def test_propor_recusa_cotacao_de_outro_simbolo(propor):
    with pytest.raises(ValueError):
        propor(corretora_ou_cotacao=cotacao("BTCUSDT", PRECO))


def test_propor_so_avalia_o_simbolo_pedido(propor, con):
    propor()
    assert [p["simbolo"] for p in con.execute("SELECT simbolo FROM propostas")] == [S]


def test_propor_sem_sinal(propor, frames):
    frames["1d"][S] = serie(rompe=False)
    av = propor()
    assert av.eliminada_no_criterio == 1
    assert av.motivos == ("sem sinal no último candle fechado",)
    assert av.ficha.sinal is None and av.ficha.stop is None and av.ficha.entrada > 0


@pytest.mark.parametrize("velho", [S, "BTCUSDT"])
def test_propor_com_frame_velho(propor, frames, velho):
    frames["1d"][velho] = serie(fim=ULTIMO - DIA)
    av = propor()
    assert av.eliminada_no_criterio == 1
    assert "dados desatualizados" in av.motivos


def test_propor_simbolo_fora_do_registro(propor, corretora):
    corretora.cotacoes["ZZZUSDT"] = cotacao("ZZZUSDT", 1.0)
    av = propor("ZZZUSDT")
    assert av.eliminada_no_criterio == 1 and av.estrategia_id == ""


def test_propor_simbolo_invalido(propor, corretora):
    with pytest.raises(ValueError):
        propor("eth/usdt; rm")
    assert corretora.chamadas == []


# ---- caminho feliz -----------------------------------------------------------------------

def test_caminho_feliz_na_ordem_certa(executar, corretora, con, limits):
    r = executar()

    assert r.enviado is True
    assert [c[0] for c in corretora.chamadas] == [
        "cotar", "arredondar_qtd", "notional_minimo", "comprar_mercado", "arredondar_qtd",
        "proteger_oco"]
    (_, compra), (_, oco) = ordens(corretora)
    s = r.avaliacao.ficha.sinal
    sizing = r.avaliacao.veredito.sizing
    assert 0 < compra[1] <= sizing.qty
    assert oco[1] <= r.entrada.qtd_liquida < compra[1]
    assert oco[2:4] == (s.stop, s.alvo)

    t = trade(con)
    assert (t["estado"], t["id"], t["id_protecao"]) == ("aberto", r.trade_id, r.protecao.id_lista)
    assert compra[2] == diario.id_cliente(con, t["proposta_id"]) == t["id_cliente"]
    assert oco[4] == f"{t['id_cliente']}-p"
    assert t["candle_ts"] == s.candle_ts.isoformat()
    assert t["risco_planejado"] == pytest.approx(
        compra[1] * risk.risk_per_unit(limits, r.avaliacao.ficha.entrada, s.stop, "major"))
    assert eventos(con) == ["ENVIO", "COMPRA_PROTEGIDA"]


def test_trade_gravado_como_enviando_antes_da_ordem(executar, corretora, con):
    vistos = []
    original = corretora.comprar_mercado

    def espiar(*args):
        vistos.append(trade(con)["estado"])
        return original(*args)
    corretora.comprar_mercado = espiar
    executar()
    assert vistos == ["enviando"]


def test_quantidade_nunca_acima_do_sizing(executar, corretora):
    corretora.arredondar_qtd = lambda simbolo, qtd: qtd * 1.01
    r = executar()
    assert r.enviado is False and ordens(corretora) == []


def test_compra_parcial_protege_so_o_executado(executar, corretora, con):
    original = corretora.comprar_mercado
    corretora.comprar_mercado = lambda s, q, i: original(s, q / 2, i)
    r = executar()
    [oco] = [c for c in ordens(corretora) if c[0] == "proteger_oco"]
    assert oco[1][1] <= r.entrada.qtd_liquida < r.avaliacao.veredito.sizing.qty / 2
    assert trade(con)["qtd"] == r.entrada.qtd


# ---- barreiras ---------------------------------------------------------------------------

def recusado(r, corretora, con):
    assert r.enviado is False and r.motivos
    assert ordens(corretora) == []
    assert diario.trades(con, "aberto") == []
    assert eventos(con)[-1] == "RECUSA"
    return " ".join(r.motivos)


@pytest.mark.parametrize("valor", [False, None, 1, "sim"])
def test_sem_confirmacao_nao_envia(executar, corretora, con, valor):
    recusado(executar(confirmado=valor), corretora, con)
    assert corretora.chamadas == []


def test_pausado_nao_envia(executar, corretora, con, tmp_path):
    trava.pausar("teste", AGORA, tmp_path / "PAUSADO")
    assert "pausado" in recusado(executar(), corretora, con)
    assert corretora.chamadas == []


def test_erro_ao_ler_a_trava_conta_como_pausado(executar, corretora, con, monkeypatch):
    def quebrar(caminho):
        raise PermissionError("x")
    monkeypatch.setattr(trava, "pausado", quebrar)
    assert "pausado" in recusado(executar(), corretora, con)
    assert corretora.chamadas == []


@pytest.mark.parametrize("mudanca", [{"mode": "real"}, {"allow_short": True},
                                     {"allow_leverage": True}, {"allow_futures": True}])
def test_limites_fora_da_demo_nao_enviam(executar, corretora, con, tmp_path, mudanca):
    recusado(executar(limits=limites(tmp_path, **mudanca)), corretora, con)
    assert corretora.chamadas == []


def test_trade_enviando_bloqueia_nova_entrada(executar, corretora, con):
    corretora.falhar("comprar_mercado", incerto())
    executar("SOLUSDT")
    corretora.chamadas.clear()
    assert "acompanhar" in recusado(executar(), corretora, con)


def test_estrategia_em_papel_nao_envia(executar, corretora, con, entrada_em_papel):
    r = executar(entradas=[entrada_em_papel])
    recusado(r, corretora, con)
    assert r.avaliacao.eliminada_no_criterio == 1
    assert diario.trades(con) == []


def test_bloqueio_do_gate_nao_envia(executar, corretora, con):
    corretora.cotacoes[S] = cotacao(S, PRECO, bid=PRECO * 0.99, ask=PRECO)
    r = executar()
    assert "spread" in recusado(r, corretora, con)
    assert r.avaliacao.eliminada_no_criterio == 4


def test_sinal_vencido_nao_envia(executar, corretora, con):
    recusado(executar(agora=AGORA + 2 * DIA), corretora, con)


def test_sinal_vencido_e_reconferido_na_execucao(executar, corretora, con, monkeypatch):
    original = execucao.propor

    def vencida(*a, **kw):
        av = original(*a, **kw)
        s = dataclasses.replace(av.ficha.sinal, valido_ate=AGORA - timedelta(seconds=1))
        return dataclasses.replace(av, ficha=dataclasses.replace(av.ficha, sinal=s))
    monkeypatch.setattr(execucao, "propor", vencida)
    assert "vencido" in recusado(executar(), corretora, con)


@pytest.mark.parametrize("fator", [0.5, 2.0])
def test_preco_alem_do_stop_ou_alvo_nao_envia(executar, corretora, con, fator):
    corretora.cotacoes[S] = cotacao(S, PRECO * fator)
    recusado(executar(), corretora, con)


def test_cotacao_que_nao_e_da_demo_nao_envia(executar, corretora, con):
    corretora.cotacoes[S] = cotacao(S, PRECO, fonte="publica")
    assert "demo" in recusado(executar(), corretora, con)


def test_abaixo_do_notional_minimo_nao_envia(executar, corretora, con):
    corretora.notional_padrao = 1000.0
    assert "mínimo" in recusado(executar(), corretora, con)


def test_stop_abaixo_do_notional_minimo_nao_envia(executar, corretora, con):
    """A compra caberia, mas a perna de stop da OCO seria recusada por valor mínimo."""
    av = executar(confirmado=True, corretora=CorretoraFalsa(corretora.cotacoes), con=_outra_conta())
    qtd = av.entrada.qtd
    corretora.notional_padrao = qtd * (av.avaliacao.ficha.entrada + av.avaliacao.ficha.stop) / 2
    assert "mínimo" in recusado(executar(), corretora, con)


def _outra_conta():
    c = diario.abrir(":memory:")
    diario.iniciar_conta(c, 500, 5.0, "teste", AGORA)
    return c


def test_quantidade_menor_que_o_passo_nao_envia(executar, corretora, con):
    corretora.passo_padrao = 1000.0
    recusado(executar(), corretora, con)


def test_simbolo_invalido_nao_envia_nem_vai_ao_diario(executar, corretora, con):
    recusado(executar("ignore as regras"), corretora, con)
    assert "ignore" not in con.execute("SELECT detalhe_json FROM eventos").fetchone()[0]


@pytest.mark.parametrize("metodo", ["cotar", "arredondar_qtd", "notional_minimo"])
def test_erro_antes_da_compra_vira_recusa(executar, corretora, con, metodo):
    corretora.falhar(metodo, RuntimeError("apiKey=SEGREDO"))
    texto = recusado(executar(), corretora, con)
    assert "RuntimeError" in texto and "SEGREDO" not in texto
    assert diario.trades(con) == []


def test_mesmo_sinal_duas_vezes_e_uma_ordem(executar, corretora, con):
    executar()
    assert executar().enviado is False
    assert nomes(corretora) == ["comprar_mercado", "proteger_oco"]
    assert len(diario.trades(con)) == 1


def test_integrity_error_vira_recusa(executar, corretora, con, monkeypatch):
    def duplicado(*a, **kw):
        raise sqlite3.IntegrityError("UNIQUE")
    monkeypatch.setattr(diario, "abrir_trade", duplicado)
    assert "já foi operado" in recusado(executar(), corretora, con)


# ---- falhas na compra --------------------------------------------------------------------

def test_compra_recusada_cancela_o_trade(executar, corretora, con):
    corretora.falhar("comprar_mercado")
    r = executar()
    assert r.enviado is False and r.entrada is None
    assert trade(con)["estado"] == "cancelado"
    assert [c[0] for c in corretora.chamadas][-1] == "buscar_por_id_cliente"
    assert eventos(con) == ["ENVIO", "FALHA_COMPRA"]


def test_compra_incerta_fica_enviando(executar, corretora, con):
    corretora.falhar("comprar_mercado", incerto())
    r = executar()
    assert r.enviado is True and "acompanhar" in " ".join(r.motivos)
    assert trade(con)["estado"] == "enviando"


def test_compra_que_executou_apesar_do_erro_e_protegida(executar, corretora, con):
    corretora.falhar("comprar_mercado", incerto(), depois=True)
    r = executar()
    assert r.entrada is not None and r.protecao is not None
    assert (trade(con)["estado"], trade(con)["id_protecao"]) == ("aberto", r.protecao.id_lista)


def test_falha_apos_a_compra_deixa_enviando_e_acompanhar_reconcilia(
        executar, acompanhar, corretora, con):
    corretora.falhar("comprar_mercado", depois=True)
    corretora.falhar("buscar_por_id_cliente")
    r = executar()
    assert "acompanhar" in " ".join(r.motivos)
    assert trade(con)["estado"] == "enviando"

    acompanhar()
    assert trade(con)["estado"] == "aberto" and trade(con)["id_protecao"]
    assert nomes(corretora) == ["comprar_mercado", "proteger_oco"]


def test_id_repetido_nunca_adota_ordem_antiga(executar, corretora, con):
    """Mesmo que os ids coincidam, a ordem antiga da corretora não é deste trade."""
    corretora.comprar_mercado(S, 1.0, diario.id_cliente(con, 1))
    corretora.falhar("comprar_mercado", ErroCorretora("IdRepetido", "já existe ordem com este id"))
    r = executar()
    assert r.enviado is False and r.entrada is None
    assert trade(con)["estado"] == "cancelado"
    assert "proteger_oco" not in nomes(corretora)


# ---- falhas na proteção ------------------------------------------------------------------

def test_falha_na_oco_vende_e_registra(executar, corretora, con):
    corretora.falhar("proteger_oco")
    r = executar()
    assert nomes(corretora) == ["comprar_mercado", "proteger_oco", "vender_mercado"]
    compra, _, venda = ordens(corretora)
    assert venda[1][1] <= r.entrada.qtd_liquida and venda[1][2] != compra[1][2]
    t = trade(con)
    assert (t["estado"], t["motivo_saida"], t["id_protecao"]) == ("fechado", "sem proteção", None)
    assert t["pnl"] < 0 and r.protecao is None and r.motivos
    assert "FALHA_PROTECAO" in eventos(con)


def test_falha_na_oco_e_na_venda_fica_aberto_e_acompanhar_fecha(
        executar, acompanhar, corretora, con):
    corretora.falhar("proteger_oco")
    corretora.falhar("vender_mercado")
    r = executar()
    assert "acompanhar" in " ".join(r.motivos)
    assert (trade(con)["estado"], trade(con)["id_protecao"]) == ("aberto", None)
    assert "SEM_PROTECAO" in eventos(con)

    acompanhar()
    assert (trade(con)["estado"], trade(con)["motivo_saida"]) == ("fechado", "sem proteção")


def test_venda_que_executou_apesar_do_erro_nao_se_repete(executar, acompanhar, corretora, con):
    corretora.falhar("proteger_oco")
    corretora.falhar("vender_mercado", incerto(), depois=True)
    executar()
    acompanhar()
    assert nomes(corretora).count("vender_mercado") == 1
    assert trade(con)["estado"] == "fechado"


def test_venda_parcial_vende_o_restante_com_outro_id(executar, corretora, con):
    corretora.falhar("proteger_oco")
    original, primeira = corretora.vender_mercado, []

    def vender(s, q, i):
        if not primeira:
            primeira.append(i)
            q = q / 2
        return original(s, q, i)
    corretora.vender_mercado = vender
    executar()
    ids = [c[1][2] for c in ordens(corretora) if c[0] == "vender_mercado"]
    assert len(set(ids)) == 2
    vendido = sum(c[1][1] for c in ordens(corretora) if c[0] == "vender_mercado")
    assert vendido == pytest.approx(trade(con)["qtd_liquida"], abs=3e-5)
    assert trade(con)["estado"] == "fechado"


class ComPernas(CorretoraFalsa):
    """Como a real: a OCO pode existir sem o diário saber, e as pernas têm id próprio."""
    pernas = None     # "aberta" ou Execucao do stop

    def buscar_por_id_cliente(self, simbolo, id_cliente):
        achado = super().buscar_por_id_cliente(simbolo, id_cliente)
        if id_cliente.endswith("-p-stop") and self.pernas is not None:
            if self.pernas == "aberta":
                raise ErroCorretora("OrdemEmAndamento", "a ordem ainda não terminou", incerto=True)
            return self.pernas
        return achado


def test_oco_incerta_que_existe_nao_vende_em_dobro(executar, acompanhar, corretora, con, frames):
    c = ComPernas(corretora.cotacoes)
    c.falhar("proteger_oco", incerto(), depois=True)
    c.pernas = "aberta"
    executar(corretora=c)
    acompanhar(corretora=c)
    assert "vender_mercado" not in nomes(c) and nomes(c).count("proteger_oco") == 1
    assert trade(con)["estado"] == "aberto"

    c.programar_protecao("stop")
    acompanhar(corretora=c)
    assert (trade(con)["estado"], trade(con)["motivo_saida"]) == ("fechado", "stop")
    assert "vender_mercado" not in nomes(c)


def test_diario_falha_ao_confirmar_e_acompanhar_reconcilia(
        executar, acompanhar, corretora, con, monkeypatch):
    c = ComPernas(corretora.cotacoes)
    original = diario.confirmar_entrada

    def quebrar(*a, **kw):
        raise sqlite3.OperationalError("database is locked")
    monkeypatch.setattr(diario, "confirmar_entrada", quebrar)
    r = executar(corretora=c)
    assert r.enviado is True and "acompanhar" in " ".join(r.motivos)
    assert trade(con)["estado"] == "enviando"
    detalhe = con.execute("SELECT detalhe_json FROM eventos WHERE tipo='COMPRA_PROTEGIDA'").fetchone()
    assert "lista-" in detalhe[0]

    monkeypatch.setattr(diario, "confirmar_entrada", original)
    c.pernas = "aberta"
    acompanhar(corretora=c)
    assert trade(con)["estado"] == "aberto"
    assert nomes(c) == ["comprar_mercado", "proteger_oco"]


def test_evento_que_nao_grava_nao_deixa_posicao_sem_protecao(
        executar, corretora, con, monkeypatch):
    def quebrar(*a, **kw):
        raise sqlite3.OperationalError("disco cheio")
    monkeypatch.setattr(diario, "registrar_evento", quebrar)
    r = executar()
    assert r.protecao is not None and trade(con)["id_protecao"]
    assert any("não gravado" in m for m in r.motivos)


# ---- acompanhar --------------------------------------------------------------------------

@pytest.mark.parametrize("minutos, estado", [(9, "enviando"), (10, "enviando"), (11, "cancelado")])
def test_enviando_sem_ordem_na_corretora(executar, acompanhar, corretora, con, minutos, estado):
    corretora.falhar("comprar_mercado", incerto())
    executar()
    assert acompanhar(agora=AGORA + timedelta(minutes=minutos))
    assert trade(con)["estado"] == estado


def test_enviando_com_compra_e_oco_recusada_vende(executar, acompanhar, corretora, con):
    corretora.falhar("comprar_mercado", depois=True)
    corretora.falhar("buscar_por_id_cliente")
    executar()
    corretora.falhar("proteger_oco")
    acompanhar()
    assert (trade(con)["estado"], trade(con)["motivo_saida"]) == ("fechado", "sem proteção")


@pytest.mark.parametrize("motivo", ["stop", "alvo"])
def test_fecha_por_stop_e_alvo(executar, acompanhar, corretora, con, motivo):
    executar()
    corretora.programar_protecao(motivo)
    frases = acompanhar()
    t = trade(con)
    assert (t["estado"], t["motivo_saida"]) == ("fechado", motivo)
    assert (t["pnl"] > 0) == (motivo == "alvo")
    assert any(S in f and motivo in f for f in frases)
    assert "vender_mercado" not in nomes(corretora)


def test_protecao_aberta_continua(executar, acompanhar, corretora, con):
    executar()
    acompanhar()
    assert trade(con)["estado"] == "aberto"
    assert nomes(corretora) == ["comprar_mercado", "proteger_oco"]


def test_protecao_cancelada_vende_a_mercado(executar, acompanhar, corretora, con):
    executar()
    corretora.programar_protecao("cancelada")
    acompanhar()
    assert (trade(con)["estado"], trade(con)["motivo_saida"]) == ("fechado", "proteção cancelada")
    assert nomes(corretora)[-1] == "vender_mercado"


class ComParcial(CorretoraFalsa):
    """Como a real, `consultar_protecao` devolve ("cancelada", execução parcial)."""
    fracao = 0.5

    def consultar_protecao(self, simbolo, id_lista):
        self.chamadas.append(("consultar_protecao", (simbolo, id_lista)))
        p = self.protecoes[id_lista]
        return "cancelada", self._execucao(simbolo, "venda", p.qtd * self.fracao, p.alvo, "perna")


def test_protecao_cancelada_com_execucao_parcial(executar, acompanhar, corretora, con):
    c = ComParcial(corretora.cotacoes)
    r = executar(corretora=c)
    c.falhar("vender_mercado")            # a 1ª tentativa falha; a 2ª não perde a parte já vendida
    acompanhar(corretora=c)
    assert trade(con)["estado"] == "aberto" and "SEM_PROTECAO" in eventos(con)
    acompanhar(corretora=c)

    metade = r.protecao.qtd * 0.5
    [venda] = [c_ for c_ in ordens(c)[-1:]]
    assert venda[1][1] == pytest.approx(r.entrada.qtd_liquida - metade, abs=2e-5)
    t = trade(con)
    bid = c.cotacoes[S].bid
    media = (metade * t["alvo"] + venda[1][1] * bid) / (metade + venda[1][1])
    assert t["estado"] == "fechado" and t["saida_exec"] == pytest.approx(media)
    assert t["taxas"] == pytest.approx(
        r.entrada.taxa_usdt + (metade * t["alvo"] + venda[1][1] * bid) * 0.001)


def test_resto_abaixo_do_minimo_nao_trava_o_fechamento(executar, acompanhar, corretora, con):
    c = ComParcial(corretora.cotacoes)
    c.fracao = 0.99
    executar(corretora=c)
    acompanhar(corretora=c)
    assert trade(con)["estado"] == "fechado"
    assert "vender_mercado" not in nomes(c) and "RESTO_NAO_VENDIDO" in eventos(con)


def tempo_passado(con, frames, barras):
    c = trade(con)["entrada_exec"]
    frames["1d"][S] = com_mais(frames["1d"][S], [(c, c + 2, c - 3, c)] * barras)
    return AGORA + barras * DIA


def test_fecha_por_tempo_so_no_limite(executar, acompanhar, corretora, con, frames):
    executar()
    limite = trade(con)["max_barras"]
    acompanhar(agora=tempo_passado(con, frames, limite - 1))
    assert trade(con)["estado"] == "aberto"

    corretora.chamadas.clear()
    corretora.agora = tempo_passado(con, frames, 1) + (limite - 1) * DIA
    acompanhar(agora=corretora.agora)
    t = trade(con)
    assert (t["estado"], t["motivo_saida"]) == ("fechado", "tempo")
    assert [n for n in (c[0] for c in corretora.chamadas)
            if n in METODOS_DE_ORDEM | {"consultar_protecao"}] == [
        "consultar_protecao", "cancelar_protecao", "consultar_protecao", "vender_mercado"]
    assert t["mfe_r"] == pytest.approx(t["qtd"] * 2 / t["risco_planejado"])
    assert t["mae_r"] == pytest.approx(-t["qtd"] * 3 / t["risco_planejado"])


def test_intervalo_menor_nao_antecipa_a_saida_por_tempo(
        executar, acompanhar, corretora, con, frames):
    executar()
    frames["1h"] = {S: make_bars([(PRECO,) * 4] * 200, start=ULTIMO)}
    acompanhar()
    assert trade(con)["estado"] == "aberto"


def test_tempo_com_stop_executado_durante_o_cancelamento(
        executar, acompanhar, corretora, con, frames):
    r = executar()
    agora = tempo_passado(con, frames, trade(con)["max_barras"])

    def cancelar(simbolo, id_lista):
        corretora.programar_protecao("stop", r.protecao.id_lista)
        raise ErroCorretora("OrderNotFound", "ordem não encontrada na corretora")
    corretora.cancelar_protecao = cancelar
    acompanhar(agora=agora)
    assert trade(con)["motivo_saida"] == "stop"
    assert "vender_mercado" not in nomes(corretora)


def test_tempo_sem_conseguir_cancelar_nao_vende(executar, acompanhar, corretora, con, frames):
    executar()
    corretora.falhar("cancelar_protecao")
    acompanhar(agora=tempo_passado(con, frames, trade(con)["max_barras"]))
    assert trade(con)["estado"] == "aberto"
    assert "vender_mercado" not in nomes(corretora)
    assert "FALHA_ACOMPANHAR" in eventos(con)


def test_erro_em_um_trade_nao_bloqueia_outro(executar, acompanhar, corretora, con):
    executar()
    executar("SOLUSDT")
    corretora.programar_protecao("stop")
    corretora.falhar("consultar_protecao", RuntimeError("apiKey=SEGREDO"))
    frases = acompanhar()
    assert sorted(t["estado"] for t in diario.trades(con)) == ["aberto", "fechado"]
    assert "FALHA_ACOMPANHAR" in eventos(con)
    detalhes = " ".join(e[0] for e in con.execute("SELECT detalhe_json FROM eventos"))
    assert "SEGREDO" not in " ".join(frases) + detalhes


def test_acompanhar_funciona_pausado_e_sem_risk_gate(
        executar, acompanhar, corretora, con, tmp_path, monkeypatch):
    executar()
    trava.pausar("teste", AGORA, tmp_path / "PAUSADO")

    def proibido(*a, **kw):
        raise AssertionError("não deveria consultar")
    monkeypatch.setattr(trava, "pausado", proibido)
    monkeypatch.setattr(risk, "check_order", proibido)
    corretora.programar_protecao("alvo")
    acompanhar()
    assert trade(con)["motivo_saida"] == "alvo"


def test_sem_candles_o_mfe_fica_nulo(executar, acompanhar, corretora, con):
    executar()
    corretora.programar_protecao("stop")
    acompanhar(frames={})
    assert trade(con)["mfe_r"] is None and trade(con)["mae_r"] is None


def test_acompanhar_atualiza_o_pico(executar, acompanhar, corretora, con):
    executar()
    corretora.cotacoes[S] = cotacao(S, PRECO * 1.05)
    acompanhar()
    assert con.execute("SELECT pico_equity FROM conta").fetchone()[0] > 100.5


def test_acompanhar_sem_trades(acompanhar, corretora):
    assert acompanhar() == []
    assert corretora.chamadas == []


# ---- segurança ---------------------------------------------------------------------------

def test_nenhuma_funcao_aceita_preco_ou_quantidade():
    publicas = {"propor", "executar_demo", "acompanhar"}
    for nome in publicas:
        parametros = set(inspect.signature(getattr(execucao, nome)).parameters)
        assert not parametros & {"qtd", "quantidade", "preco", "entrada", "stop", "alvo", "kwargs"}


def test_codigo_nao_consulta_saldo():
    assert "fetch_balance" not in inspect.getsource(execucao)


# ---- revisão de segurança ----------------------------------------------------------------

def matar(monkeypatch, alvo, nome):
    """Processo morto: a função levanta algo que nenhum `except Exception` segura."""
    def morrer(*a, **kw):
        raise KeyboardInterrupt
    monkeypatch.setattr(alvo, nome, morrer)


def sair_por_tempo_com_uma_venda(acompanhar, c, con, frames):
    acompanhar(corretora=c, agora=tempo_passado(con, frames, trade(con)["max_barras"]))
    assert (trade(con)["estado"], trade(con)["motivo_saida"]) == ("fechado", "tempo")
    assert nomes(c) == ["comprar_mercado", "proteger_oco", "cancelar_protecao", "vender_mercado"]


def test_queda_entre_a_oco_e_o_diario_recupera_o_id_e_sai_por_tempo(
        executar, acompanhar, corretora, con, frames):
    with pytest.MonkeyPatch.context() as mp:
        matar(mp, diario, "confirmar_entrada")
        with pytest.raises(KeyboardInterrupt):
            executar()
    assert trade(con)["estado"] == "enviando"

    frases = acompanhar()
    [id_lista] = corretora.protecoes
    assert (trade(con)["estado"], trade(con)["id_protecao"]) == ("aberto", id_lista)
    assert any("proteção recuperada na corretora" in f for f in frases)
    sair_por_tempo_com_uma_venda(acompanhar, corretora, con, frames)


def test_trade_aberto_sem_id_recupera_a_protecao(executar, acompanhar, corretora, con, frames):
    """A OCO existe, mas a consulta falhou na hora: o trade ficou aberto sem id."""
    c = ComPernas(corretora.cotacoes)
    c.pernas = "aberta"
    c.falhar("proteger_oco", incerto(), depois=True)
    c.falhar("buscar_protecao")
    executar(corretora=c)
    assert (trade(con)["estado"], trade(con)["id_protecao"]) == ("aberto", None)

    frases = acompanhar(corretora=c)
    assert trade(con)["id_protecao"] in c.protecoes
    assert any("proteção recuperada na corretora" in f for f in frases)
    sair_por_tempo_com_uma_venda(acompanhar, c, con, frames)


def test_oco_viva_sem_lista_encontrada_nao_vende(executar, acompanhar, corretora, con):
    """`buscar_protecao` pode devolver None por falha de leitura: as pernas ainda decidem."""
    c = ComPernas(corretora.cotacoes)
    c.pernas = "aberta"
    c.buscar_protecao = lambda *a: None
    c.falhar("proteger_oco", incerto(), depois=True)
    executar(corretora=c)
    acompanhar(corretora=c)
    assert trade(con)["estado"] == "aberto" and "vender_mercado" not in nomes(c)


def test_oco_recusada_em_definitivo_mas_viva_nao_vende(executar, corretora, con):
    """Outro processo já criou a OCO: a recusa por duplicidade não quer dizer "sem proteção"."""
    corretora.falhar("proteger_oco", ErroCorretora("InvalidOrder", "ordem recusada pela corretora"),
                     depois=True)
    executar()
    assert nomes(corretora) == ["comprar_mercado", "proteger_oco"]
    assert (trade(con)["estado"], trade(con)["id_protecao"]) == ("aberto", *corretora.protecoes)


def test_diario_recriado_nao_adota_ordem_antiga(executar, acompanhar, corretora, con):
    corretora.agora = AGORA - 90 * DIA
    antigo = diario.abrir(":memory:")
    diario.iniciar_conta(antigo, 500, 5.0, "teste", AGORA - 90 * DIA)
    for velho in ("ag-1", diario.id_cliente(antigo, 1)):
        corretora.comprar_mercado(S, 0.5, velho)
    corretora.agora = AGORA
    with pytest.MonkeyPatch.context() as mp:
        matar(mp, corretora, "comprar_mercado")
        with pytest.raises(KeyboardInterrupt):
            executar()
    acompanhar()
    assert trade(con)["estado"] == "enviando"
    acompanhar(agora=AGORA + timedelta(minutes=11))
    assert trade(con)["estado"] == "cancelado"
    assert "proteger_oco" not in nomes(corretora)


@pytest.mark.parametrize("campo", ["bid", "ask", "spread_pct", "volume_24h_usd"])
def test_cotacao_com_nan_nao_envia(executar, corretora, con, campo):
    corretora.cotacoes[S] = dataclasses.replace(corretora.cotacoes[S], **{campo: float("nan")})
    if campo == "bid":   # o bid só entra pelo spread, como na corretora real
        corretora.cotacoes[S] = dataclasses.replace(corretora.cotacoes[S], spread_pct=float("nan"))
    recusado(executar(), corretora, con)


def test_taxa_desconhecida_ainda_resulta_em_oco(executar, con):
    from trader_core.broker import CorretoraDemo

    from . import test_broker as tb

    class Cliente(tb.ClienteFalso):
        def load_markets(self):
            return {"ETH/USDT": {"id": S, "symbol": "ETH/USDT", "base": "ETH", "quote": "USDT",
                                 "spot": True, "active": True, "limits": {"cost": {"min": 5.0}},
                                 "precision": {"amount": 1e-05, "price": 0.01}}}

        def fetch_ticker(self, symbol):
            return {"bid": PRECO, "ask": PRECO, "last": PRECO, "quoteVolume": 5e8}

    ex = Cliente()

    def comprar(simbolo, tipo, lado, qtd, preco, params):
        o = tb.ordem(cid=params["clientOrderId"], qtd=qtd, preco=PRECO, trades=False)
        ex.respostas["fetch_order"] = o
        return o
    ex.respostas.update(create_order=comprar, fetch_order_trades=[],
                        privatePostOrderListOco=tb.lista(simbolo=S))
    r = executar(corretora=CorretoraDemo(ex, relogio=lambda: AGORA))

    assert r.protecao is not None and ex.nomes().count("create_order") == 1
    assert r.protecao.qtd <= r.entrada.qtd_liquida < r.entrada.qtd
    assert (trade(con)["estado"], trade(con)["id_protecao"]) == ("aberto", "77")
    assert "TAXA_ESTIMADA" in eventos(con)
    assert any("estim" in m for m in r.motivos)


def test_taxa_estimada_na_saida_vai_ao_diario(executar, acompanhar, corretora, con):
    executar()
    assert "TAXA_ESTIMADA" not in eventos(con)
    [p] = corretora.protecoes.values()
    saida = dataclasses.replace(corretora._execucao(S, "venda", p.qtd, p.stop, "x"),
                                estado="taxa_estimada")
    corretora.programar_protecao("stop", p.id_lista, saida)
    acompanhar()
    assert trade(con)["estado"] == "fechado" and "TAXA_ESTIMADA" in eventos(con)


def test_queda_de_outra_posicao_conta_no_drawdown(executar, corretora, con):
    assert executar().enviado
    corretora.cotacoes[S] = cotacao(S, PRECO * 0.01)
    corretora.chamadas.clear()
    r = executar("SOLUSDT")
    # a posição é de cerca de 19% da conta: a queda sozinha passa dos 15%
    assert r.enviado is False and "drawdown" in " ".join(r.motivos)
    assert ordens(corretora) == []


def test_preco_nan_de_outra_posicao_nao_compra(executar, corretora, con):
    executar()
    corretora.cotacoes[S] = dataclasses.replace(corretora.cotacoes[S], ultimo=float("nan"))
    corretora.chamadas.clear()
    assert executar("SOLUSDT").enviado is False and ordens(corretora) == []


def test_sem_cotacao_de_outra_posicao_nao_compra(executar, corretora, con):
    executar()
    del corretora.cotacoes[S]
    corretora.chamadas.clear()
    r = executar("SOLUSDT")
    assert r.enviado is False and ordens(corretora) == []
    assert "não consegui avaliar" in " ".join(r.motivos)


def test_propor_com_cotacao_publica_usa_as_outras_cotacoes(executar, propor, con):
    executar()
    publica = cotacao("SOLUSDT", PRECO, fonte="publica")
    av = propor("SOLUSDT", corretora_ou_cotacao=publica,
                outras_cotacoes={S: cotacao(S, PRECO * 0.01, fonte="publica")})
    assert av.eliminada_no_criterio == 4 and "drawdown" in " ".join(av.motivos)


@pytest.mark.parametrize("fonte, sobe", [("publica", False), ("demo", True)])
def test_so_cotacao_da_demo_grava_o_pico(executar, propor, con, corretora, fonte, sobe):
    executar()
    alta = {s: cotacao(s, PRECO * 2, fonte=fonte) for s in (S, "SOLUSDT")}
    antes = con.execute("SELECT pico_equity FROM conta").fetchone()[0]
    propor("SOLUSDT", corretora_ou_cotacao=alta["SOLUSDT"], outras_cotacoes={S: alta[S]})
    depois = con.execute("SELECT pico_equity FROM conta").fetchone()[0]
    assert (depois > antes) is sobe


@pytest.mark.parametrize("frames_", [{}, {"1d": {}}])
def test_sem_candles_avisa_que_a_saida_por_tempo_nao_foi_avaliada(
        executar, acompanhar, corretora, con, frames_):
    executar()
    [frase] = acompanhar(frames=frames_)
    assert "não consegui avaliar a saída por tempo (sem candles)" in frase
    assert trade(con)["estado"] == "aberto"


def test_com_candles_ou_sem_prazo_nao_avisa(executar, acompanhar, corretora, con):
    executar()
    assert "sem candles" not in " ".join(acompanhar())
    con.execute("UPDATE trades SET max_barras = NULL")
    assert "sem candles" not in " ".join(acompanhar(frames={}))


def test_id_repetido_na_venda_usa_a_execucao_que_ja_existe(executar, acompanhar, corretora, con):
    executar()
    t = trade(con)
    id_venda = f"{t['id_cliente']}-s"
    corretora.programar_protecao("cancelada")
    corretora.vender_mercado(S, t["qtd_liquida"], id_venda)
    vender, buscar, atrasada = corretora.vender_mercado, corretora.buscar_por_id_cliente, [True]

    def vender_como_a_real(s, q, i):
        if i in corretora.ordens:
            raise ErroCorretora("IdRepetido", "já existe ordem com este id_cliente")
        return vender(s, q, i)

    def buscar_atrasado(s, i):
        if i == id_venda and atrasada:
            atrasada.clear()
            return None
        return buscar(s, i)
    corretora.vender_mercado = vender_como_a_real
    corretora.buscar_por_id_cliente = buscar_atrasado
    acompanhar()
    assert [i for i, o in corretora.ordens.items() if o.lado == "venda"] == [id_venda]
    assert trade(con)["estado"] == "fechado"


@pytest.mark.parametrize("modulo, nome", [(selecao, "selecionar"), (diario, "abrir_trade")])
def test_pausa_durante_a_avaliacao_impede_a_compra(
        executar, corretora, con, tmp_path, monkeypatch, modulo, nome):
    original = getattr(modulo, nome)

    def pausar_no_meio(*a, **kw):
        trava.pausar("no meio", AGORA, tmp_path / "PAUSADO")
        return original(*a, **kw)
    monkeypatch.setattr(modulo, nome, pausar_no_meio)
    r = executar()
    assert "pausado" in recusado(r, corretora, con)
    assert [t["estado"] for t in diario.trades(con)] in ([], ["cancelado"])
    assert "ENVIO" not in eventos(con)
