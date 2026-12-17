"""Testes do pipeline de ações dos EUA: 13F -> seleção de gestores -> carteira -> backtest."""
from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from trader_core.acoes import backtest, dados, sec13f, selecao


# ---------------------------------------------------------------- sec13f
def _tabelas():
    sub = pd.DataFrame({
        "ACCESSION_NUMBER": ["A1", "A2", "A3", "A4"],
        "FILING_DATE": ["14-FEB-2022", "15-FEB-2022", "16-FEB-2022", "10-FEB-2023"],
        "SUBMISSIONTYPE": ["13F-HR", "13F-HR/A", "13F-NT", "13F-HR"],
        "CIK": ["0000000001", "0000000001", "0000000002", "0000000003"],
        "PERIODOFREPORT": ["31-DEC-2021", "31-DEC-2021", "31-DEC-2021", "31-DEC-2022"],
    })
    cover = pd.DataFrame({
        "ACCESSION_NUMBER": ["A1", "A2", "A3", "A4"],
        "ISAMENDMENT": ["N", "Y", "N", "N"],
        "FILINGMANAGER_NAME": ["Gestor Um", "Gestor Um", "Gestor Dois", "Gestor Tres"],
    })
    info = pd.DataFrame({
        "ACCESSION_NUMBER": ["A1", "A1", "A1", "A1", "A2", "A4"],
        "NAMEOFISSUER": ["APPLE", "APPLE", "MSFT", "APPLE"] + ["X", "KO"],
        "CUSIP": ["037833100", "037833100", "594918104", "037833100", "111111111", "191216100"],
        "VALUE": ["1000", "500", "2000", "300", "9", "60000"],
        "SSHPRNAMT": ["10", "5", "8", "3", "1", "1000"],
        "SSHPRNAMTTYPE": ["SH", "SH", "SH", "SH", "SH", "SH"],
        "PUTCALL": ["", "", "", "Put", "", ""],
    })
    return sub, cover, info


def test_reduzir_filtra_e_agrega():
    sub, cover, info = _tabelas()
    h = sec13f.reduzir_tabelas(sub, cover, info)
    # A2 (emenda) e A3 (aviso sem carteira) saem; a put da Apple sai
    assert set(h["accession"]) == {"A1", "A4"}
    a1 = h[h["accession"] == "A1"].set_index("cusip")
    # antes de 2023 o VALUE vem em milhares de dólares
    assert a1.loc["037833100", "valor_usd"] == pytest.approx(1_500_000)
    assert a1.loc["037833100", "acoes"] == pytest.approx(15)
    assert a1.loc["594918104", "valor_usd"] == pytest.approx(2_000_000)
    a4 = h[h["accession"] == "A4"].iloc[0]
    # a partir de 2023 o VALUE já vem em dólares (preço implícito 60 USD)
    assert a4["valor_usd"] == pytest.approx(60_000)
    assert a4["gestor"] == "Gestor Tres"
    assert a4["periodo"] == pd.Timestamp("2022-12-31")
    assert a4["data_arquivo"] == pd.Timestamp("2023-02-10")


def test_escala_detecta_valor_em_milhares_mesmo_depois_de_2023():
    # gestor que continuou informando em milhares em 2023: preço implícito < 1 USD
    vals = pd.Series([50.0, 20.0, 10.0])
    acoes = pd.Series([1000.0, 500.0, 100.0])
    assert sec13f.fator_escala(vals, acoes, pd.Timestamp("2023-05-15")) == 1000
    assert sec13f.fator_escala(vals * 1000, acoes, pd.Timestamp("2023-05-15")) == 1
    assert sec13f.fator_escala(vals, acoes, pd.Timestamp("2021-05-15")) == 1000


def test_listar_zips_da_pagina_da_sec():
    html = ('<a href="/files/structureddata/data/form-13f-data-sets/2023q4_form13f.zip">x</a>'
            '<a href="/files/structureddata/data/form-13f-data-sets/01dec2025-28feb2026_form13f.zip">y</a>'
            '<a href="/outra.pdf">z</a>')
    urls = dados.listar_zips(html)
    assert urls == [
        "https://www.sec.gov/files/structureddata/data/form-13f-data-sets/2023q4_form13f.zip",
        "https://www.sec.gov/files/structureddata/data/form-13f-data-sets/01dec2025-28feb2026_form13f.zip",
    ]


