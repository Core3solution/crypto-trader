"""Frente intradia: ORB por sessão, calendário e momentum intradiário (só simulação).

Convenções (PROTOCOLO.md):
- sinal com barra FECHADA, execução na ABERTURA da barra seguinte;
- stop e alvo na mesma barra = stop; custo por lado de common.side_cost;
- `end` corta os dados na carga: os scripts de descoberta nunca carregam 2024+.
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import common  # noqa: E402

OUT = Path(__file__).resolve().parent / "out"
OUT.mkdir(exist_ok=True)

SYMS_15M = ["BTCUSDT", "ETHUSDT", "SOLUSDT"]
DISC_END = "2023-12-31 23:59:59"
VAL_END = "2025-12-31 23:59:59"
MIN_RISK = 0.0005          # igual ao trader-exit: risco < 0,05% do preço é recusado
RISK_PER_TRADE = 0.01      # 1% do capital por trade, posição limitada a 1x (sem alavancagem)

# Sessões. Horário local -> UTC (com horário de verão quando o fuso tem).
SESSIONS = {
    "utc00": ("UTC", "00:00", False),             # abertura diária, todos os dias
    "asia": ("Asia/Hong_Kong", "09:30", True),    # 01:30 UTC, dias úteis
    "eu": ("Europe/London", "08:00", True),       # 07:00/08:00 UTC, dias úteis
    "us": ("America/New_York", "09:30", True),    # 13:30/14:30 UTC, dias úteis
    "us7": ("America/New_York", "09:30", False),  # idem, 7 dias (controle)
}


def load_15m(sym: str, end: str) -> pd.DataFrame:
    """15m em grade completa (buracos viram NaN e invalidam a sessão), cortado em `end`."""
    df = common.load(sym, "15m").loc[:end]
    full = pd.date_range(df.index[0], df.index[-1], freq="15min", tz="UTC")
    return df.reindex(full)


_CACHE: dict = {}


def load_15m_cached(sym: str, end: str) -> pd.DataFrame:
    if (sym, end) not in _CACHE:
        _CACHE[(sym, end)] = load_15m(sym, end)
    return _CACHE[(sym, end)]


def load_1h(sym: str, end: str, kind: str = "1h") -> pd.DataFrame:
    df = common.load(sym, kind).loc[:end]
    full = pd.date_range(df.index[0], df.index[-1], freq="1h", tz="UTC")
    return df.reindex(full)


def session_opens(index: pd.DatetimeIndex, session: str) -> pd.DatetimeIndex:
    tz, hhmm, weekdays = SESSIONS[session]
    days = pd.date_range(index[0].normalize().tz_localize(None), index[-1].normalize().tz_localize(None), freq="D")
    local = (days + pd.Timedelta(f"{hhmm}:00")).tz_localize(tz)
    if weekdays:
        local = local[local.dayofweek < 5]
    return local.tz_convert("UTC")


def daily_trend(df: pd.DataFrame, n: int) -> pd.Series:
    """True no dia D (UTC) se o fechamento de D está acima da média de n dias. Use com o dia ANTERIOR à sessão."""
    d = df["close"].resample("1D").last()
    return d > d.rolling(n).mean()


def trend_ok(df: pd.DataFrame, opens: pd.DatetimeIndex, n: int | None) -> np.ndarray:
    if not n:
        return np.ones(len(opens), dtype=bool)
    tr = daily_trend(df, n)
    prev_day = opens.normalize() - pd.Timedelta("1D")   # último dia UTC completo antes da abertura
    return tr.reindex(prev_day).fillna(False).to_numpy(dtype=bool)


def _first_true(mask: np.ndarray) -> np.ndarray:
    """Índice da primeira coluna True em cada linha; ncols se nenhuma."""
    idx = mask.argmax(axis=1)
    idx[~mask.any(axis=1)] = mask.shape[1]
    return idx


class Bars:
    """Matrizes [sessão, barra] a partir da abertura de cada sessão (até `nbars` barras)."""

    def __init__(self, df: pd.DataFrame, opens: pd.DatetimeIndex, nbars: int):
        pos = df.index.get_indexer(opens)
        ok = (pos >= 0) & (pos + nbars < len(df))
        self.opens = opens[ok]
        ix = pos[ok][:, None] + np.arange(nbars + 1)[None, :]
        self.O = df["open"].to_numpy()[ix]
        self.H = df["high"].to_numpy()[ix]
        self.L = df["low"].to_numpy()[ix]
        self.C = df["close"].to_numpy()[ix]
        self.V = df["volume"].to_numpy()[ix]
        self.complete = ~np.isnan(self.O).any(axis=1)
        self.nbars = nbars


def orb_trades(bars: Bars, or_bars: int, stop_mode: str, target_r: float | None, flat_bars: int,
               entry_last: int, cost_side: float, side: str = "long", delay: int = 0,
               filt: np.ndarray | None = None, force_t: np.ndarray | None = None) -> pd.DataFrame:
    """ORB de uma sessão por dia.

    Faixa = máx/mín das barras 0..or_bars-1. Gatilho = primeira barra k em [or_bars, entry_last]
    que FECHA acima da máxima (abaixo da mínima no short). Entrada na abertura da barra k+1(+delay).
    Stop no meio ('mid') ou no extremo oposto ('low') da faixa; alvo = target_r x risco (None = sem alvo);
    saída por tempo na abertura da barra `flat_bars`. Stop e alvo na mesma barra = stop.
    """
    O, H, L, C = (getattr(bars, k)[:, : flat_bars + 1] for k in "OHLC")
    n = O.shape[0]
    rows = np.arange(n)
    orh = H[:, :or_bars].max(axis=1)
    orl = L[:, :or_bars].min(axis=1)
    mid = (orh + orl) / 2
    sgn = 1.0 if side == "long" else -1.0
    win = C[:, or_bars: entry_last + 1]
    trig = (win > orh[:, None]) if side == "long" else (win < orl[:, None])
    t = _first_true(trig) + or_bars
    if force_t is not None:      # teste de embaralhamento: barra de "gatilho" imposta (entry_last+1 = sem trade)
        t = force_t
    e = t + 1 + delay
    valid = bars.complete & (t <= entry_last) & (e < flat_bars)
    if filt is not None:
        valid &= filt
    e_c = np.minimum(e, flat_bars - 1)
    entry = O[rows, e_c]
    if side == "long":
        stop = mid if stop_mode == "mid" else orl
    else:
        stop = mid if stop_mode == "mid" else orh
    risk = sgn * (entry - stop)
    with np.errstate(invalid="ignore", divide="ignore"):
        riskf = risk / entry
    valid &= riskf >= MIN_RISK
    cols = np.arange(flat_bars)[None, :]
    live = cols >= e_c[:, None]
    Hh, Ll = H[:, :flat_bars], L[:, :flat_bars]
    if side == "long":
        stop_hit = live & (Ll <= stop[:, None])
    else:
        stop_hit = live & (Hh >= stop[:, None])
    s = _first_true(stop_hit)
    if target_r is not None:
        target = entry + sgn * target_r * risk
        tgt_hit = live & ((Hh >= target[:, None]) if side == "long" else (Ll <= target[:, None]))
        g = _first_true(tgt_hit)
    else:
        target = np.full(n, np.nan)
        g = np.full(n, flat_bars)
    is_stop = s <= np.minimum(g, flat_bars - 1)
    is_tgt = ~is_stop & (g < flat_bars)
    s_c = np.minimum(s, flat_bars - 1)
    o_at_s = O[rows, s_c]
    stop_fill = np.minimum(stop, o_at_s) if side == "long" else np.maximum(stop, o_at_s)  # gap além do stop
    exit_px = np.where(is_stop, stop_fill, np.where(is_tgt, target, O[:, flat_bars]))
    exit_col = np.where(is_stop, s_c, np.where(is_tgt, np.minimum(g, flat_bars - 1), flat_bars))
    gross = sgn * (exit_px / entry - 1)
    if side == "long":
        net = exit_px * (1 - cost_side) / (entry * (1 + cost_side)) - 1
    else:
        net = 1 - exit_px * (1 + cost_side) / (entry * (1 - cost_side))
    size = np.minimum(1.0, RISK_PER_TRADE / np.where(riskf > 0, riskf, np.nan))
    out = pd.DataFrame({
        "open_ts": bars.opens, "entry_ts": bars.opens + pd.to_timedelta(e_c * 15, unit="min"),
        "exit_ts": bars.opens + pd.to_timedelta(exit_col * 15, unit="min"),
        "entry": entry, "exit": exit_px, "riskf": riskf, "gross": gross, "net": net,
        "r_net": net / np.where(riskf > 0, riskf, np.nan), "size": size, "pnl": size * net,
        "how": np.where(is_stop, "stop", np.where(is_tgt, "alvo", "tempo")),
    })
    return out[valid].reset_index(drop=True)


def orb_trades_t(bars: Bars, or_bars: int, entry_last: int, side: str = "long", filt: np.ndarray | None = None,
                 **_) -> np.ndarray:
    """Barras de gatilho (coluna t) dos dias com rompimento; usado no embaralhamento."""
    C = bars.C
    orh, orl = bars.H[:, :or_bars].max(axis=1), bars.L[:, :or_bars].min(axis=1)
    win = C[:, or_bars: entry_last + 1]
    trig = (win > orh[:, None]) if side == "long" else (win < orl[:, None])
    t = _first_true(trig) + or_bars
    ok = bars.complete & (t <= entry_last)
    if filt is not None:
        ok &= filt
    return t[ok]


def resize(tr: pd.DataFrame, cap: float) -> pd.DataFrame:
    """Risco de 1% do capital por trade, posição limitada a `cap` do capital (1/nº de moedas: sem alavancagem)."""
    tr = tr.copy()
    if tr["riskf"].notna().any():
        tr["size"] = np.minimum(cap, RISK_PER_TRADE / tr["riskf"])
    else:
        tr["size"] = cap
    tr["pnl"] = tr["size"] * tr["net"]
    return tr


def summarize(tr: pd.DataFrame) -> dict:
    """Métricas por trade (retorno sobre o valor da posição) + curva com risco de 1%."""
    if len(tr) == 0:
        return {"trades": 0}
    st = common.trade_stats(tr["net"])
    g = tr["gross"].to_numpy()
    out = {
        "trades": st["trades"], "acerto": st["win_rate"], "pf": st["profit_factor"],
        "bruto_med": float(g.mean()), "liq_med": st["avg"], "t": st["t_stat"],
        "r_liq_med": float(tr["r_net"].mean()), "pos_med": float(tr["size"].mean()),
    }
    out.update(curve_stats(tr))
    return out


def daily_curve(tr: pd.DataFrame, start: str | None = None, end: str | None = None) -> pd.Series:
    d = tr.groupby(tr["exit_ts"].dt.normalize())["pnl"].sum()
    if len(d) == 0:
        return d
    a = pd.Timestamp(start, tz="UTC") if start else d.index[0]
    b = pd.Timestamp(end, tz="UTC").normalize() if end else d.index[-1]
    return d.reindex(pd.date_range(a, b, freq="D", tz="UTC"), fill_value=0.0)


def curve_stats(tr: pd.DataFrame, start: str | None = None, end: str | None = None) -> dict:
    d = daily_curve(tr, start, end)
    es = common.equity_stats(d)
    return {"ret_total": es.get("total_return", np.nan), "sharpe": es.get("sharpe", np.nan),
            "max_dd": es.get("max_drawdown", np.nan)}


def by_year(tr: pd.DataFrame, col: str = "net") -> dict:
    g = tr.groupby(tr["open_ts"].dt.year)[col]
    return {int(y): (int(v.size), float(v.mean())) for y, v in g}
