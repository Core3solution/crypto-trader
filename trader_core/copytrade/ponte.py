"""Ponte local: recebe da sua aba logada da fomo os trades dos traders seguidos e simula.

O login da fomo fica só no navegador (a própria fomo renova). A política de segurança da
fomo (CSP) não deixa a aba falar com 127.0.0.1, e isso não é contornado: o script da aba
(scripts/fomo_poller.js) salva a cada ciclo um arquivo fomo-ponte-*.json na pasta de
Downloads, e a ponte lê, processa e apaga só esses arquivos. O servidor HTTP continua
disponível para quem preferir colar o JSON manualmente ou para testes.
Aqui só entra JSON; nada daqui é executado como instrução. Nenhuma ordem é enviada.
"""
from __future__ import annotations

import json
import os
import threading
from pathlib import Path
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from ..limits import load_limits
from . import __main__ as cli
from .engine import CopyBook
from .fomo_feed import audit_fomo, diff, parse_trades

ORIGIN = "https://fomo.family"
MAX_BODY = 2_000_000


class Ponte:
    def __init__(self, cfg: dict, include_rejected: bool = False, reaudit: bool = False):
        self.cfg = cfg
        self.fcfg = cfg["fomo"]
        self.include_rejected = include_rejected
        self.limits = load_limits(cli.ROOT / "config" / "limits.json")
        self.sol_usd, self.brl = cli._rates(cfg)
        self.book = cli._load_book(self.limits, cfg, self.brl)
        st = json.loads(cli.STATE.read_text(encoding="utf-8")) if cli.STATE.exists() else {}
        self.snaps: dict = st.get("fomo_snapshots", {})
        self.audits: dict = {} if reaudit else st.get("fomo_audits", {})
        self.rpc = cli._rpc(cfg)
        self.safety_cache: dict = {}
        self.lock = threading.Lock()
        self.last_seen: dict[str, float] = {}
        self._warned = False

    def is_stale(self, now: float) -> bool:
        """Sem aprovados a aba só lê uma vez por dia; com aprovados, a cada poll_seconds."""
        if not self.last_seen:
            return False
        newest = max(self.last_seen.values())
        approved = [h for h in self.fcfg["traders"] if self.followed(h)]
        limit = 10 * self.fcfg["poll_seconds"] if approved else 25 * 3600
        return now - newest > limit

    def followed(self, handle: str) -> bool:
        a = self.audits.get(handle)
        return bool(a and (a["passed"] or self.include_rejected))

    def on_trades(self, handle: str, closed_count: int, response_object: dict) -> list[str]:
        if handle not in self.fcfg["traders"]:
            return [f"ignorado: {handle[:30]} não está em config/copy_trade.json"]
        trades = parse_trades(response_object)
        out = []
        with self.lock:
            self.last_seen[handle] = time.time()
            self._warned = False
            today = cli._now().date().isoformat()
            if self.audits.get(handle, {}).get("date") != today:
                r = audit_fomo(handle, trades, closed_count, self.fcfg["audit"], self.sol_usd)
                self.audits[handle] = {"date": today, "passed": r.passed, "reasons": r.reasons,
                                       "visible_closed": r.n, "closed_count": closed_count,
                                       "pnl_usd": round(r.pnl_sol * self.sol_usd), "win_rate": round(r.win_rate, 3),
                                       "profit_factor": round(min(r.profit_factor, 999), 2),
                                       "median_hold_h": round(r.median_hold.total_seconds() / 3600, 1)}
                verdict = ("APROVADO (para receber sinais dele, gere o leitor de novo com 'script-fomo' "
                           "e cole na aba da fomo)") if r.passed else "reprovado: " + "; ".join(r.reasons)
                out.append(f"auditoria @{handle}: {verdict}")
                self._write_audit_md()
            self.snaps[handle], events = diff(handle, self.snaps.get(handle), trades)
            if self.followed(handle):
                for sw in events:
                    market, safety = cli.enrich(sw, self.rpc, self.safety_cache)
                    out += self.book.on_swap(sw, market, safety, cli._now(), self.sol_usd)
            self._save()
        for line in out:
            cli._log(line)
        return out

    def tick(self) -> None:
        with self.lock:
            try:
                self.sol_usd, self.brl = cli._rates(self.cfg)
                cli.mark_open(self.book)
            except Exception as e:
                cli._log(f"erro ao atualizar preços: {e}")
            if self.is_stale(time.time()) and not self._warned:
                cli._log("a aba da fomo parou de mandar dados (aba fechada, PC suspenso ou login expirou?)")
                self._warned = True
            self._save()

    def _save(self) -> None:
        followed = sum(1 for h in self.fcfg["traders"] if self.followed(h))
        cli._save(self.book, {}, cli._now(), self.brl, followed)
        st = json.loads(cli.STATE.read_text(encoding="utf-8"))
        st["fomo_snapshots"], st["fomo_audits"] = self.snaps, self.audits
        cli.STATE.write_text(json.dumps(st, indent=1, ensure_ascii=False), encoding="utf-8")

    def _write_audit_md(self) -> None:
        rows = ["# Auditoria dos traders da fomo (trades fechados que a fomo mostra)", "",
                "| Trader | Fechados (visíveis/total) | Resultado | Acerto | PF | Segura (mediana) | Situação |",
                "|---|---|---|---|---|---|---|"]
        for h, a in sorted(self.audits.items(), key=lambda x: -x[1]["pnl_usd"]):
            sit = "aprovado" if a["passed"] else "; ".join(a["reasons"])
            rows.append(f"| @{h} | {a['visible_closed']}/{a['closed_count']} | {a['pnl_usd']:+,} USD | "
                        f"{a['win_rate']:.0%} | {a['profit_factor']} | {a['median_hold_h']} h | {sit} |")
        (cli.JOURNAL / "AUDITORIA_FOMO.md").write_text("\n".join(rows) + "\n", encoding="utf-8")


