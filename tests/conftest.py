from datetime import datetime, timedelta, timezone
from pathlib import Path

import pandas as pd
import pytest

from trader_core import paper
from trader_core.agente.tipos import EntradaEstrategia, EvidenciaEstrategia
from trader_core.limits import load_limits

ROOT = Path(__file__).resolve().parents[1]
T0 = datetime(2026, 1, 1, tzinfo=timezone.utc)


@pytest.fixture
def limits():
    return load_limits(ROOT / "config" / "limits.json")


@pytest.fixture
def con():
    from trader_core.agente import diario  # import tardio: o módulo vem na T1

    conexao = diario.abrir(":memory:")
    yield conexao
    conexao.close()


def _entrada(status, trades, expectativa, taxa_acerto, profit_factor, drawdown):
    c = paper.CANDIDATE
    return EntradaEstrategia(
        id="rompimento_diario_regime_btc",
        descricao="Rompimento diário com troca por regime do BTC",
        classe=c["strategy"], parametros={}, intervalo=c["interval"],
        composicao="regime_switch", regime_dias=c["regime"], simbolos=tuple(c["symbols"]),
        historico_desde=c["history_since"], lados_executaveis=("long",), status=status,
        evidencia=EvidenciaEstrategia(
            tipo="papel", onde="journal/paper/ULTIMO.md", inicio=c["start"],
            trades_fora_amostra=trades, expectativa_r=expectativa, taxa_acerto=taxa_acerto,
            profit_factor=profit_factor, drawdown_max_pct=drawdown, atualizado_em="2026-12-21"))


@pytest.fixture
def entrada_aprovada():
    return _entrada("aprovada", 40, 0.3, 0.5, 1.5, 8.0)


@pytest.fixture
def entrada_em_papel():
    return _entrada("em_papel", 0, None, None, None, None)


def make_bars(rows, start=T0, step=timedelta(hours=1), quote_volume=1e9):
    """rows: lista de (open, high, low, close[, volume])."""
    recs = []
    for i, r in enumerate(rows):
        o, h, l, c = r[:4]
        v = r[4] if len(r) > 4 else 100.0
        recs.append({"ts": start + i * step, "open": o, "high": h, "low": l, "close": c,
                     "volume": v, "quote_volume": quote_volume})
    df = pd.DataFrame(recs)
    df["ts"] = pd.to_datetime(df["ts"], utc=True)
    return df
