"""Trava de pausa do agente: um arquivo em journal/PAUSADO.

Enquanto o arquivo existir, o agente não abre entradas. Saídas (fechar por
stop, alvo ou tempo) continuam funcionando: a trava vale só para entradas.

Qualquer dúvida sobre a trava conta como pausado.
"""
from __future__ import annotations

import json
import os
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PADRAO = ROOT / "journal" / "PAUSADO"

_ILEGIVEL = "trava ilegível: tratado como pausado"


def pausar(motivo: str, agora: datetime, caminho: Path = PADRAO) -> None:
    """Cria a trava com o motivo e o instante. Sobrescreve a trava anterior."""
    caminho = Path(caminho)
    caminho.parent.mkdir(parents=True, exist_ok=True)
    conteudo = {"motivo": motivo, "em": agora.isoformat()}
    caminho.write_text(json.dumps(conteudo, ensure_ascii=False), encoding="utf-8")


def retomar(caminho: Path = PADRAO) -> bool:
    """Apaga a trava. True se havia trava; False se não havia (sem erro)."""
    try:
        Path(caminho).unlink()
    except FileNotFoundError:
        return False
    return True


def pausado(caminho: Path = PADRAO) -> tuple[bool, str]:
    """Diz se o agente está pausado e por quê.

    Só "arquivo não existe" quer dizer sem trava: (False, ""). Arquivo válido: (True, "pausado em <em>: <motivo>").
    Todo o resto conta como pausado: (True, aviso). Vale para diretório, link quebrado, falta de
    permissão e conteúdo que não dá para interpretar.
    """
    caminho = Path(caminho)
    try:
        os.lstat(caminho)  # não segue link: `exists()` diria que um link quebrado não existe
    except FileNotFoundError:
        return False, ""
    except Exception:
        return True, _ILEGIVEL
    try:
        dados = json.loads(caminho.read_text(encoding="utf-8"))
        motivo = str(dados["motivo"])
        em = str(dados["em"])
    except Exception:  # qualquer dúvida = pausado
        return True, _ILEGIVEL
    return True, f"pausado em {em}: {motivo}"
