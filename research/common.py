"""Base comum da pesquisa de estratégias: dados, janelas, custos e métricas.

Regras (valem para todas as frentes):
- Os dados em data/research/ terminam em 31/12/2025. O ano de 2026 fica trancado
  para UMA rodada de confirmação, feita só pelo coordenador com a versão final.
- Descoberta: 2020-01-01 a 2023-12-31. Validação: 2024-01-01 a 2025-12-31.
- Sinal só com barra fechada; execução na abertura da barra seguinte.
- Custos sempre incluídos (COSTS abaixo). Capital: R$ 500 (~87,6 USDT), ordem mínima 5 USDT.
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = ROOT / "data" / "research"

DISCOVERY = ("2020-01-01", "2023-12-31")
VALIDATION = ("2024-01-01", "2025-12-31")

CAPITAL_USDT = 500 / 5.7083
MIN_ORDER_USDT = 5.0
MEMES = {"DOGEUSDT", "SHIBUSDT", "PEPEUSDT"}
COSTS = {
    "spot_fee": 0.001,       # por lado
    "perp_fee": 0.0005,      # por lado (taker)
    "slip_major": 0.0005,    # por lado
    "slip_meme": 0.005,      # por lado
}


def side_cost(symbol: str, perp: bool = False) -> float:
    """Custo por lado (taxa + slippage), em fração do valor negociado."""
    fee = COSTS["perp_fee"] if perp else COSTS["spot_fee"]
    return fee + (COSTS["slip_meme"] if symbol in MEMES else COSTS["slip_major"])


def load(symbol: str, kind: str = "1h") -> pd.DataFrame:
    """kind: '1h', '15m' (spot), 'perp_1h', 'funding'. Índice = ts (UTC, abertura da barra)."""
    df = pd.read_csv(DATA_DIR / f"{symbol}_{kind}.csv")
    df["ts"] = pd.to_datetime(df["ts"], utc=True, format="ISO8601")
    return df.set_index("ts").sort_index()


def available(kind: str = "1h") -> list[str]:
    return sorted(p.name[: -len(f"_{kind}.csv")] for p in DATA_DIR.glob(f"*_{kind}.csv"))


def resample(df: pd.DataFrame, rule: str) -> pd.DataFrame:
    """Agrega candles (ex.: '4h', '1D'). Descarta a última barra se incompleta não é garantido: use só fechadas."""
    agg = {"open": "first", "high": "max", "low": "min", "close": "last",
           "volume": "sum", "quote_volume": "sum"}
    return df.resample(rule, label="left", closed="left").agg(agg).dropna(subset=["open"])


def window(obj, span: tuple[str, str]):
    return obj.loc[span[0]: span[1]]


def trade_stats(ret: pd.Series | np.ndarray | list) -> dict:
    """Métricas de uma lista de retornos por trade (fração do capital arriscado ou do valor, já líquidos)."""
    r = np.asarray(ret, dtype=float)
    if r.size == 0:
        return {"trades": 0}
    wins, losses = r[r > 0], r[r <= 0]
    gp, gl = wins.sum(), -losses.sum()
    return {
        "trades": int(r.size),
        "win_rate": float((r > 0).mean()),
        "avg": float(r.mean()),
        "profit_factor": float(gp / gl) if gl > 0 else float("inf"),
        "t_stat": float(r.mean() / (r.std(ddof=1) / np.sqrt(r.size))) if r.size > 1 and r.std() > 0 else 0.0,
    }


def equity_stats(daily_ret: pd.Series) -> dict:
    """Métricas de uma série de retornos DIÁRIOS da carteira (líquidos), fração do capital."""
    d = daily_ret.dropna()
    if d.empty:
        return {"days": 0}
    eq = (1 + d).cumprod()
    years = len(d) / 365
    dd = (eq / eq.cummax() - 1).min()
    return {
        "days": int(len(d)),
        "total_return": float(eq.iloc[-1] - 1),
        "cagr": float(eq.iloc[-1] ** (1 / years) - 1) if years > 0 and eq.iloc[-1] > 0 else float("nan"),
        "sharpe": float(d.mean() / d.std() * np.sqrt(365)) if d.std() > 0 else 0.0,
        "max_drawdown": float(dd),
        "worst_month": float((1 + d).resample("ME").prod().sub(1).min()),
    }


def by_year(daily_ret: pd.Series) -> pd.Series:
    return (1 + daily_ret.dropna()).groupby(daily_ret.dropna().index.year).prod() - 1