def test_ticker_para_yahoo():
    assert dados.ticker_yahoo("BRK/B") == "BRK-B"
    assert dados.ticker_yahoo("BF.B") == "BF-B"
    assert dados.ticker_yahoo("AAPL") == "AAPL"


def test_escolher_figi_prefere_acao_comum():
    resp = {"data": [
        {"ticker": "AAPL", "marketSector": "Equity", "securityType": "Common Stock", "exchCode": "US"},
        {"ticker": "AAPL1", "marketSector": "Equity", "securityType": "Option", "exchCode": "US"},
    ]}
    assert dados.escolher_ticker(resp) == "AAPL"
    assert dados.escolher_ticker({"warning": "No identifier found."}) is None


# ---------------------------------------------------------------- seleção
def _historico():
    """3 gestores, 10 trimestres. G1: concentrado e parado. G2: gira tudo. G3: 80 posições."""
    linhas = []
    periodos = pd.date_range("2018-03-31", periods=10, freq="QE")
    for i, p in enumerate(periodos):
        arq = p + pd.Timedelta(days=40)
        for k in range(12):  # G1: 12 ações fixas, pesos decrescentes
            linhas.append(("1", "G1", p, arq, f"A{k:08d}", 1e9 / (k + 1)))
        for k in range(12):  # G2: 12 ações novas a cada trimestre
            linhas.append(("2", "G2", p, arq, f"B{i:03d}{k:05d}", 2e8))
        for k in range(80):  # G3: diversificado demais
            linhas.append(("3", "G3", p, arq, f"C{k:08d}", 5e7))
    h = pd.DataFrame(linhas, columns=["cik", "gestor", "periodo", "data_arquivo", "cusip", "valor_usd"])
    h["accession"] = h["cik"] + "-" + h["periodo"].dt.strftime("%Y%m%d")
    h["emissor"] = h["cusip"]
    h["acoes"] = 1.0
    return h, periodos


def test_data_rebalanceamento_apos_prazo_de_45_dias():
    d = selecao.data_rebalanceamento(pd.Timestamp("2021-12-31"))
    assert d == pd.Timestamp("2022-02-15")  # 31/12 + 46 dias = 15/02 (terça)
    d2 = selecao.data_rebalanceamento(pd.Timestamp("2022-03-31"))
    assert d2 == pd.Timestamp("2022-05-16")  # 16/05/2022 é segunda


def test_selecao_pega_so_gestor_concentrado_e_de_baixo_giro():
    h, periodos = _historico()
    regra = selecao.Regra(min_aum_usd=1e9, min_posicoes=10, max_posicoes=40,
                          max_giro=0.2, min_trimestres=8)
    sel = selecao.selecionar_gestores(h, periodos[-1], regra)
    assert sel == ["1"]
    # com 7 trimestres de histórico ainda não pode entrar
    assert selecao.selecionar_gestores(h, periodos[6], regra) == []


def test_selecao_nao_usa_arquivo_publicado_depois_da_data():
    h, periodos = _historico()
    # o último arquivo do G1 só sai depois do prazo: não pode ser visto
    ult = (h["cik"] == "1") & (h["periodo"] == periodos[-1])
    h.loc[ult, "data_arquivo"] = selecao.data_rebalanceamento(periodos[-1]) + pd.Timedelta(days=10)
    regra = selecao.Regra(min_aum_usd=1e9, min_posicoes=10, max_posicoes=40,
                          max_giro=0.2, min_trimestres=8)
    assert selecao.selecionar_gestores(h, periodos[-1], regra) == []


def test_carteira_composta_por_consenso():
    w = {
        "g1": pd.Series({"X": 0.5, "Y": 0.3, "Z": 0.2}),
        "g2": pd.Series({"X": 0.4, "W": 0.6}),
    }
    c = selecao.carteira_composta(w, top_por_gestor=2, n_acoes=2)
    # X aparece nos dois: entra; W (0.6) bate Y (0.3)
    assert set(c.index) == {"X", "W"}
    assert c.sum() == pytest.approx(1.0)
    assert c["X"] == pytest.approx(0.5)  # pesos iguais


