"""Roda o backtest e gera o relatório, separando dentro e fora da amostra.

Uso:
    python -m trader_core.run_backtest --symbols BTCUSDT,ETHUSDT,SOLUSDT --interval 1h --strategy breakout
    python -m trader_core.run_backtest --synthetic --strategy pullback      # dados falsos, só para testar o fluxo

O período é dividido em duas partes: os primeiros (1 - oos) para desenvolver a
estratégia e os últimos `oos` (padrão 30%) como teste fora da amostra. Só o
resultado fora da amostra conta para decidir algo.
"""
from __future__ import annotations

import argparse
import sys
from dataclasses import replace
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

from . import data
from .backtest import Backtester, kind_of
from .limits import load_limits
from .metrics import summarize
from .indicators import daily_regime
from .strategies import STRATEGIES, RegimeFiltered, RegimeSwitch
from .synthetic import synthetic_bars

ROOT = Path(__file__).resolve().parents[1]
REPORT_DIR = ROOT / "reports"


def _fmt(v) -> str:
    if isinstance(v, float):
        return "∞" if v == float("inf") else f"{v:,.2f}"
    return str(v)


def render(title: str, s: dict, brl_per_usdt: float) -> str:
    if not s.get("trades"):
        lines = [f"### {title}", "", f"Nenhum trade. Sinais: {s.get('signals', 0)}."]
    else:
        lines = [
            f"### {title}", "",
            "| Métrica | Valor |", "|---|---|",
            f"| Trades | {s['trades']} (sinais: {s['signals']}) |",
            f"| Expectativa por trade | {_fmt(s['expectancy_r'])} R |",
            f"| Taxa de acerto | {s['win_rate'] * 100:.1f}% |",
            f"| Payoff (ganho médio ÷ perda média) | {_fmt(s['payoff'])} |",
            f"| Profit factor | {_fmt(s['profit_factor'])} |",
            f"| Resultado líquido | {_fmt(s['net_pnl'])} USDT (R$ {s['net_pnl'] * brl_per_usdt:,.2f}) |",
            f"| Retorno sobre o capital | {s['return_pct']:.2f}% |",
            f"| Drawdown máximo | {s['max_drawdown_pct']:.2f}% |",
            f"| Taxas pagas | {_fmt(s['fees'])} USDT ({_fmt(s['fees_pct_of_gross_profit'])}% do lucro bruto) |",
            f"| Barras em posição (média) | {s['avg_bars_held']:.1f} |",
            f"| MFE / MAE médios | {s['avg_mfe_r']:.2f} R / {s['avg_mae_r']:.2f} R |",
            f"| Saídas | {', '.join(f'{k}: {v}' for k, v in s['exit_reasons'].items())} |",
        ]
    if s.get("blocked"):
        lines += ["", "Bloqueios do risk gate e sinais perdidos:", ""]
        lines += [f"- {k}: {v}" for k, v in s["blocked"].items()]
    return "\n".join(lines)


def verdict(oos: dict) -> str:
    n = oos.get("trades", 0)
    if n < 30:
        return (f"Amostra fora da amostra pequena ({n} trades; mínimo 30). Sem conclusão: "
                "aumente o período ou o número de pares antes de julgar a estratégia.")
    ok = oos["expectancy_r"] > 0 and oos["profit_factor"] >= 1.3 and oos["max_drawdown_pct"] < 15
    if ok:
        return ("Passa nos critérios mínimos de backtest (expectativa > 0, PF ≥ 1,3, DD < 15%). "
                "Próximo passo: simulação ao vivo na Binance Demo. Backtest não garante resultado.")
    return "Não passa nos critérios mínimos (expectativa > 0, PF ≥ 1,3, DD < 15%) fora da amostra."


