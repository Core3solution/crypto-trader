"""Testes da trava de pausa (journal/PAUSADO)."""
import json
from datetime import datetime, timezone

from trader_core.agente import trava

AGORA = datetime(2026, 12, 22, 12, 0, tzinfo=timezone.utc)
OUTRO_AGORA = datetime(2026, 12, 22, 15, 30, tzinfo=timezone.utc)


def test_pausar_e_depois_pausado(tmp_path):
    caminho = tmp_path / "journal" / "PAUSADO"

    trava.pausar("teste de pausa", AGORA, caminho=caminho)

    assert caminho.exists()
    dados = json.loads(caminho.read_text(encoding="utf-8"))
    assert dados == {"motivo": "teste de pausa", "em": AGORA.isoformat()}
    ativo, texto = trava.pausado(caminho=caminho)
    assert ativo is True
    assert texto == f"pausado em {AGORA.isoformat()}: teste de pausa"


def test_retomar_apaga_a_trava(tmp_path):
    caminho = tmp_path / "PAUSADO"
    trava.pausar("motivo", AGORA, caminho=caminho)

    assert trava.retomar(caminho=caminho) is True

    assert not caminho.exists()
    assert trava.pausado(caminho=caminho) == (False, "")


def test_retomar_sem_trava_nao_falha(tmp_path):
    caminho = tmp_path / "PAUSADO"

    assert trava.retomar(caminho=caminho) is False
    assert trava.pausado(caminho=caminho) == (False, "")


def test_arquivo_com_lixo_conta_como_pausado(tmp_path):
    caminho = tmp_path / "PAUSADO"
    caminho.write_text("isto não é json {{{", encoding="utf-8")

    ativo, texto = trava.pausado(caminho=caminho)

    assert ativo is True
    assert texto == "trava ilegível: tratado como pausado"


def test_caminho_que_e_diretorio_conta_como_pausado(tmp_path):
    caminho = tmp_path / "PAUSADO"
    caminho.mkdir()

    ativo, texto = trava.pausado(caminho=caminho)

    assert ativo is True
    assert texto == "trava ilegível: tratado como pausado"


def test_pausar_duas_vezes_sobrescreve(tmp_path):
    caminho = tmp_path / "PAUSADO"
    trava.pausar("primeiro", AGORA, caminho=caminho)

    trava.pausar("segundo", OUTRO_AGORA, caminho=caminho)

    dados = json.loads(caminho.read_text(encoding="utf-8"))
    assert dados == {"motivo": "segundo", "em": OUTRO_AGORA.isoformat()}
    assert trava.pausado(caminho=caminho)[1] == (
        f"pausado em {OUTRO_AGORA.isoformat()}: segundo"
    )


def test_pausar_grava_utf8_com_acentos(tmp_path):
    caminho = tmp_path / "PAUSADO"

    trava.pausar("queda brusca do BTC — revisão", AGORA, caminho=caminho)

    dados = json.loads(caminho.read_text(encoding="utf-8"))
    assert dados["motivo"] == "queda brusca do BTC — revisão"


def test_symlink_quebrado_conta_como_pausado(tmp_path):
    caminho = tmp_path / "PAUSADO"
    caminho.symlink_to(tmp_path / "nao-existe")
    assert trava.pausado(caminho=caminho) == (True, "trava ilegível: tratado como pausado")


def test_erro_ao_procurar_a_trava_conta_como_pausado(tmp_path):
    """Só "arquivo não existe" quer dizer sem trava; aqui a pasta é um arquivo."""
    (tmp_path / "journal").write_text("x", encoding="utf-8")
    assert trava.pausado(caminho=tmp_path / "journal" / "PAUSADO")[0] is True