def test_giro_por_sobreposicao_de_pesos():
    a = pd.Series({"X": 0.5, "Y": 0.5})
    b = pd.Series({"X": 0.5, "Z": 0.5})
    assert selecao.giro(a, b) == pytest.approx(0.5)
    assert selecao.giro(a, a) == pytest.approx(0.0)


# ---------------------------------------------------------------- backtest
def _precos():
    idx = pd.bdate_range("2020-01-01", "2020-12-31")
    n = len(idx)
    return pd.DataFrame({
        "UP": 100 * (1.001 ** np.arange(n)),
        "FLAT": np.full(n, 50.0),
        "DEAD": np.r_[np.full(100, 10.0), np.full(n - 100, np.nan)],
    }, index=idx)


def test_backtest_compra_e_segura_com_custo():
    px = _precos()
    planos = {pd.Timestamp("2020-01-01"): pd.Series({"UP": 0.5, "FLAT": 0.5})}
    r = backtest.rodar(px, planos, custo_lado=0.001, retorno_deslistada=0.0)
    n = len(px)
    esperado = (0.5 * 1.001 ** (n - 1) + 0.5) * (1 - 0.001)
    assert r.curva.iloc[-1] == pytest.approx(esperado, rel=1e-9)


def test_backtest_deslistada_vira_caixa_com_choque():
    px = _precos()
    planos = {pd.Timestamp("2020-01-01"): pd.Series({"DEAD": 1.0})}
    r = backtest.rodar(px, planos, custo_lado=0.0, retorno_deslistada=-0.5)
    assert r.curva.iloc[-1] == pytest.approx(0.5)
    assert r.deslistadas == ["DEAD"]


def test_backtest_rebalanceia_e_cobra_giro():
    px = _precos()
    d2 = px.index[50]
    planos = {px.index[0]: pd.Series({"FLAT": 1.0}), d2: pd.Series({"UP": 1.0})}
    r = backtest.rodar(px, planos, custo_lado=0.01, retorno_deslistada=0.0)
    # compra 100% (1%), depois vende 100% e compra 100% (2%)
    up = px["UP"].iloc[-1] / px.loc[d2, "UP"]
    assert r.curva.iloc[-1] == pytest.approx(0.99 * 0.98 * up, rel=1e-9)


def test_backtest_ignora_acao_sem_preco_e_renormaliza():
    px = _precos()
    planos = {px.index[0]: pd.Series({"FLAT": 0.5, "SEMDADO": 0.5})}
    r = backtest.rodar(px, planos, custo_lado=0.0, retorno_deslistada=0.0)
    assert r.curva.iloc[-1] == pytest.approx(1.0)
    assert r.peso_sem_preco[px.index[0]] == pytest.approx(0.5)


def test_metricas_por_periodo():
    idx = pd.bdate_range("2021-01-01", "2023-12-31")
    curva = pd.Series(1.0005 ** np.arange(len(idx)), index=idx)
    m = backtest.metricas(curva)
    assert m["retorno_anual"] > 0.1
    assert m["max_dd"] == pytest.approx(0.0)


def test_reduzir_zip_le_tsv_dentro_do_zip(tmp_path):
    import zipfile
    sub, cover, info = _tabelas()
    z = tmp_path / "2022q1_form13f.zip"
    with zipfile.ZipFile(z, "w") as f:
        for nome, df in [("SUBMISSION", sub), ("COVERPAGE", cover), ("INFOTABLE", info)]:
            f.writestr(f"{nome}.tsv", df.to_csv(sep="\t", index=False))
    h = sec13f.reduzir_zip(z, max_posicoes=100, min_aum_usd=0)
    assert set(h["accession"]) == {"A1", "A4"}


def test_planos_trimestrais_ponta_a_ponta():
    h, periodos = _historico()
    planos = selecao.planos_trimestrais(h, selecao.Regra(), top_por_gestor=10, n_acoes=5)
    assert len(planos) == 3  # trimestres 8, 9 e 10 (min_trimestres=8)
    d = selecao.data_rebalanceamento(periodos[-1])
    assert planos[d]["gestores"] == ["1"]
    assert list(planos[d]["carteira"].index) == [f"A{k:08d}" for k in range(5)]
