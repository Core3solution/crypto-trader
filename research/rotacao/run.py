"""Reproduz toda a frente: python research/rotacao/run.py
1) painéis diários (cache/), 2) grades na descoberta, 3) sanidade na descoberta, 4) validação das 7 variantes fixadas."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import dados, descoberta, sanidade, validacao  # noqa: E401,E402

if __name__ == "__main__":
    dados.get()
    print("#" * 30, "FASE 1: DESCOBERTA (2020-2023)"); descoberta.main()
    print("#" * 30, "FASE 1b: SANIDADE (descoberta)"); sanidade.main()
    print("#" * 30, "FASE 2: VALIDAÇÃO (7 variantes fixadas)"); validacao.main()
