import ast
import datetime as dt
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

import avaliacao as A
import comum as C
from previsor import _Base

VIGIA = Path("/mnt/project-files/crypto-trader/research/binarias-v2/vigia_comb.py")


def sintetico(n=3000, semente=0):
    rng = np.random.default_rng(semente)
    c = 2000 * np.exp(np.cumsum(rng.normal(0, 6e-4, n)))
    o = np.r_[c[0], c[:-1]]
    h = np.maximum(o, c) * (1 + rng.exponential(2e-4, n))
    l = np.minimum(o, c) * (1 - rng.exponential(2e-4, n))
    t = C.ms("2025-10-01") + np.arange(n) * 60_000
    return pd.DataFrame(dict(t=t, o=o, h=h, l=l, c=c, v=rng.lognormal(3, 1, n)))


def test_p_alta():
    q = np.array([np.linspace(-4, 4, 9)])  # q50 = 0
    assert C.p_alta(q)[0] == pytest.approx(0.5)
    assert C.p_alta(q, 0.5)[0] == pytest.approx(0.45)  # entre q50 (0,5) e q60 (1)
    assert C.p_alta(q + 10)[0] == pytest.approx(0.95)  # tudo acima da referência
    assert C.p_alta(q - 10)[0] == pytest.approx(0.05)
    assert C.p_alta(q, -4)[0] == pytest.approx(0.9)    # exatamente em q10


def test_pinball():
    q = np.zeros((1, 9))
    assert C.pinball([1.0], q)[0] == pytest.approx(C.NIVEIS.mean())
    assert C.pinball([-1.0], q)[0] == pytest.approx((1 - C.NIVEIS).mean())
    assert C.pinball([0.0], q)[0] == 0


def test_wilson():
    assert C.wilson_lo(0, 0) == 0
    assert C.wilson_lo(50, 100) == pytest.approx(0.40383, abs=1e-4)
    assert C.wilson_lo(540, 1000) < 0.54


def test_placar_ignora_empates_e_sem_aposta():
    n, acerto, _ = C.placar(np.array([1, -1, 1, 0]), np.array([2.0, 3.0, 0.0, 5.0]))
    assert (n, acerto) == (2, 0.5)


def test_alinhamento_entrada_e_vencimento():
    d = sintetico()
    t = d.t.values
    m = C.marcas_de_quarto(t)
    fecha = [dt.datetime.fromtimestamp((t[i] + 60_000) / 1000, dt.timezone.utc) for i in m[:5]]
    assert all(x.minute % 15 == 0 and x.second == 0 for x in fecha)
    # um buraco entre sinal e vencimento elimina o ponto
    t2 = t.copy()
    t2[105:] += 60_000
    assert list(C.pontos_validos(t2, np.array([80, 100, 110]), 15)) == [80, 110]
    assert list(C.pontos_validos(t, np.array([len(t) - 17, len(t) - 16]), 15)) == [len(t) - 17]


def test_contexto_termina_no_fim_e_nunca_depois():
    c = np.arange(1000.0)
    x = C.contexto(c, 700, 512)
    assert len(x) == 512 and x[-1] == 700 and x[0] == 189


def test_sem_sobreposicao_igual_lab():
    assert list(C.sem_sobreposicao(np.array([0, 1, 15, 16, 17, 40]), 15)) == [0, 16, 40]


def test_sem_olhar_o_futuro():
    d = sintetico()
    corte = 2000
    d2 = d.copy()
    for k in "ohlcv":
        d2.loc[corte + 1:, k] = d2.loc[corte + 1:, k] * 7
    ate = slice(0, corte + 1)
    np.testing.assert_array_equal(C.features_mod(d)[ate], C.features_mod(d2)[ate])
    np.testing.assert_array_equal(C.regra_z15(d.c.values)[ate], C.regra_z15(d2.c.values)[ate])
    np.testing.assert_array_equal(C.regra_f1(d.h.values, d.l.values, d.c.values)[ate],
                                  C.regra_f1(d2.h.values, d2.l.values, d2.c.values)[ate])
    np.testing.assert_array_equal(C.contexto(d.c.values, corte, 512), C.contexto(d2.c.values, corte, 512))
    fins = np.array([corte - 100, corte])
    for a, b in zip(C.tres_bases(d.c.values, fins, 15).values(), C.tres_bases(d2.c.values, fins, 15).values()):
        np.testing.assert_allclose(a, b)


