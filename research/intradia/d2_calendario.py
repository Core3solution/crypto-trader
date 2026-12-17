"""Hipótese 2 (DESCOBERTA 2020-2023): efeitos de calendário em 23 moedas (1h). Não carrega 2024+.

Tudo é medido numa carteira de pesos iguais das moedas disponíveis em cada hora (evita inflar o t
com a correlação entre moedas). Custo de ida e volta: 0,30% (1,10% nas memes) -> usamos 0,30% como piso.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

import lib
from lib import common

START, MID = "2020-01-01", "2022-01-01"
RT = 0.003
HOLDS_H = [1, 2, 3, 4, 6, 8, 12, 24]


def panel(end: str, kind: str = "1h") -> tuple[pd.DataFrame, pd.DataFrame]:
    syms = [s for s in common.available(kind) if s.endswith("USDT")]
    o = pd.DataFrame({s: lib.load_1h(s, end, kind)["open"] for s in syms}).loc[START:]
    c = pd.DataFrame({s: lib.load_1h(s, end, kind)["close"] for s in syms}).loc[START:]
    return o, c


def tstat(x: pd.Series) -> float:
    x = x.dropna()
    return float(x.mean() / (x.std(ddof=1) / np.sqrt(len(x)))) if len(x) > 2 and x.std() > 0 else np.nan


def window_table(o: pd.DataFrame, weekday: bool = False) -> pd.DataFrame:
    """Comprar na abertura da hora h (ou de dia-da-semana d às 00h) e vender n horas depois (abertura)."""
    rows = []
    ew = {}
    for n in HOLDS_H + ([48, 72] if weekday else []):
        ew[n] = (o.shift(-n) / o - 1).mean(axis=1)   # retorno futuro de n horas, média entre moedas
    for n, r in ew.items():
        r = r.dropna()
        keys = r.index.dayofweek if weekday else r.index.hour
        sel = r[r.index.hour == 0] if weekday else r
        keys = sel.index.dayofweek if weekday else sel.index.hour
        base = sel.mean()
        for k, g in sel.groupby(keys):
            a, b = g[:MID], g[MID:]
            b = b[b.index >= MID]
            a = a[a.index < MID]
            rows.append({"chave": int(k), "horas": n, "n": len(g), "bruto": g.mean(), "liq": g.mean() - RT,
                         "excesso_vs_base": g.mean() - base, "t_excesso": tstat(g - base),
                         "bruto_2020_21": a.mean(), "bruto_2022_23": b.mean(),
                         "exc_2020_21": a.mean() - sel[sel.index < MID].mean(),
                         "exc_2022_23": b.mean() - sel[sel.index >= MID].mean()})
    return pd.DataFrame(rows)


def main() -> None:
    pd.set_option("display.width", 250, "display.max_columns", 40, "display.float_format", "{:.5f}".format)
    o, c = panel(lib.DISC_END)
    print("moedas:", o.shape[1], "| horas:", len(o))
    r1 = (c / o - 1).mean(axis=1)

    print("\n--- Retorno médio da carteira por hora do dia (UTC), em % ---")
    t = pd.DataFrame({
        "media_%": r1.groupby(r1.index.hour).mean() * 100,
        "t": r1.groupby(r1.index.hour).apply(tstat),
        "2020_21_%": r1[:MID][r1[:MID].index < MID].groupby(lambda x: x.hour).mean() * 100,
        "2022_23_%": r1[MID:].groupby(lambda x: x.hour).mean() * 100,
    })
    print(t.round(4).T.to_string())
    print("correlação do perfil horário entre 2020-21 e 2022-23:", round(t["2020_21_%"].corr(t["2022_23_%"]), 3))
    t.to_csv(lib.OUT / "d2_hora_do_dia.csv")

    hw = window_table(o)
    hw.to_csv(lib.OUT / "d2_janelas_hora.csv", index=False)
    print(f"\n--- Janelas (hora de entrada x duração): {len(hw)} variantes ---")
    print("com líquido > 0:", int((hw.liq > 0).sum()),
          "| líquido > 0 nas duas metades:", int(((hw.bruto_2020_21 > RT) & (hw.bruto_2022_23 > RT)).sum()),
          "| excesso sobre a base > 0,30% :", int((hw.excesso_vs_base > RT).sum()))
    print(hw.sort_values("excesso_vs_base", ascending=False).head(12).to_string(index=False))
    print("maior |t| do excesso:", round(hw.t_excesso.abs().max(), 2), "em", len(hw), "testes (esperado por acaso ~3)")

    d = (o.shift(-24) / o - 1).mean(axis=1)
    d = d[d.index.hour == 0].dropna()
    print("\n--- Retorno diário (00h->00h UTC) da carteira por dia da semana (0=seg), % ---")
    dw = pd.DataFrame({
        "media_%": d.groupby(d.index.dayofweek).mean() * 100, "t": d.groupby(d.index.dayofweek).apply(tstat),
        "2020_21_%": d[d.index < MID].groupby(lambda x: x.dayofweek).mean() * 100,
        "2022_23_%": d[d.index >= MID].groupby(lambda x: x.dayofweek).mean() * 100,
    })
    for y in range(2020, 2024):
        dy = d[d.index.year == y]
        dw[f"{y}_%"] = dy.groupby(dy.index.dayofweek).mean() * 100
    print(dw.round(3).T.to_string())
    dw.to_csv(lib.OUT / "d2_dia_da_semana.csv")
    ww = window_table(o, weekday=True)
    ww.to_csv(lib.OUT / "d2_janelas_dia_semana.csv", index=False)
    print(f"\n--- Janelas por dia da semana (entrada 00h UTC): {len(ww)} variantes; melhores por líquido ---")
    print(ww[ww.horas >= 24].sort_values("liq", ascending=False).head(8).to_string(index=False))
    wk = d[d.index.dayofweek >= 5]
    wd = d[d.index.dayofweek < 5]
    print(f"fim de semana (sáb+dom) média diária {wk.mean()*100:.3f}% vs dias úteis {wd.mean()*100:.3f}%"
          f" | 2020-21: {wk[wk.index < MID].mean()*100:.3f} vs {wd[wd.index < MID].mean()*100:.3f}"
          f" | 2022-23: {wk[wk.index >= MID].mean()*100:.3f} vs {wd[wd.index >= MID].mean()*100:.3f}")

    print("\n--- Virada do dia e funding (00/08/16 UTC): retorno da carteira spot, % ---")
    for nome, hrs in [("hora antes do funding (23,7,15)", [23, 7, 15]), ("hora depois do funding (0,8,16)", [0, 8, 16]),
                      ("virada do dia 23h+00h", [23, 0]), ("demais horas", [h for h in range(24) if h not in (23, 7, 15, 0, 8, 16)])]:
        x = r1[r1.index.hour.isin(hrs)]
        print(f"{nome:34s} média {x.mean()*100:.4f}%  t {tstat(x):.2f}  2020-21 {x[x.index < MID].mean()*100:.4f}  2022-23 {x[x.index >= MID].mean()*100:.4f}")

    # Perpétuos: a hora antes/depois do pagamento, condicionada ao funding ANTERIOR (conhecido).
    print("\n--- Perpétuos: retorno na hora antes/depois do funding, por faixa do funding anterior ---")
    rows = []
    for s in common.available("funding"):
        f = common.load(s, "funding").loc[START: lib.DISC_END]
        col = [x for x in f.columns if "rate" in x.lower()][0]
        fr = f[col].copy()
        fr.index = fr.index.round("1h")
        p = lib.load_1h(s, lib.DISC_END, "perp_1h").loc[START:]
        ret = p["close"] / p["open"] - 1
        prev = fr.shift(1)
        df = pd.DataFrame({"prev": prev, "antes": ret.shift(1).reindex(fr.index), "depois": ret.reindex(fr.index)}).dropna()
        df["sym"] = s
        rows.append(df)
    allf = pd.concat(rows)
    allf["faixa"] = pd.cut(allf["prev"], [-1, -0.0001, 0.00005, 0.00015, 0.0005, 1],
                           labels=["<-0,01%", "-0,01 a 0,005%", "0,005 a 0,015%", "0,015 a 0,05%", ">0,05%"])
    g = allf.groupby("faixa", observed=True)
    print(pd.DataFrame({"n": g.size(), "antes_%": g["antes"].mean() * 100, "depois_%": g["depois"].mean() * 100}).round(4).to_string())
    print("(custo do perp ida e volta: 0,20%; nenhum efeito de 1h chega perto disso)")


if __name__ == "__main__":
    main()
