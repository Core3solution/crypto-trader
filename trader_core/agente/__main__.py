"""`python -m trader_core.agente <comando>`."""
import sys

from .cli import main

# saída redirecionada no Windows usa cp1252: texto de estudo com outros caracteres não pode derrubar
for fluxo in (sys.stdout, sys.stderr):
    if hasattr(fluxo, "reconfigure"):
        fluxo.reconfigure(encoding="utf-8", errors="replace")

sys.exit(main(sys.argv[1:]))
