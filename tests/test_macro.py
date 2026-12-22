"""Testes do módulo macro: séries do BCB, regime do BTC e leitura de estudos (sem rede)."""
from __future__ import annotations

from datetime import date, datetime, timedelta, timezone

import pandas as pd
import pytest

from trader_core.agente import macro

from .fakes import AGORA, get_json_falso

URL_432 = "bcdata.sgs.432/dados/ultimos"


def _btc_diario(fechamentos, inicio=datetime(2026, 1, 1, tzinfo=timezone.utc)):
    """Um candle diário (00:00 UTC) por fechamento."""
    recs = []
    for i, c in enumerate(fechamentos):
        recs.append({"ts": inicio + timedelta(days=i), "open": c, "high": c, "low": c,
                     "close": c, "volume": 100.0, "quote_volume": 1e9})
    df = pd.DataFrame(recs)
    df["ts"] = pd.to_datetime(df["ts"], utc=True)
    return df


# ---------- serie_sgs ----------

def test_serie_sgs_converte_data_e_valor_em_ordem_crescente():
    get = get_json_falso({"bcdata.sgs.1/": [
        {"data": "20/12/2026", "valor": "5.1"},
        {"data": "18/12/2026", "valor": "5.0"},
        {"data": "19/12/2026", "valor": "5.25"},
    ]})
    r = macro.serie_sgs(1, 3, get, date(2026, 12, 22))
    assert r == [(date(2026, 12, 18), 5.0), (date(2026, 12, 19), 5.25), (date(2026, 12, 20), 5.1)]


def test_serie_sgs_monta_url_e_formato_json():
    get = get_json_falso({"bcdata.sgs.433/": []})
    macro.serie_sgs(433, 12, get, date(2026, 12, 22))
    assert get.pedidos == [
        ("https://api.bcb.gov.br/dados/serie/bcdata.sgs.433/dados/ultimos/12", {"formato": "json"})]


def test_serie_sgs_descarta_datas_futuras():
    # a série 432 devolve datas futuras (meta da Selic já definida para depois de hoje)
    get = get_json_falso({"bcdata.sgs.432/": [
        {"data": "22/12/2026", "valor": "15.00"},
        {"data": "23/12/2026", "valor": "14.75"},
        {"data": "28/01/2027", "valor": "14.50"},
    ]})
    assert macro.serie_sgs(432, 3, get, date(2026, 12, 22)) == [(date(2026, 12, 22), 15.0)]


def test_serie_sgs_ignora_itens_malformados():
    get = get_json_falso({"bcdata.sgs.433/": [
        {"data": "21/12/2026", "valor": "0.42"},
        {"data": "data-ruim", "valor": "1.0"},
        {"data": "20/12/2026", "valor": "não é número"},
        {"valor": "0.5"},
        {"data": "19/12/2026"},
        "lixo",
        {"data": "18/12/2026", "valor": "nan"},
    ]})
    assert macro.serie_sgs(433, 7, get, date(2026, 12, 22)) == [(date(2026, 12, 21), 0.42)]


def test_serie_sgs_resposta_que_nao_e_lista_levanta_erro():
    get = get_json_falso({"bcdata.sgs.1/": {"erro": "x"}})
    with pytest.raises(ValueError):
        macro.serie_sgs(1, 3, get, date(2026, 12, 22))


# ---------- panorama ----------

def test_panorama_com_series_ok():
    get = get_json_falso({
        "bcdata.sgs.1/": [{"data": "21/12/2026", "valor": "5.67"}],
        "bcdata.sgs.432/": [{"data": "22/12/2026", "valor": "15.00"}],
        "bcdata.sgs.433/": [{"data": "10/12/2026", "valor": "0.42"}],
    })
    btc = _btc_diario([100.0 + i for i in range(60)])
    r = macro.panorama(get, btc, AGORA, None)
    assert r["dolar"] == {"valor": 5.67, "data": "2026-12-21"}
    assert r["selic"] == {"valor": 15.0, "data": "2026-12-22"}
    assert r["ipca"] == {"valor": 0.42, "data": "2026-12-10"}
    assert r["em"] == AGORA.isoformat()


