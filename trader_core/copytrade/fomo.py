"""Coleta carteiras do ranking da fomo com Playwright, no SEU computador e com o SEU login.

    python -m pip install playwright && python -m playwright install chromium
    python -m trader_core.copytrade.fomo            # abre o navegador; você entra na fomo
    python -m trader_core.copytrade.fomo --aplicar  # idem e grava as carteiras na config

O ranking da fomo só aparece com login (Google ou Apple). O script abre um Chromium visível
com um perfil próprio (.fomo-profile/, fora do Git): você faz o login uma vez nessa janela,
e o script nunca vê nem guarda senha. Depois ele percorre o ranking, abre cada perfil e
extrai apenas endereços Solana (texto base58) e o apelido. Tudo que vem da fomo é dado não
confiável: nenhum texto de perfil é interpretado, só endereços validados por formato.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
import time
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CFG = ROOT / "config" / "copy_trade.json"
OUT = ROOT / "journal" / "copy" / "fomo_candidatos.json"
PROFILE_DIR = ROOT / ".fomo-profile"
HOME = "https://fomo.family/"

B58 = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz"
ADDR_RE = re.compile(rf"(?<![{B58}])[{B58}]{{32,44}}(?![{B58}])")
EXPLORER_RE = re.compile(rf"(?:solscan\.io|explorer\.solana\.com|solana\.fm|orb\.helius\.dev)/(?:account|address)/([{B58}]{{32,44}})")
HANDLE_RE = re.compile(r"^[A-Za-z0-9_.]{1,30}$")
IGNORE = {
    "So11111111111111111111111111111111111111112", "EPjFWrd5AufqSNqeM2qFBkqeoHKs4gSNC1nkDkz2pCrn",
    "Es9vMFrzaCERmJfrF4H2FYD4KCoNkY11McCe8BenwNYB", "11111111111111111111111111111111",
    "TokenkegQfeZyiNwAJbNbGKPFXCWuBvf9Ss623VQ5DA", "TokenzQdBNbLqP5VEhdkAS6EPFLC1PE1hqCi2AWnZ8kW",
}


def _b58_ok(s: str) -> bool:
    """Endereço Solana: 32 bytes em base58."""
    n = 0
    for ch in s:
        n = n * 58 + B58.index(ch)
    lead = len(s) - len(s.lstrip("1"))
    return lead + (n.bit_length() + 7) // 8 == 32


def extract_addresses(html: str) -> list[str]:
    """Endereços Solana numa página de perfil. Links de explorer vêm primeiro (mais confiáveis)."""
    ordered: list[str] = []
    for a in EXPLORER_RE.findall(html) + ADDR_RE.findall(html):
        if a not in IGNORE and a not in ordered and _b58_ok(a):
            ordered.append(a)
    return ordered


USER_KEYS = ("username", "handle", "user_name", "displayname", "display_name", "name")


def wallets_from_json(obj, out: dict[str, str] | None = None) -> dict[str, str]:
    """Percorre um JSON da API da fomo e junta {endereço Solana: apelido}.

    A interface mostra o endereço mascarado, mas as respostas da API costumam trazer o
    completo junto do usuário. Só conta campo cujo nome fala de endereço/carteira e cujo
    valor é um endereço Solana válido; o apelido só entra se tiver formato de apelido.
    """
    out = {} if out is None else out
    if isinstance(obj, list):
        for x in obj:
            wallets_from_json(x, out)
    elif isinstance(obj, dict):
        handle = ""
        for k, v in obj.items():
            if k.lower() in USER_KEYS and isinstance(v, str) and HANDLE_RE.match(v.lstrip("@")):
                handle = v.lstrip("@")
                break
        for k, v in obj.items():
            kl = k.lower()
            if (isinstance(v, str) and any(t in kl for t in ("address", "wallet", "sol", "pubkey"))
                    and ADDR_RE.fullmatch(v) and v not in IGNORE and _b58_ok(v)):
                out.setdefault(v, handle)
            elif isinstance(v, (dict, list)):
                wallets_from_json(v, out)
    return out


def profile_links(hrefs: list[str]) -> list[str]:
    """Links de perfil do ranking (formatos /@apelido ou /u/... /profile/...), sem repetir."""
    out = []
    for h in hrefs:
        path = h.split("fomo.family", 1)[-1] if "fomo.family" in h else h
        if re.match(r"^/(@[^/?#]+|u/[^/?#]+|user/[^/?#]+|profile/[^/?#]+|trader/[^/?#]+)/?$", path):
            url = "https://fomo.family" + path.rstrip("/")
            if url not in out:
                out.append(url)
    return out


def handle_from_url(url: str) -> str:
    h = url.rstrip("/").rsplit("/", 1)[-1].lstrip("@")
    return h if HANDLE_RE.match(h) else ""


def merge_wallets(cfg: dict, found: list[dict]) -> int:
    have = {w["address"] for w in cfg["wallets"]}
    added = 0
    for f in found:
        if f["address"] not in have:
            cfg["wallets"].append({"address": f["address"], "label": f"fomo @{f['handle']}" if f["handle"] else "fomo",
                                   "added": date.today().isoformat()})
            have.add(f["address"])
            added += 1
    return added


CHROME_PATHS = [
    r"C:\Program Files\Google\Chrome\Application\chrome.exe",
    r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
    r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
    r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
    "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
    "/usr/bin/google-chrome",
]


def find_real_browser() -> str | None:
    env = os.environ.get("BROWSER_PATH")
    if env:
        return env
    local = os.environ.get("LOCALAPPDATA")
    extra = [os.path.join(local, "Google", "Chrome", "Application", "chrome.exe")] if local else []
    return next((c for c in extra + CHROME_PATHS if os.path.exists(c)), None)


def launch_real_browser(port: int) -> None:
    """Abre o Chrome/Edge instalado como um navegador comum (sem automação), com porta de
    depuração local. O Google aceita o login nele; o Playwright só se conecta depois."""
    import subprocess
    exe = find_real_browser()
    if not exe:
        raise SystemExit("Não achei Chrome nem Edge. Informe o caminho em BROWSER_PATH.")
    profile = ROOT / ".fomo-profile-real"
    subprocess.Popen([exe, f"--remote-debugging-port={port}", "--remote-debugging-address=127.0.0.1",
                      f"--user-data-dir={profile}", "--no-first-run", HOME])


def collect(max_traders: int, headless: bool, wait_minutes: float = 0, real_port: int = 0) -> list[dict]:
    from playwright.sync_api import sync_playwright

    found: list[dict] = []
    with sync_playwright() as p:
        if real_port:
            launch_real_browser(real_port)
            print("\nAbri o seu Chrome/Edge normal numa janela nova. Faça o login na fomo NELA.")
            if not wait_minutes:
                input("Quando estiver logado e com o ranking na tela, volte aqui e aperte Enter... ")
            else:
                time.sleep(5)
            browser = p.chromium.connect_over_cdp(f"http://127.0.0.1:{real_port}")
            ctx = browser.contexts[0]
        else:
            ctx = p.chromium.launch_persistent_context(str(PROFILE_DIR), headless=headless,
                                                       executable_path=os.environ.get("CHROMIUM_PATH") or None,
                                                       viewport={"width": 1280, "height": 900})
        page = next((pg for pg in ctx.pages if "fomo.family" in pg.url), None) or \
            (ctx.pages[0] if ctx.pages else ctx.new_page())
        seen_api: dict[str, str] = {}

        def on_response(resp):
            if "json" not in (resp.headers.get("content-type") or "") or "fomo" not in resp.url:
                return
            try:
                wallets_from_json(resp.json(), seen_api)
            except Exception:
                pass

        page.on("response", on_response)
        if not real_port:
            page.goto(HOME)
        print("\n1) Na janela que abriu, faça login na fomo (Google ou Apple), se ainda não estiver logado.")
        print("2) Abra o RANKING (leaderboard) no período que quiser (ex.: 30 dias) e role até ver os traders.")
        if wait_minutes:
            print(f"3) Esperando até {wait_minutes:.0f} min o ranking aparecer na janela (não precisa apertar nada)...")
            deadline = time.monotonic() + wait_minutes * 60
            while time.monotonic() < deadline:
                page.wait_for_timeout(5000)
                try:
                    hrefs = page.eval_on_selector_all("a[href]", "els => els.map(e => e.getAttribute('href'))")
                except Exception:
                    continue  # página navegando (login)
                if len(profile_links(hrefs)) >= 5:
                    page.wait_for_timeout(3000)
                    break
        elif not real_port:
            input("3) Quando o ranking estiver na tela, volte aqui e aperte Enter... ")
        if real_port:   # recarrega para capturar as respostas da API do ranking
            page = next((pg for pg in ctx.pages if "fomo.family" in pg.url), page)
            page.on("response", on_response)
            page.reload()
            page.wait_for_timeout(4000)
        for _ in range(10):  # rola para carregar mais linhas
            page.mouse.wheel(0, 4000)
            page.wait_for_timeout(600)
        hrefs = page.eval_on_selector_all("a[href]", "els => els.map(e => e.getAttribute('href'))")
        links = profile_links(hrefs)[:max_traders]
        if not links:
            print("Não achei links de perfil nesta tela. Abra o ranking e rode de novo, "
                  "ou mande para o Claude o arquivo journal/copy/fomo_ranking.html.")
            OUT.parent.mkdir(parents=True, exist_ok=True)
            (OUT.parent / "fomo_ranking.html").write_text(page.content(), encoding="utf-8")
        for i, url in enumerate(links, 1):
            page.goto(url)
            page.wait_for_timeout(2500)
            handle = handle_from_url(url)
            from_api = [a for a, h in seen_api.items() if h and h.lower() == handle.lower()]
            addrs = from_api + [a for a in extract_addresses(page.content()) if a not in from_api]
            print(f"[{i}/{len(links)}] @{handle or '?'}: {addrs[0] if addrs else 'sem endereço visível'}")
            if addrs:
                found.append({"handle": handle, "profile": url, "address": addrs[0],
                              "rank": i, "outros_enderecos": addrs[1:4]})
        if real_port:
            browser.close()   # só desconecta; a janela do Chrome continua aberta
        else:
            ctx.close()
    have = {f["address"] for f in found}
    for addr, handle in seen_api.items():   # endereços completos vistos nas respostas da API
        if addr not in have:
            found.append({"handle": handle, "profile": "", "address": addr, "rank": None, "origem": "api"})
    return found


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m trader_core.copytrade.fomo")
    ap.add_argument("--max", type=int, default=20, help="quantos traders do topo do ranking (padrão 20)")
    ap.add_argument("--aplicar", action="store_true", help="grava as carteiras em config/copy_trade.json")
    ap.add_argument("--esperar", type=float, default=0,
                    help="em vez de Enter, espera até N minutos o ranking aparecer na janela")
    ap.add_argument("--navegador-real", action="store_true",
                    help="usa o Chrome/Edge instalado (o Google recusa login no Chromium automatizado)")
    ap.add_argument("--headless", action="store_true", help="sem janela (só depois do primeiro login)")
    args = ap.parse_args(argv)
    found = collect(args.max, args.headless, args.esperar, 9222 if args.navegador_real else 0)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(found, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"\n{len(found)} carteiras salvas em {OUT.relative_to(ROOT)}")
    if args.aplicar and found:
        cfg = json.loads(CFG.read_text(encoding="utf-8"))
        n = merge_wallets(cfg, found)
        CFG.write_text(json.dumps(cfg, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        print(f"{n} carteiras novas em config/copy_trade.json. Próximo passo: "
              "python -m trader_core.copytrade auditar")
    return 0


if __name__ == "__main__":
    sys.exit(main())
