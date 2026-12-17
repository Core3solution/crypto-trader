"""Linha de comando do copy trade em papel.

    python -m trader_core.copytrade auditar          # histórico on-chain das carteiras da config
    python -m trader_core.copytrade vigiar           # loop: detecta swaps e simula (Ctrl+C para parar)
    python -m trader_core.copytrade relatorio        # reescreve journal/copy/ULTIMO.md
    python -m trader_core.copytrade ponte            # recebe os trades da fomo da sua aba logada

Roda no seu computador: a nuvem do Claude não alcança RPC Solana nem DexScreener.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

from ..limits import load_limits
from . import sources
from .audit import audit_wallet
from .checks import pick_market, safety_from_rpc
from .engine import CopyBook
from .report import render
from .swaps import parse_swap

ROOT = Path(__file__).resolve().parents[2]
CFG = ROOT / "config" / "copy_trade.json"
JOURNAL = ROOT / "journal" / "copy"
STATE = JOURNAL / "estado.json"
AUDIT = JOURNAL / "auditoria.json"
DEFAULT_RPC = "https://api.mainnet-beta.solana.com"


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _load_env() -> None:
    env = ROOT / ".env"
    if env.exists():
        for line in env.read_text(encoding="utf-8").splitlines():
            if "=" in line and not line.lstrip().startswith("#"):
                k, v = line.split("=", 1)
                os.environ.setdefault(k.strip(), v.strip())


def _rpc(cfg: dict) -> sources.SolanaRPC:
    return sources.SolanaRPC(os.environ.get("SOLANA_RPC_URL") or DEFAULT_RPC, cfg["rpc_min_interval_seconds"])


def _log(msg: str) -> None:
    line = f"{_now():%Y-%m-%d %H:%M:%S} {msg}"
    print(line, flush=True)
    JOURNAL.mkdir(parents=True, exist_ok=True)
    with (JOURNAL / "eventos.log").open("a", encoding="utf-8") as f:
        f.write(line + "\n")


def _rates(cfg: dict) -> tuple[float, float]:
    sol = sources.binance_price("SOLUSDT")
    try:
        brl = sources.binance_price("USDTBRL")
    except Exception:
        brl = cfg["paper"]["brl_per_usdt_fallback"]
    return sol, brl


def cmd_auditar(cfg: dict, args) -> int:
    limits = load_limits(ROOT / "config" / "limits.json")  # noqa: F841 (valida a config)
    rpc = _rpc(cfg)
    sol_usd, _ = _rates(cfg)
    since = _now() - timedelta(days=cfg["audit"]["days"])
    results = json.loads(AUDIT.read_text(encoding="utf-8")) if AUDIT.exists() else {}
    wallets = [w for w in cfg["wallets"] if not args.carteira or w["address"] == args.carteira]
    if not wallets:
        print("Nenhuma carteira em config/copy_trade.json -> \"wallets\".")
        return 1
    for w in wallets:
        addr = w["address"]
        swaps, before, seen = [], None, 0
        while seen < cfg["audit"]["max_transactions_per_wallet"]:
            page = rpc.signatures(addr, limit=1000, before=before)
            if not page:
                break
            for s in page:
                before = s["signature"]
                if s.get("blockTime") and datetime.fromtimestamp(s["blockTime"], timezone.utc) < since:
                    page = []
                    break
                if s.get("err") is None:
                    sw = parse_swap(rpc.transaction(s["signature"]), addr)
                    if sw:
                        swaps.append(sw)
                seen += 1
            if not page:
                break
        r = audit_wallet(addr, swaps, cfg["audit"], sol_usd)
        results[addr] = {"label": w.get("label", ""), "date": _now().date().isoformat(), "passed": r.passed,
                         "reasons": r.reasons, "closed_trades": r.n, "pnl_sol": round(r.pnl_sol, 3),
                         "win_rate": round(r.win_rate, 3), "profit_factor": round(min(r.profit_factor, 999), 2),
                         "median_hold_min": round(r.median_hold.total_seconds() / 60, 1),
                         "transactions_read": seen, "swaps": len(swaps)}
        verdict = "APROVADA" if r.passed else "reprovada: " + "; ".join(r.reasons)
        _log(f"auditoria {w.get('label') or addr[:6]}: {r.n} trades, {r.pnl_sol:+.2f} SOL, "
             f"acerto {r.win_rate:.0%} -> {verdict}")
    JOURNAL.mkdir(parents=True, exist_ok=True)
    AUDIT.write_text(json.dumps(results, indent=2, ensure_ascii=False), encoding="utf-8")
    _write_audit_md(results)
    return 0


def _write_audit_md(results: dict) -> None:
    rows = ["# Auditoria das carteiras (últimos 90 dias, on-chain)", "",
            "| Carteira | Trades | Resultado | Acerto | PF | Segura (mediana) | Situação |", "|---|---|---|---|---|---|---|"]
    for addr, r in results.items():
        sit = "aprovada" if r["passed"] else "; ".join(r["reasons"])
        rows.append(f"| {r['label'] or addr[:8]} `{addr[:6]}` | {r['closed_trades']} | {r['pnl_sol']:+.2f} SOL | "
                    f"{r['win_rate']:.0%} | {r['profit_factor']} | {r['median_hold_min']} min | {sit} |")
    (JOURNAL / "AUDITORIA.md").write_text("\n".join(rows) + "\n", encoding="utf-8")


def _followed(cfg: dict, include_all: bool) -> list[str]:
    results = json.loads(AUDIT.read_text(encoding="utf-8")) if AUDIT.exists() else {}
    return [w["address"] for w in cfg["wallets"] if include_all or results.get(w["address"], {}).get("passed")]


def _load_book(limits, cfg, brl: float) -> CopyBook:
    if STATE.exists():
        return CopyBook.from_dict(limits, cfg, json.loads(STATE.read_text(encoding="utf-8")))
    return CopyBook(limits, cfg, limits.capital_brl / brl)


def _save(book: CopyBook, cursors: dict, now: datetime, brl: float, followed: int) -> None:
    JOURNAL.mkdir(parents=True, exist_ok=True)
    data = book.to_dict() | {"cursors": cursors}
    tmp = STATE.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, indent=1, ensure_ascii=False), encoding="utf-8")
    tmp.replace(STATE)
    (JOURNAL / "ULTIMO.md").write_text(render(book, now, brl, followed), encoding="utf-8")


def enrich(sw, rpc, safety_cache: dict):
    """Preço/liquidez na DexScreener e, para compras, checagem on-chain do token."""
    market = pick_market(sources.dexscreener_pairs([sw.mint]), sw.mint)
    safety = None
    if sw.side == "buy" and market is not None:
        if sw.mint not in safety_cache:
            try:
                safety_cache[sw.mint] = safety_from_rpc(rpc.mint_info(sw.mint), rpc.largest_accounts(sw.mint),
                                                        rpc.supply(sw.mint), market.liquidity_base)
            except Exception as e:  # checagem falhou = token não passa
                _log(f"checagem do token {sw.mint[:6]} falhou: {e}")
                safety_cache[sw.mint] = None
        safety = safety_cache[sw.mint]
    return market, safety


def mark_open(book: CopyBook) -> None:
    mints = sorted({p.mint for p in book.open()})
    if not mints:
        return
    prices: dict = {}
    for p in sources.dexscreener_pairs(mints):
        m = pick_market([p], p.get("baseToken", {}).get("address"))
        if m and (m.mint not in prices or m.liquidity_usd > prices[m.mint][1]):
            prices[m.mint] = (m.price_usd, m.liquidity_usd)
    for ev in book.mark({k: v[0] for k, v in prices.items()}, _now()):
        _log(ev)


def cmd_vigiar(cfg: dict, args) -> int:
    limits = load_limits(ROOT / "config" / "limits.json")
    rpc = _rpc(cfg)
    wallets = _followed(cfg, args.incluir_reprovadas)
    if not wallets:
        print("Nenhuma carteira aprovada. Rode 'auditar' primeiro (ou use --incluir-reprovadas).")
        return 1
    sol_usd, brl = _rates(cfg)
    book = _load_book(limits, cfg, brl)
    cursors: dict = json.loads(STATE.read_text(encoding="utf-8")).get("cursors", {}) if STATE.exists() else {}
    safety_cache: dict = {}
    _log(f"vigiando {len(wallets)} carteiras a cada {cfg['poll_seconds']}s")
    cycles = 0
    while True:
        started = time.monotonic()
        now = _now()
        try:
            if cycles % 20 == 0:
                sol_usd, brl = _rates(cfg)
            for addr in wallets:
                page = rpc.signatures(addr, limit=25, until=cursors.get(addr))
                if not page:
                    continue
                first_run = addr not in cursors
                cursors[addr] = page[0]["signature"]
                if first_run:
                    continue  # só marca o ponto de partida; não copia o passado
                for s in reversed(page):
                    if s.get("err") is not None:
                        continue
                    sw = parse_swap(rpc.transaction(s["signature"]), addr)
                    if sw is None:
                        continue
                    market, safety = enrich(sw, rpc, safety_cache)
                    for ev in book.on_swap(sw, market, safety, _now(), sol_usd):
                        _log(ev)
            mark_open(book)
            _save(book, cursors, _now(), brl, len(wallets))
        except Exception as e:
            _log(f"erro no ciclo (segue no próximo): {e}")
        cycles += 1
        if args.ciclos and cycles >= args.ciclos:
            return 0
        time.sleep(max(1.0, cfg["poll_seconds"] - (time.monotonic() - started)))


def cmd_relatorio(cfg: dict, args) -> int:
    limits = load_limits(ROOT / "config" / "limits.json")
    brl = cfg["paper"]["brl_per_usdt_fallback"]
    book = _load_book(limits, cfg, brl)
    text = render(book, _now(), brl, len(_followed(cfg, False)))
    JOURNAL.mkdir(parents=True, exist_ok=True)
    (JOURNAL / "ULTIMO.md").write_text(text, encoding="utf-8")
    print(text)
    return 0


def main(argv: list[str] | None = None) -> int:
    _load_env()
    ap = argparse.ArgumentParser(prog="python -m trader_core.copytrade")
    sub = ap.add_subparsers(dest="cmd", required=True)
    a = sub.add_parser("auditar")
    a.add_argument("--carteira")
    v = sub.add_parser("vigiar")
    v.add_argument("--incluir-reprovadas", action="store_true")
    v.add_argument("--ciclos", type=int, default=0, help="para depois de N ciclos (0 = sem fim)")
    sub.add_parser("relatorio")
    sub.add_parser("script-fomo", help="imprime scripts/fomo_poller.js com a lista de traders preenchida")
    po = sub.add_parser("ponte", help="recebe os trades da fomo lidos na sua aba logada e simula")
    po.add_argument("--incluir-reprovados", action="store_true")
    po.add_argument("--reauditar", action="store_true", help="descarta as auditorias já feitas hoje")
    args = ap.parse_args(argv)
    cfg = json.loads(CFG.read_text(encoding="utf-8"))
    if args.cmd == "script-fomo":
        js = (ROOT / "scripts" / "fomo_poller.js").read_text(encoding="utf-8")
        audits = json.loads(STATE.read_text(encoding="utf-8")).get("fomo_audits", {}) if STATE.exists() else {}
        approved = [h for h in cfg["fomo"]["traders"] if audits.get(h, {}).get("passed")]
        print(js.replace("__TRADERS__", json.dumps(cfg["fomo"]["traders"]))
                .replace("__APROVADOS__", json.dumps(approved))
                .replace("__POLL__", str(int(cfg["fomo"]["poll_seconds"]))))
        return 0
    if args.cmd == "ponte":
        from .ponte import run
        return run(cfg, args)
    return {"auditar": cmd_auditar, "vigiar": cmd_vigiar, "relatorio": cmd_relatorio}[args.cmd](cfg, args)


if __name__ == "__main__":
    sys.exit(main())
