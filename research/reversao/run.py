"""Reproduz a frente inteira: python research/reversao/run.py  (~2 min)
1) descoberta.py: 804 variantes só em 2020-2023 -> out/descoberta.csv
2) sanidade.py: testes de sanidade das 4 escolhidas, na descoberta -> out/sanidade_descoberta.csv
3) validacao.py: as 4 escolhidas em 2024-2025 (única olhada) -> out/validacao.csv
4) sanidade na validação (só diagnóstico, nenhuma escolha feita com ela) -> out/sanidade_validacao.csv
"""
import descoberta
import sanidade
import validacao
import lib

if __name__ == "__main__":
    descoberta.main()
    sanidade.main(lib.DISC, "descoberta")
    validacao.main()
    sanidade.main(lib.VAL, "validacao")
