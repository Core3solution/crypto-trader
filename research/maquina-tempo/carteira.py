"""Skills em paralelo = mais apostas: junta as regras já aprovadas (F1, F2, F3, F6, F9, z15) em ETH/BTC/SOL
e mede, só na VALIDAÇÃO (2025-01..2026-06), quantas apostas por dia saem, o acerto, quantas ficam abertas ao mesmo
tempo e se as apostas simultâneas acertam/erram juntas. Não abre o holdout.
Uso: python carteira.py /pasta/com/ETHUSDT.npy,BTCUSDT.npy,SOLUSDT.npy"""
import sys
from pathlib import Path
import numpy as np, pandas as pd
sys.path.insert(0, str(Path(__file__).resolve().parents[2])); sys.path.insert(0, str(Path(__file__).parent))
from trader_core import maquina_tempo as mt
from rodar import sinal_rompe240, sinal_z15, candidatos, nao_sobrepostas, ms, VALID, BE

def S(x): return pd.Series(x)
def reamostrar(t,o,h,l,c,tf):
    g=t//(tf*60000); d=pd.DataFrame(dict(g=g,o=o,h=h,l=l,c=c,i=np.arange(len(c))))
    a=d.groupby("g",sort=True).agg(o=("o","first"),h=("h","max"),l=("l","min"),c=("c","last"),i=("i","last"),n=("i","size"))
    a=a[a.n==tf]; return a.o.values,a.h.values,a.l.values,a.c.values,a.i.values.astype(np.int64)
def onset(x): p=np.roll(x,1); p[0]=False; return x&~p
def rompe(h,l,c,N):  # contra
    H=S(h).rolling(N).max().shift(1).values; L=S(l).rolling(N).min().shift(1).values
    return np.where(onset(c>H),-1,np.where(onset(c<L),1,0))
def keltner(h,l,c,m=2.0):
    e=S(c).ewm(span=20,adjust=False).mean().values; pc=np.roll(c,1); pc[0]=c[0]
    tr=np.fmax(h-l,np.fmax(abs(h-pc),abs(l-pc))); a=S(tr).ewm(alpha=1/10,adjust=False).mean().values
    return np.where(onset(c>e+m*a),-1,np.where(onset(c<e-m*a),1,0))
def em_1m(n,ix,s): out=np.zeros(n,int); out[ix]=s; return out

def blitz(t,c,sig,E=5):
    I=[];V=[];MV=[]
    for i in np.flatnonzero(sig):
        e=i+1; s=e+E
        if i<300 or s>=len(c) or t[s]-t[i]!=(E+1)*60000: continue
        I.append(i); V.append(int(t[s])+60000); MV.append((c[s]/c[e]-1)*sig[i])
    I=np.array(I); return I,sig[I],np.array(V),np.array(MV)

pasta=Path(sys.argv[1]); apostas=[]
for sym in ("ETHUSDT","BTCUSDT","SOLUSDT"):
    d=np.load(pasta/f"{sym}.npy"); t=d[:,0].astype(np.int64); o,h,l,c=d[:,1],d[:,2],d[:,3],d[:,4]; n=len(c)
    regras={}
    if sym=="ETHUSDT":
        regras["F1 ETH 1m rompe240 Binária"]=sinal_rompe240(h,l,c)
        regras["z15 ETH Binária"]=sinal_z15(c)
        O,H,L,C,ix=reamostrar(t,o,h,l,c,5); regras["F3 ETH 5m Keltner Binária"]=em_1m(n,ix,keltner(H,L,C))
    if sym=="BTCUSDT":
        O,H,L,C,ix=reamostrar(t,o,h,l,c,15); regras["F6 BTC 15m rompe20 Binária"]=em_1m(n,ix,rompe(H,L,C,20))
    if sym=="SOLUSDT":
        O,H,L,C,ix=reamostrar(t,o,h,l,c,5); regras["F9 SOL 5m rompe240 Binária"]=em_1m(n,ix,rompe(H,L,C,240))
    for nome,sig in regras.items():
        I,D,E,V,M,MV=candidatos(t,c,sig); Sm=t[I]+60000; sel=nao_sobrepostas(Sm,V,np.ones(len(I),bool))
        apostas.append(pd.DataFrame(dict(regra=nome,ativo=sym,ini=E[sel],fim=V[sel],dir=D[sel],mov=MV[sel])))
    if sym=="ETHUSDT":
        I,D,V,MV=blitz(t,c,regras["F1 ETH 1m rompe240 Binária"]); Sm=t[I]+60000; sel=nao_sobrepostas(Sm,V,np.ones(len(I),bool))
        apostas.append(pd.DataFrame(dict(regra="F2 ETH 1m rompe240 Blitz 5",ativo=sym,ini=Sm[sel]+60000,fim=V[sel],dir=D[sel],mov=MV[sel])))