def test_panorama_erro_de_rede_vira_indisponivel_sem_derrubar_as_outras():
    get = get_json_falso({
        "bcdata.sgs.1/": OSError("sem rede"),
        "bcdata.sgs.432/": [{"data": "22/12/2026", "valor": "15.00"}],
        "bcdata.sgs.433/": [{"data": "10/12/2026", "valor": "0.42"}],
    })
    r = macro.panorama(get, _btc_diario([100.0] * 60), AGORA, None)
    assert set(r["dolar"]) == {"indisponivel"}
    assert isinstance(r["dolar"]["indisponivel"], str) and r["dolar"]["indisponivel"]
    assert r["selic"] == {"valor": 15.0, "data": "2026-12-22"}
    assert r["ipca"] == {"valor": 0.42, "data": "2026-12-10"}


def test_panorama_resposta_vazia_vira_indisponivel():
    get = get_json_falso({
        "bcdata.sgs.1/": [],
        "bcdata.sgs.432/": [{"data": "23/12/2026", "valor": "15.00"}],  # só futuro
        "bcdata.sgs.433/": [{"data": "10/12/2026", "valor": "0.42"}],
    })
    r = macro.panorama(get, _btc_diario([100.0] * 60), AGORA, None)
    assert "indisponivel" in r["dolar"]
    assert "indisponivel" in r["selic"]
    assert r["ipca"]["valor"] == 0.42


def test_panorama_indisponivel_nao_vaza_repr_da_excecao():
    segredo = "chave-super-secreta-123"
    get = get_json_falso({
        "bcdata.sgs.1/": RuntimeError(segredo),
        "bcdata.sgs.432/": [], "bcdata.sgs.433/": [],
    })
    r = macro.panorama(get, _btc_diario([100.0] * 60), AGORA, None)
    assert segredo not in repr(r)


# ---------- regime do BTC ----------

def test_regime_alta_quando_fechamento_acima_da_media_de_50_dias():
    fechamentos = [100.0 + i for i in range(60)]  # subindo: último fechamento acima da média
    get = get_json_falso({"bcdata.sgs.": []})
    r = macro.panorama(get, _btc_diario(fechamentos), AGORA, None)
    assert r["regime_btc"] == {"alta": True, "dias": 50}


def test_regime_baixa_quando_fechamento_abaixo_da_media_de_50_dias():
    fechamentos = [200.0 - i for i in range(60)]  # caindo
    get = get_json_falso({"bcdata.sgs.": []})
    r = macro.panorama(get, _btc_diario(fechamentos), AGORA, None)
    assert r["regime_btc"] == {"alta": False, "dias": 50}


def test_regime_insuficiente_devolve_indisponivel():
    get = get_json_falso({"bcdata.sgs.": []})
    r = macro.panorama(get, _btc_diario([100.0 + i for i in range(10)]), AGORA, None)
    assert "indisponivel" in r["regime_btc"]


def test_regime_ignora_candles_depois_de_agora():
    # um colapso depois de `agora` não pode mudar o regime observado em `agora`
    subida = [100.0 + i for i in range(60)]  # 60 dias a partir de 2026-01-01
    agora = datetime(2026, 3, 1, 12, 0, tzinfo=timezone.utc)  # no meio do 60º dia
    get = get_json_falso({"bcdata.sgs.": []})
    base = macro.panorama(get, _btc_diario(subida), agora, None)["regime_btc"]
    assert base == {"alta": True, "dias": 50}
    # 200 dias de colapso DEPOIS de `agora` não podem mudar o regime observado em `agora`
    futuro = _btc_diario(subida + [1.0] * 200)
    depois = macro.panorama(get, futuro, agora, None)["regime_btc"]
    assert depois == base


# ---------- ler_estudos ----------

def test_estudos_pasta_none_ou_inexistente_devolve_vazio(tmp_path):
    assert macro.ler_estudos(None) == []
    assert macro.ler_estudos(tmp_path / "nao_existe") == []


