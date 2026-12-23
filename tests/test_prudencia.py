"""Ajustes conservadores do estudo de padrões: só apertam, nunca afrouxam."""
from dataclasses import replace
from datetime import timedelta

import pandas as pd
import pytest

from trader_core import risk
from trader_core.agente import ficha, prudencia

from .fakes import AGORA, cotacao


def diario(closes, spread=1.0, volume=100.0):
    ts = [AGORA.replace(hour=0, minute=0, second=0, microsecond=0) - timedelta(days=len(closes) - i)
          for i in range(len(closes))]
    df = pd.DataFrame({"ts": pd.to_datetime(ts, utc=True), "open": closes,
                       "high": [c + spread / 2 for c in closes], "low": [c - spread / 2 for c in closes],
                       "close": closes, "volume": volume})
    return df


ALTA = [100 + i for i in range(80)]
BAIXA = [200 - i for i in range(80)]


@pytest.mark.parametrize("simbolo, classe", [
    ("BTCUSDT", "grande"), ("XRPUSDT", "grande"), ("ADAUSDT", "media"),
    ("DOTUSDT", "pequena"), ("NOVAUSDT", "pequena"), ("DOGEUSDT", "meme")])
def test_classe_da_moeda(simbolo, classe):
    assert prudencia.classe(simbolo) == classe


def test_slippage_por_classe():
    assert [prudencia.slippage_pct(s) for s in ("BTCUSDT", "ADAUSDT", "DOTUSDT", "DOGEUSDT")] == [
        0.05, 0.15, 0.50, 0.50]


def test_slippage_da_ordem_so_aumenta_o_custo(limits):
    base = risk.risk_per_unit(limits, 100, 90, "major")
    assert risk.risk_per_unit(limits, 100, 90, "major", 0.0) == base
    assert risk.risk_per_unit(limits, 100, 90, "major", 0.5) > base
    assert risk.reward_per_unit(limits, 100, 120, "major", 0.5) < risk.reward_per_unit(limits, 100, 120, "major")


def test_gate_usa_o_slippage_da_ordem(limits):
    estado = risk.AccountState(100.0, 100.0, 100.0, 100.0)
    ordem = risk.OrderProposal("ADAUSDT", "major", 100, 96, 108.6, None, 0.01, 1e9, AGORA)
    assert risk.check_order(limits, estado, ordem).passed
    cara = risk.check_order(limits, estado, replace(ordem, slippage_pct=0.5))
    assert not cara.passed and "R:R" in cara.reasons[0]


@pytest.mark.parametrize("valor", [float("nan"), float("inf"), -0.1])
def test_gate_recusa_slippage_invalido(limits, valor):
    estado = risk.AccountState(100.0, 100.0, 100.0, 100.0)
    ordem = risk.OrderProposal("BTCUSDT", "major", 100, 90, 130, None, 0.01, 1e9, AGORA, slippage_pct=valor)
    assert not risk.check_order(limits, estado, ordem).passed


def test_com_capital_de_500_reais_ordem_de_stop_largo_em_moeda_media_fica_abaixo_do_minimo(limits):
    estado = risk.AccountState(88.0, 88.0, 88.0, 88.0)
    ordem = risk.OrderProposal("ADAUSDT", "major", 100, 80, 160, None, 0.01, 1e9, AGORA, slippage_pct=0.15)
    veredito = risk.check_order(limits, estado, ordem)
    assert not veredito.passed and "abaixo do mínimo da corretora" in veredito.reasons[0]


def test_ficha_conta_o_custo_maior_e_avisa(limits):
    grande = ficha.montar("BTCUSDT", cotacao("BTCUSDT", 100.0), None, None, limits)
    pequena = ficha.montar("DOTUSDT", cotacao("DOTUSDT", 5.0), None, None, limits)
    assert grande.custo_ida_volta_pct == pytest.approx(0.30)
    assert pequena.custo_ida_volta_pct == pytest.approx(1.20)
    assert any("5 USDT" in a for a in pequena.avisos)
    assert not any("5 USDT" in a for a in grande.avisos)


def test_stop_apertado_demais_bloqueia():
    df = diario(ALTA, spread=4.0)
    atr = prudencia.atr(df)
    fechamento = ALTA[-1]
    assert "1,5 ATR" in prudencia.bloqueio("BTCUSDT", fechamento - 1.4 * atr, df, None)
    assert prudencia.bloqueio("BTCUSDT", fechamento - 2 * atr, df, None) is None


def test_sem_atr_calculavel_bloqueia():
    assert prudencia.bloqueio("BTCUSDT", 1.0, diario(ALTA[:5]), None) is not None


@pytest.mark.parametrize("btc", [None, diario(BAIXA), diario(ALTA[:10])])
def test_moeda_que_nao_e_grande_so_com_btc_acima_da_media(btc):
    assert "Bitcoin" in prudencia.bloqueio("ADAUSDT", 1.0, diario(ALTA), btc)


def test_moeda_media_com_btc_em_alta_passa():
    assert prudencia.bloqueio("ADAUSDT", 1.0, diario(ALTA), diario(ALTA)) is None


def test_recem_listada_bloqueia():
    assert "30 dias" in prudencia.bloqueio("BTCUSDT", 1.0, diario(ALTA[:20]), diario(ALTA))


def test_queda_forte_ou_pico_de_volume_na_queda_bloqueia_moeda_que_nao_e_grande():
    queda = diario(ALTA + [150], spread=1.0)
    assert "queda forte" in prudencia.bloqueio("ADAUSDT", 1.0, queda, diario(ALTA))
    pico = diario(ALTA + [178.9])
    pico.loc[pico.index[-1], "volume"] = 1000.0
    assert "volume" in prudencia.bloqueio("ADAUSDT", 1.0, pico, diario(ALTA))


def test_selecao_elimina_quando_o_preco_atual_encosta_no_stop(limits, con, entrada_aprovada):
    from trader_core.agente import selecao
    from trader_core.agente.tipos import Sinal

    sinal = Sinal(entrada_aprovada.id, "BTCUSDT", "long", "major", AGORA - timedelta(days=1),
                  AGORA + timedelta(days=1), 100.0, 90.0, 130.0, 48, "", True, atr=5.0)
    estado = risk.AccountState(100.0, 100.0, 100.0, 100.0)
    cotacoes = {"BTCUSDT": cotacao("BTCUSDT", 97.0)}   # 1,4 ATR acima do stop
    [av] = selecao.selecionar([sinal], cotacoes, [entrada_aprovada], limits, estado, con, AGORA)
    assert av.eliminada_no_criterio == 1 and "1,5 ATR" in av.motivos[0]
