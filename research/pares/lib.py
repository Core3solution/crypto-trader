"""Frente PARES: dados em painel, motor de simulação vetorizado e métricas.

Convenções (PROTOCOLO.md):
- Sinal calculado com a barra de 1h FECHADA em t; a posição passa a valer na ABERTURA de t+1.
- Perna comprada = spot; perna vendida = perpétuo (ou tudo em perp quando indicado).
- Capital fixo = 1 (sem reinvestimento intradiário); os pesos são fração do capital.
- Uma coluna só negocia quando o peso-alvo muda; entre mudanças segura as UNIDADES (o nocional deriva).
- Custos por lado via common.side_cost; funding real cobrado da posição em perp carregada até o horário.
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import common as c  # noqa: E402

PERP_COINS = sorted(s for s in c.available("funding"))
START, END = "2020-01-01", "2025-12-31 23:00"
_cache: dict = {}


def panel() -> dict:
    """Painel 1h alinhado 2020-2025: aberturas e fechamentos spot/perp e funding por hora."""
    if _cache:
        return _cache
    idx = pd.date_range(START, END, freq="1h", tz="UTC")
    so, sc, po, pc, fu = {}, {}, {}, {}, {}
    for s in PERP_COINS:
        d = c.load(s, "1h").reindex(idx)
        so[s], sc[s] = d["open"], d["close"]
        d = c.load(s, "perp_1h").reindex(idx)
        po[s], pc[s] = d["open"], d["close"]
        f = c.load(s, "funding")["funding_rate"]
        f.index = f.index.floor("1h")
        fu[s] = f.groupby(level=0).sum().reindex(idx).fillna(0.0)
    def mk(d):
        return pd.DataFrame(d).ffill(limit=6)  # buracos curtos da corretora
    _cache.update(idx=idx, spot_open=mk(so), spot_close=mk(sc), perp_open=mk(po),
                  perp_close=mk(pc), funding=pd.DataFrame(fu))
    return _cache


def simulate(P: pd.DataFrame, E: pd.DataFrame, cost: np.ndarray, F: pd.DataFrame | None = None) -> dict:
    """Motor genérico.

    P: aberturas (T x M). E: peso mantido durante a barra t (da abertura de t à de t+1), já deslocado.
    cost: custo por lado de cada coluna. F: funding na hora t (0 para colunas spot).
    Devolve arrays T x M: 'cur' (resultado de preço da barra - custo de entrada/aumento),
    'prev' (funding + custo de saída/redução, atribuíveis à posição anterior), 'traded' (giro).
    """
    p = P.to_numpy(float)
    e = np.where(np.isfinite(p), E.to_numpy(float), 0.0)
    e[-1] = 0.0  # zera tudo na última barra
    eprev = np.vstack([np.zeros((1, e.shape[1])), e[:-1]])
    change = e != eprev
    pe = pd.DataFrame(np.where(change, p, np.nan)).ffill().to_numpy()
    pe_prev = np.vstack([np.full((1, e.shape[1]), np.nan), pe[:-1]])
    with np.errstate(invalid="ignore", divide="ignore"):
        nb = np.where(eprev != 0, eprev * p / pe_prev, 0.0)  # nocional carregado até a abertura de t
        pnext = np.vstack([p[1:], p[-1:]])
        price = np.where(e != 0, e * (pnext - p) / pe, 0.0)
    nb = np.nan_to_num(nb)
    price = np.nan_to_num(price)
    traded = np.where(change, np.abs(e - nb), 0.0)
    tc = traded * cost[None, :]
    fund = -nb * F.to_numpy(float) if F is not None else np.zeros_like(nb)
    reducing = change & (np.abs(e) < np.abs(nb))
    cur = price - np.where(reducing, 0.0, tc)
    prev = fund - np.where(reducing, tc, 0.0)
    return {"cur": cur, "prev": prev, "traded": traded, "tc": tc, "fund": fund, "price": price}


def daily(hourly: np.ndarray | pd.Series, idx: pd.DatetimeIndex, unreal: np.ndarray | None = None) -> pd.Series:
    """Retorno diário = resultado do dia / patrimônio no início do dia.

    Os trades são dimensionados sobre o saldo realizado na entrada (pesos = fração desse saldo), então o
    patrimônio em unidades de saldo é 1 + resultado não realizado dos trades abertos ('unreal').
    Sem isso, trades longos com nocional que derivou muito inflariam ganhos e perdas diárias."""
    d = pd.Series(np.asarray(hourly), index=idx).resample("1D").sum()
    if unreal is None:
        return d
    u = pd.Series(np.asarray(unreal), index=idx).resample("1D").last().shift(1).fillna(0.0)
    return d / (1.0 + u).clip(lower=0.05)


def summarize(net_h: np.ndarray, traded_h: np.ndarray, tc_h: np.ndarray, fund_h: np.ndarray,
              idx: pd.DatetimeIndex, span: tuple[str, str], trades: pd.Series | None = None,
              unreal: np.ndarray | None = None) -> dict:
    """Métricas de uma estratégia numa janela. trades: retorno líquido por trade indexado pela data de saída."""
    d = c.window(daily(net_h, idx, unreal), span)
    yrs = len(d) / 365
    es = c.equity_stats(d)
    out = {
        "ret_total": es["total_return"], "cagr": es["cagr"], "sharpe": es["sharpe"],
        "maxdd": es["max_drawdown"], "pior_mes": es["worst_month"],
        "giro_ano": float(c.window(pd.Series(traded_h, idx), span).sum() / yrs),
        "custo_ano": float(c.window(pd.Series(tc_h, idx), span).sum() / yrs),
        "funding_ano": float(c.window(pd.Series(fund_h, idx), span).sum() / yrs),
    }
    by = c.by_year(d)
    out["por_ano"] = " ".join(f"{y}:{v*100:+.1f}%" for y, v in by.items())
    out["anos_pos"] = f"{int((by > 0).sum())}/{len(by)}"
    if trades is not None:
        ts = c.trade_stats(c.window(trades, span).to_numpy())
        out.update(trades=ts.get("trades", 0), pf=ts.get("profit_factor", np.nan),
                   win=ts.get("win_rate", np.nan), t=ts.get("t_stat", np.nan))
    return out


def fmt(rows: list[dict], cols: list[str] | None = None) -> str:
    df = pd.DataFrame(rows)
    if cols:
        df = df[[x for x in cols if x in df.columns]]
    def f(col, v):
        if isinstance(v, (float, np.floating)):
            if col in ("ret_total", "cagr", "maxdd", "pior_mes", "custo_ano", "funding_ano", "win"):
                return f"{v*100:.1f}%"
            return f"{v:.2f}"
        return str(v)
    out = df.copy().astype(object)
    for col in df.columns:
        out[col] = [f(col, v) for v in df[col]]
    return out.to_string(index=False)