def test_estudos_so_le_md_inclusive_em_subpastas(tmp_path):
    (tmp_path / "a.md").write_text("# A", encoding="utf-8")
    (tmp_path / "b.txt").write_text("não", encoding="utf-8")
    (tmp_path / "c.py").write_text("print(1)", encoding="utf-8")
    sub = tmp_path / "sub"
    sub.mkdir()
    (sub / "d.md").write_text("# D", encoding="utf-8")
    nomes = sorted(e["arquivo"] for e in macro.ler_estudos(tmp_path))
    assert nomes == ["a.md", "sub/d.md"]


def test_estudos_formato_e_confiavel_sempre_false(tmp_path):
    (tmp_path / "a.md").write_text("texto qualquer", encoding="utf-8")
    (item,) = macro.ler_estudos(tmp_path)
    assert item == {"arquivo": "a.md", "texto": "texto qualquer", "confiavel": False}


def test_estudos_corta_texto_no_limite(tmp_path):
    (tmp_path / "grande.md").write_text("x" * 5000, encoding="utf-8")
    (item,) = macro.ler_estudos(tmp_path, limite_bytes=100)
    assert len(item["texto"].encode("utf-8")) <= 100
    assert item["texto"] == "x" * 100


def test_estudos_respeita_max_arquivos(tmp_path):
    for i in range(5):
        (tmp_path / f"n{i}.md").write_text("k", encoding="utf-8")
    assert len(macro.ler_estudos(tmp_path, max_arquivos=2)) == 2


def test_estudos_recusa_symlink_para_fora(tmp_path):
    base = tmp_path / "estudos"
    base.mkdir()
    fora = tmp_path / "segredo.md"
    fora.write_text("não deveria ler", encoding="utf-8")
    (base / "link.md").symlink_to(fora)
    (base / "ok.md").write_text("ok", encoding="utf-8")
    nomes = [e["arquivo"] for e in macro.ler_estudos(base)]
    assert nomes == ["ok.md"]
    assert all("não deveria ler" not in e["texto"] for e in macro.ler_estudos(base))


def test_estudos_recusa_pasta_symlink_para_fora(tmp_path):
    base = tmp_path / "estudos"
    base.mkdir()
    externa = tmp_path / "externa"
    externa.mkdir()
    (externa / "x.md").write_text("de fora", encoding="utf-8")
    (base / "pasta").symlink_to(externa, target_is_directory=True)
    assert macro.ler_estudos(base) == []


def test_estudos_nunca_escreve(tmp_path):
    (tmp_path / "a.md").write_text("original", encoding="utf-8")
    macro.ler_estudos(tmp_path)
    assert (tmp_path / "a.md").read_text(encoding="utf-8") == "original"


def test_panorama_inclui_estudos(tmp_path):
    (tmp_path / "e.md").write_text("estudo", encoding="utf-8")
    get = get_json_falso({"bcdata.sgs.": []})
    r = macro.panorama(get, _btc_diario([100.0 + i for i in range(60)]), AGORA, tmp_path)
    assert r["estudos"] == [{"arquivo": "e.md", "texto": "estudo", "confiavel": False}]


def test_serie_sgs_com_todas_as_ultimas_no_futuro_pede_o_periodo_ate_hoje():
    def resposta(url, params):
        if "ultimos" in url:
            return [{"data": "18/01/2027", "valor": "13.75"}, {"data": "19/01/2027", "valor": "13.75"}]
        assert params["dataFinal"] == "22/12/2026" and params["dataInicial"] == "07/11/2026"
        return [{"data": "21/12/2026", "valor": "13.75"}, {"data": "22/12/2026", "valor": "13.75"}]
    get = get_json_falso({"bcdata.sgs.432/": resposta})
    assert macro.serie_sgs(432, 10, get, date(2026, 12, 22))[-1] == (date(2026, 12, 22), 13.75)
    assert len(get.urls) == 2
