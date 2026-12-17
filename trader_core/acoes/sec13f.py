"""Leitura dos "Form 13F Data Sets" da SEC (um ZIP por trimestre com tabelas TSV).

Cada ZIP traz SUBMISSION, COVERPAGE, SUMMARYPAGE e INFOTABLE, ligados por
ACCESSION_NUMBER. Aqui ficam só carteiras originais (13F-HR, sem emendas), só
ações (SH) e sem opções (PUTCALL vazio), somadas por CUSIP.

Armadilha conhecida: até o fim de 2022 o campo VALUE vinha em milhares de
dólares; a partir de 03/01/2023 vem em dólares, mas alguns gestores
continuaram em milhares. `fator_escala` decide pelo preço implícito.
"""
from __future__ import annotations

import csv
import zipfile
from pathlib import Path

import pandas as pd

MUDANCA_ESCALA = pd.Timestamp("2023-01-03")
COLUNAS = ["accession", "cik", "gestor", "periodo", "data_arquivo", "cusip", "emissor",
           "valor_usd", "acoes"]


def _data(serie: pd.Series) -> pd.Series:
    d = pd.to_datetime(serie, format="%d-%b-%Y", errors="coerce")
    falta = d.isna() & serie.notna()
    if falta.any():
        d[falta] = pd.to_datetime(serie[falta], errors="coerce")
    return d


def fator_escala(valores: pd.Series, acoes: pd.Series, data_arquivo: pd.Timestamp) -> int:
    """1 se VALUE está em dólares, 1000 se está em milhares."""
    if data_arquivo < MUDANCA_ESCALA:
        return 1000
    ok = acoes > 0
    if not ok.any():
        return 1
    preco = (valores[ok] / acoes[ok]).median()
    return 1000 if preco < 1.0 else 1


def reduzir_tabelas(sub: pd.DataFrame, cover: pd.DataFrame, info: pd.DataFrame,
                    max_posicoes: int | None = None, min_aum_usd: float = 0.0) -> pd.DataFrame:
    sub = sub.rename(columns=str.upper)
    cover = cover.rename(columns=str.upper)
    info = info.rename(columns=str.upper)

    s = sub[sub["SUBMISSIONTYPE"].str.strip() == "13F-HR"].copy()
    s = s.merge(cover[["ACCESSION_NUMBER", "ISAMENDMENT", "FILINGMANAGER_NAME"]],
                on="ACCESSION_NUMBER", how="left")
    s = s[s["ISAMENDMENT"].fillna("N").str.upper() != "Y"]
    s["data_arquivo"] = _data(s["FILING_DATE"])
    s["periodo"] = _data(s["PERIODOFREPORT"])
    s["cik"] = s["CIK"].astype(str).str.lstrip("0")

    i = info[info["ACCESSION_NUMBER"].isin(s["ACCESSION_NUMBER"])].copy()
    i = i[(i["SSHPRNAMTTYPE"].fillna("").str.upper() == "SH")
          & (i["PUTCALL"].fillna("").str.strip() == "")]
    i["valor"] = pd.to_numeric(i["VALUE"], errors="coerce").fillna(0.0)
    i["acoes"] = pd.to_numeric(i["SSHPRNAMT"], errors="coerce").fillna(0.0)
    i["cusip"] = i["CUSIP"].astype(str).str.strip().str.upper()
    agg = (i.groupby(["ACCESSION_NUMBER", "cusip"], as_index=False)
             .agg(emissor=("NAMEOFISSUER", "first"), valor=("valor", "sum"), acoes=("acoes", "sum")))

    meta = s.set_index("ACCESSION_NUMBER")
    partes = []
    for acc, g in agg.groupby("ACCESSION_NUMBER"):
        m = meta.loc[acc]
        if isinstance(m, pd.DataFrame):
            m = m.iloc[0]
        fator = fator_escala(g["valor"], g["acoes"], m["data_arquivo"])
        g = g.assign(valor_usd=g["valor"] * fator)
        if max_posicoes is not None and len(g) > max_posicoes:
            continue
        if g["valor_usd"].sum() < min_aum_usd:
            continue
        partes.append(g.assign(accession=acc, cik=m["cik"], gestor=m["FILINGMANAGER_NAME"],
                               periodo=m["periodo"], data_arquivo=m["data_arquivo"]))
    if not partes:
        return pd.DataFrame(columns=COLUNAS)
    return pd.concat(partes, ignore_index=True)[COLUNAS]


def _ler_tsv(z: zipfile.ZipFile, nome: str, colunas: list[str] | None = None) -> pd.DataFrame:
    alvo = next(n for n in z.namelist() if Path(n).name.upper() == f"{nome}.TSV")
    with z.open(alvo) as f:
        return pd.read_csv(f, sep="\t", dtype=str, quoting=csv.QUOTE_NONE, usecols=colunas,
                           encoding="latin-1", on_bad_lines="skip", keep_default_na=False,
                           na_values=[""])


def reduzir_zip(caminho: str | Path, max_posicoes: int = 50, min_aum_usd: float = 5e8) -> pd.DataFrame:
    """Lê um ZIP trimestral e devolve só as carteiras pequenas o bastante para a pesquisa."""
    with zipfile.ZipFile(caminho) as z:
        sub = _ler_tsv(z, "SUBMISSION")
        cover = _ler_tsv(z, "COVERPAGE")
        info = _ler_tsv(z, "INFOTABLE", ["ACCESSION_NUMBER", "NAMEOFISSUER", "CUSIP", "VALUE",
                                         "SSHPRNAMT", "SSHPRNAMTTYPE", "PUTCALL"])
    return reduzir_tabelas(sub, cover, info, max_posicoes=max_posicoes, min_aum_usd=min_aum_usd)
