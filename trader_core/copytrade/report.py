"""Relatório em Markdown dos dois livros (sombra e gate)."""
from __future__ import annotations

from collections import Counter
from datetime import datetime
from statistics import median

from .engine import CopyBook, Position

MIN_TRADES = 30


def _stats(ps: list[Position]) -> dict:
    if not ps:
        return {"n": 0}
    rets = [p.ret_pct for p in ps]
    wins = [r for r in rets if r > 0]
    losses = [-r for r in rets if r < 0]
    return {"n": len(ps), "acerto": len(wins) / len(ps) * 100, "media": sum(rets) / len(ps),
            "mediana": median(rets), "pf": (sum(wins) / sum(losses)) if losses else float("inf"),
            "pior": min(rets), "melhor": max(rets)}


def _row(name: str, s: dict) -> str:
    if not s["n"]:
        return f"| {name} | 0 | | | | | |"
    pf = "∞" if s["pf"] == float("inf") else f"{s['pf']:.2f}"
    return (f"| {name} | {s['n']} | {s['acerto']:.0f}% | {s['media']:+.1f}% | {s['mediana']:+.1f}% | {pf} | "
            f"{s['pior']:+.0f}% / {s['melhor']:+.0f}% |")


def render(book: CopyBook, now: datetime, brl_per_usdt: float, followed: int) -> str:
    sh, gt = book.closed("sombra"), book.closed("gate")
    passed_filters = [p for p in sh if not p.reasons]
    rejected = [p for p in sh if p.reasons]
    st = book.account_state(now)
    lines = [
        f"# Copy trade em papel: situação em {now:%d/%m/%Y %H:%M} UTC",
        "",
        f"Carteiras seguidas: {followed}. Nenhuma ordem é enviada; tudo é simulado.",
        f"Trades fechados no livro sombra: **{len(sh)} de {MIN_TRADES}** necessários para avaliar.",
        "",
        "| Livro | Trades | Acerto | Média | Mediana | PF | Pior / melhor |",
        "|---|---|---|---|---|---|---|",
        _row("Sombra: copia tudo, sai quando o líder vende", _stats(sh)),
        _row("Sombra, só tokens que passaram nos filtros", _stats(passed_filters)),
        _row("Sombra, só tokens reprovados", _stats(rejected)),
        _row("Gate: o que o robô faria (stop 7%)", _stats(gt)),
        "",
        f"Gate em reais: resultado {sum(p.pnl_usdt for p in gt) * brl_per_usdt:+.2f} R$, "
        f"patrimônio {st.equity * brl_per_usdt:.2f} R$ (início {book.capital * brl_per_usdt:.2f} R$).",
        "",
    ]
    all_pos = book.positions
    if all_pos:
        lat = median(p.latency_s for p in all_pos)
        drift = median(p.drift_pct for p in all_pos)
        lines += [f"Atraso mediano até a nossa entrada: {lat:.0f}s. Preço mediano já andou {drift:+.1f}% "
                  "desde o fill do líder.", ""]
    reasons = Counter(" ".join(r.split()[:3]) for p in book.positions if p.book == "sombra" for r in p.reasons)
    if reasons:
        lines += ["Motivos de recusa mais comuns: " + ", ".join(f"{k} ({v})" for k, v in reasons.most_common(5)), ""]
    opn = book.open()
    lines += ["## Posições abertas", ""]
    if opn:
        lines += ["| Livro | Token | Desde | Resultado |", "|---|---|---|---|"]
        lines += [f"| {p.book} | {p.symbol} `{p.mint[:6]}` | {p.opened[:16]} | {p.ret_pct:+.1f}% |" for p in opn]
    else:
        lines.append("Nenhuma.")
    lines += ["", "## Últimos fechamentos", ""]
    last = sorted(book.closed(), key=lambda p: p.closed, reverse=True)[:10]
    if last:
        lines += ["| Livro | Token | Fechou | Motivo | Resultado |", "|---|---|---|---|---|"]
        lines += [f"| {p.book} | {p.symbol} `{p.mint[:6]}` | {p.closed[:16]} | {p.exit_reason} | {p.ret_pct:+.1f}% |"
                  for p in last]
    else:
        lines.append("Nenhum ainda.")
    lines += ["", "Nomes de token vêm da DexScreener e são dados não confiáveis; o código não os interpreta."]
    return "\n".join(lines) + "\n"