A=pd.concat(apostas); A=A[(A.ini>=VALID[0])&(A.ini<VALID[1])&(A.mov!=0)].copy(); A["g"]=(A.mov>0).astype(int)
A["g2"]=(A.mov>2e-4).astype(int); dias=(VALID[1]-VALID[0])/86400000
print("Validação 2025-01..2026-06, payout 85%, empate 54,05%\n")
for r,x in A.groupby("regra"):
    print(f"{r:30s} {len(x)/dias:5.1f}/dia  acerto {x.g.mean():.3f}  Wilson {mt.wilson_inf(x.g.sum(),len(x)):.3f}  >2bp {x.g2.mean():.3f}  EV/US$1 {x.g.mean()*0.85-(1-x.g.mean()):+.3f}")
def resumo(B,nome):
    ev=B.g.mean()*0.85-(1-B.g.mean())
    # concorrência: apostas abertas ao mesmo tempo
    ev_t=np.concatenate([B.ini.values,B.fim.values]); sg=np.concatenate([np.ones(len(B)),-np.ones(len(B))]); o=np.lexsort((sg,ev_t))
    conc=np.cumsum(sg[o]).max()
    pnl=B.assign(dia=B.ini//86400000).groupby("dia").apply(lambda x:(x.g*0.85-(1-x.g)).sum())
    print(f"\n{nome}: {len(B)/dias:.1f} apostas/dia, acerto {B.g.mean():.3f} (Wilson {mt.wilson_inf(B.g.sum(),len(B)):.3f}), EV {ev:+.3f} por US$1, "
          f"máx. abertas juntas {int(conc)}, resultado diário com US$1/aposta: média {pnl.mean():+.2f}, pior dia {pnl.min():+.2f}, dias negativos {np.mean(pnl<0):.0%}")
binarias=A[~A.regra.str.contains("Blitz")]
resumo(binarias,"Todas as regras Binária juntas (cada regra 1 aposta por vez)")
# deduplicar: no mesmo ativo, sinais de regras diferentes que entram no mesmo minuto na mesma direção = mesma aposta
U=binarias.sort_values("ini").drop_duplicates(["ativo","ini","dir"]); resumo(U,"Sem duplicar a mesma aposta (mesmo ativo, minuto e direção)")
# uma por vez por ativo
sel=[]
for a,x in U.groupby("ativo"):
    livre=-1
    for k,row in x.sort_values("ini").iterrows(): pass
X=[]
for a,x in U.groupby("ativo"):
    livre=-1
    for row in x.sort_values("ini").itertuples():
        if row.ini<livre: continue
        X.append(row); livre=row.fim
X=pd.DataFrame(X); resumo(X,"Uma aposta por vez por ativo (ETH, BTC, SOL em paralelo)")
# correlação entre apostas simultâneas de ativos diferentes
Xs=X.sort_values("ini"); pares=[]
for r in Xs.itertuples():
    o=Xs[(Xs.ini<r.fim)&(Xs.fim>r.ini)&(Xs.ativo>r.ativo)]
    for q in o.itertuples(): pares.append((r.g,q.g))
if pares:
    p=np.array(pares); print(f"\nPares de apostas abertas juntas em ativos diferentes: {len(p)}; os dois iguais (ganham/perdem juntos) {np.mean(p[:,0]==p[:,1]):.0%}")
