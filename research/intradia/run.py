"""Reproduz a frente inteira: python research/intradia/run.py  (descoberta -> sanidade -> validação única)."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import d1_orb, d2_calendario, d3_momentum, d4_sanidade, validar  # noqa: E402

if __name__ == "__main__":
    for mod in (d1_orb, d2_calendario, d3_momentum, d4_sanidade, validar):
        print(f"\n{'=' * 30} {mod.__name__} {'=' * 30}")
        mod.main()