def test_treino_nao_toca_o_teste():
    d = sintetico(5000)
    d["t"] += C.TESTE[0] - C.ms("2025-10-01") - 3000 * 60_000  # atravessa a fronteira
    m = C.amostra_treino_mod(d)
    assert len(m) and (d.t.values[m + 16] < C.TESTE[0]).all()


def test_treino_descarta_candles_parados():
    d = sintetico(5000)
    d["t"] -= 60 * 86_400_000  # tudo dentro do TREINO
    k = C.amostra_treino_mod(d)[400]  # candle amostrado logo após 100 candles parados
    for col in "ohlc":
        d.loc[k - 100:k - 1, col] = d.c[k - 100]
    X = C.features_mod(d)
    assert np.nanmax(np.abs(X[C.amostra_treino_mod(d), :3])) > 50
    escala = C.treinar_mod(d, X)[0].scale_
    assert (escala[:3] < 5).all()


class Espiao(_Base):
    def _modelo(self, x, h, cov):
        self.visto = x
        return np.zeros((len(x), h)), np.zeros((len(x), h, 9))


@pytest.mark.parametrize("espaco", ["log", "preco"])
def test_previsor_usa_so_o_contexto_e_volta_em_preco(espaco):
    m = Espiao(contexto=4, espaco=espaco)
    pt, q = m.prever([np.array([1.0, 10, 11, 12, 13])], 3)
    assert len(m.visto[0]) == 4 and m.visto[0][-1] == 0
    np.testing.assert_allclose(pt, 13)
    np.testing.assert_allclose(q, 13)


def funcoes_ao_vivo(mod):
    """Extrai `prob_modelo` e `rompe` do vigia sem executar o script."""
    arvore = ast.parse(VIGIA.read_text())
    arvore.body = [n for n in arvore.body if isinstance(n, ast.FunctionDef) and n.name in ("prob_modelo", "rompe")]
    ns = dict(np=np, pd=pd, MOD=mod)
    exec(compile(arvore, str(VIGIA), "exec"), ns)
    return ns["prob_modelo"], ns["rompe"]


@pytest.mark.skipif(not VIGIA.exists(), reason="pesquisa original não montada")
def test_igual_as_regras_ao_vivo():
    class Captura:
        def predict_proba(self, X):
            self.X = X[0]
            return np.array([[0.5, 0.5]])

    mod = Captura()
    prob, rompe = funcoes_ao_vivo(mod)
    d = sintetico()
    t, h, l, c, v = (d[k].values for k in "t h l c v".split())
    X, f1, z = C.features_mod(d), C.regra_f1(h, l, c), C.z15(c)
    disparos = 0
    for i in list(range(500, 3000, 7)) + [k for k in np.flatnonzero(f1) if k >= 400][:40]:
        j = slice(i - 399, i + 1)  # o vigia usa uma janela de 400 candles
        prob(t[j], h[j], l[j], c[j], v[j])
        np.testing.assert_allclose(X[i], mod.X, rtol=2e-2, atol=1e-2)  # ATR/EMA aquecidas só em 400 candles ao vivo
        assert rompe(h[j], l[j], c[j], 240) == f1[i]
        r1 = np.diff(np.log(c[j]))
        esperado = (np.log(c[i]) - np.log(c[i - 15])) / (r1[-61:-1].std(ddof=1) * np.sqrt(15))
        assert z[i] == pytest.approx(esperado, rel=1e-9)
        disparos += f1[i] != 0
    assert disparos > 0


@pytest.mark.skipif(not (C.DADOS / "ETHUSDT_1m.npy").exists(), reason="dados não baixados")
@pytest.mark.parametrize("fim,atraso", [("entrada", 1), ("sinal", 0)])
def test_bloco_real_alinhado(fim, atraso):
    b = A.bloco("eth1m", fim)
    t = A.dados("ETH", "1m").t.values
    m, f = b["ids"], b["f"]
    assert C.no_periodo(t[m], C.TESTE).all() and (f == m + atraso).all()
    for passo, h in zip(b["passos"], A.HS_1M):
        s = f + passo
        assert (s == m + 1 + h).all() and (t[s] - t[m] == (1 + h) * 60_000).all()
        assert (t[s] < C.LIMITE).all()


@pytest.mark.skipif(not (C.DADOS / "BTCUSDT_1d.npy").exists(), reason="dados não baixados")
def test_nenhum_dado_do_holdout():
    for p in C.DADOS.glob("*.npy"):
        assert np.load(p)[-1, 0] < C.LIMITE, p.name