def parse_params(items: list[str]) -> dict:
    """'rr=3' -> {'rr': 3.0}; inteiros ficam int."""
    out = {}
    for it in items:
        k, v = it.split("=", 1)
        out[k.strip()] = int(v) if v.strip().lstrip("-").isdigit() else float(v)
    return out


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(prog="python -m trader_core.run_backtest")
    ap.add_argument("--symbols", default="BTCUSDT,ETHUSDT,SOLUSDT")
    ap.add_argument("--interval", default="1h")
    ap.add_argument("--strategy", choices=sorted(STRATEGIES), default="breakout")
    ap.add_argument("--since", help="AAAA-MM-DD (padrão: todo o cache)")
    ap.add_argument("--until", help="AAAA-MM-DD")
    ap.add_argument("--oos", type=float, default=0.3, help="fração final usada como teste fora da amostra")
    ap.add_argument("--brl-per-usdt", type=float, default=5.5,
                    help="cotação para converter os R$ 500 em USDT (padrão 5,5; ajuste para a do dia)")
    ap.add_argument("--split", help="AAAA-MM-DD: início do teste fora da amostra (substitui --oos)")
    ap.add_argument("--regime", type=int, default=0,
                    help="só opera quando o BTC fecha o dia acima da média de N dias (0 = desligado)")
    ap.add_argument("--param", action="append", default=[],
                    help="muda um parâmetro da estratégia, ex.: --param rr=3 (uma mudança por vez)")
    ap.add_argument("--side", choices=["long", "short", "switch"], default="long",
                    help="short = só vendas (simulação 1x); switch = compra em alta e vende em baixa (exige --regime)")
    ap.add_argument("--funding", type=float, default=0.01,
                    help="funding pago pelo short, em %% a cada 8h (padrão 0,01)")
    ap.add_argument("--synthetic", action="store_true", help="usa dados sintéticos (só para testar o fluxo)")
    a = ap.parse_args(argv)

    limits = load_limits(ROOT / "config" / "limits.json")
    capital = limits.capital_brl / a.brl_per_usdt
    symbols = [s.strip().upper() for s in a.symbols.split(",") if s.strip()]
    if a.synthetic:
        frames = {s: synthetic_bars(6000, seed=i) for i, s in enumerate(symbols)}
    else:
        frames = {s: data.load(s, a.interval) for s in symbols}
    if a.since or a.until:
        lo = pd.Timestamp(a.since, tz="UTC") if a.since else None
        hi = pd.Timestamp(a.until, tz="UTC") if a.until else None
        def _cut(d):
            keep = pd.Series(True, index=d.index)
            if lo is not None:
                keep &= d["ts"] >= lo
            if hi is not None:
                keep &= d["ts"] < hi
            return d[keep].reset_index(drop=True)
        frames = {s: _cut(d) for s, d in frames.items()}

    t0 = min(d["ts"].iloc[0] for d in frames.values())
    t1 = max(d["ts"].iloc[-1] for d in frames.values())
    split = pd.Timestamp(a.split, tz="UTC") if a.split else t0 + (t1 - t0) * (1 - a.oos)
    if a.side == "switch" and not a.regime:
        ap.error("--side switch exige --regime N")
    params = parse_params(a.param)
    make = STRATEGIES[a.strategy]
    strat = make(**params, side="short") if a.side == "short" else make(**params)
    if a.side != "long":
        # Short só existe aqui, na simulação. config/limits.json continua com allow_short = false,
        # então nenhum código ao vivo consegue vender a descoberto.
        limits = replace(limits, allow_short=True)
    if a.regime:
        # histórico completo do BTC (o regime já é defasado em um dia, não olha o futuro);
        # evita perder o aquecimento da média quando --since/--until cortam os dados
        btc = synthetic_bars(6000, seed=0) if a.synthetic else data.load("BTCUSDT", a.interval)
        reg = daily_regime(btc, a.regime)
        if a.side == "switch":
            strat = RegimeSwitch(make(**params), make(**params, side="short"), reg)
        else:
            strat = RegimeFiltered(strat, reg, bear=(a.side == "short"))
    bt = Backtester(limits, capital_usdt=capital, volume_bars=max(1, int(86_400_000 / data.interval_ms(a.interval))),
                    funding_pct_per_8h=a.funding)
    kinds = {s: kind_of(s) for s in symbols}
    ins = bt.run(frames, strat, kinds=kinds, end=split)
    oos = bt.run(frames, strat, kinds=kinds, start=split)
    s_in, s_oos = summarize(ins), summarize(oos)

    src = "SINTÉTICOS (não servem para avaliar a estratégia)" if a.synthetic else "Binance (data-api.binance.vision)"
    md = "\n".join([
        f"# Backtest: {a.strategy} em {', '.join(symbols)} ({a.interval})", "",
        f"- Dados: {src}",
        f"- Período: {t0:%Y-%m-%d} a {t1:%Y-%m-%d}; fora da amostra a partir de {split:%Y-%m-%d %H:%M} UTC",
        f"- Capital: R$ {limits.capital_brl:.0f} = {capital:.2f} USDT (R$ {a.brl_per_usdt}/USDT); cada parte começa do zero",
        f"- Parâmetros: {strat}",
        f"- Lado: {dict(long='só compra', short='só venda (short 1x, simulação)', switch='compra em alta, vende em baixa (short 1x, simulação)')[a.side]}"
        + (f"; funding {a.funding}% a cada 8h" if a.side != "long" else ""),
        f"- Filtro de regime: {f'BTC acima da média de {a.regime} dias (diário)' if a.regime else 'desligado'}",
        f"- Custos: taxa {limits.fees['taker_pct']}% por lado + slippage {limits.assumed_slippage_pct}",
        "- Execução: entrada na abertura da barra seguinte ao sinal; stop e alvo na mesma barra = stop",
        "",
        render("Dentro da amostra (desenvolvimento)", s_in, a.brl_per_usdt), "",
        render("Fora da amostra (o que conta)", s_oos, a.brl_per_usdt), "",
        f"**Leitura:** {verdict(s_oos)}", "",
    ])
    REPORT_DIR.mkdir(exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
    tag = "synthetic" if a.synthetic else a.interval
    base = REPORT_DIR / f"{stamp}_{strat.name}_{tag}"
    base.with_suffix(".md").write_text(md, encoding="utf-8")
    rows = [{k: v for k, v in vars(t).items() if not k.startswith("_")} | {"amostra": part}
            for part, res in (("dentro", ins), ("fora", oos)) for t in res.trades]
    pd.DataFrame(rows).to_csv(base.with_suffix(".trades.csv"), index=False)
    print(md)
    print(f"Relatório: {base.with_suffix('.md')}\nTrades: {base.with_suffix('.trades.csv')}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