def process_drop_file(ponte: Ponte, path: Path) -> int:
    """Lê um fomo-ponte-*.json salvo pela aba: {"traders": {handle: {closedCount, responseObject}}}."""
    if path.stat().st_size > 20 * MAX_BODY:
        cli._log(f"arquivo grande demais ignorado: {path.name}")
        path.unlink()
        return 0
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (ValueError, OSError):
        return 0   # ainda sendo gravado; tenta no próximo ciclo
    n = 0
    for handle, item in (data.get("traders") or {}).items():
        if isinstance(item, dict):
            ponte.on_trades(str(handle)[:40], int(item.get("closedCount") or 0), item.get("responseObject") or {})
            n += 1
    if data.get("status"):
        cli._log(f"aba da fomo: {str(data['status'])[:200]}")
    path.unlink()
    return n


def watch_downloads(ponte: Ponte, folder: Path) -> None:
    while True:
        for f in sorted(folder.glob("fomo-ponte-*.json")):
            if time.time() - f.stat().st_mtime < 2:
                continue
            try:
                process_drop_file(ponte, f)
            except Exception as e:
                cli._log(f"erro lendo {f.name}: {e}")
        time.sleep(3)


def make_handler(ponte: Ponte):
    class H(BaseHTTPRequestHandler):
        def _cors(self):
            self.send_header("Access-Control-Allow-Origin", ORIGIN)
            self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
            self.send_header("Access-Control-Allow-Headers", "content-type")
            self.send_header("Access-Control-Allow-Private-Network", "true")

        def _json(self, code: int, obj) -> None:
            body = json.dumps(obj, ensure_ascii=False).encode()
            self.send_response(code)
            self._cors()
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_OPTIONS(self):
            self.send_response(204)
            self._cors()
            self.end_headers()

        def do_GET(self):
            if self.path == "/config":
                return self._json(200, {"traders": ponte.fcfg["traders"], "poll_seconds": ponte.fcfg["poll_seconds"]})
            return self._json(404, {"erro": "não encontrado"})

        def do_POST(self):
            if self.headers.get("Origin") not in (ORIGIN, None):
                return self._json(403, {"erro": "origem não permitida"})
            n = int(self.headers.get("Content-Length") or 0)
            if n <= 0 or n > MAX_BODY:
                return self._json(413, {"erro": "corpo inválido"})
            try:
                data = json.loads(self.rfile.read(n))
            except ValueError:
                return self._json(400, {"erro": "json inválido"})
            if self.path == "/status":
                cli._log(f"aba da fomo: {str(data.get('msg', ''))[:200]}")
                return self._json(200, {"ok": True})
            if self.path != "/trades" or not isinstance(data, dict):
                return self._json(404, {"erro": "não encontrado"})
            try:
                out = ponte.on_trades(str(data.get("handle", ""))[:40], int(data.get("closedCount") or 0),
                                      data.get("responseObject") or {})
            except Exception as e:
                cli._log(f"erro processando @{str(data.get('handle'))[:40]}: {e}")
                return self._json(500, {"erro": str(e)[:200]})
            return self._json(200, {"eventos": out})

        def log_message(self, *a):  # silencioso; o diário fica em journal/copy/eventos.log
            pass
    return H


def run(cfg: dict, args) -> int:
    ponte = Ponte(cfg, include_rejected=getattr(args, "incluir_reprovados", False),
                  reaudit=getattr(args, "reauditar", False))
    port = cfg["fomo"]["port"]
    srv = ThreadingHTTPServer(("127.0.0.1", port), make_handler(ponte))
    cli._log(f"ponte ouvindo em http://127.0.0.1:{port} ({len(cfg['fomo']['traders'])} traders na lista)")
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    folder = Path(os.path.expanduser(cfg["fomo"].get("download_dir") or "~/Downloads"))
    cli._log(f"lendo arquivos fomo-ponte-*.json em {folder}")
    threading.Thread(target=watch_downloads, args=(ponte, folder), daemon=True).start()
    try:
        while True:
            time.sleep(cfg["fomo"]["poll_seconds"])
            ponte.tick()
    except KeyboardInterrupt:
        srv.shutdown()
    return 0
