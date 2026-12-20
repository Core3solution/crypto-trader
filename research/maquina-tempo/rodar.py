"""Máquina do Tempo como filtro das binárias de ETH. Ver PROTOCOLO.md.
Uso: python rodar.py /caminho/ETHUSDT.npy [--validar R1_rompe240:H60,R2_z15:H30] [--abrir-holdout R1_rompe240:H60]
O .npy tem colunas t o h l c v (t = abertura do candle em ms UTC)."""
import sys, time, argparse, datetime as dt
from pathlib import Path
import numpy as np, pandas as pd
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from trader_core import maquina_tempo as mt

def ms(s): return int(dt.datetime.fromisoformat(s).replace(tzinfo=dt.timezone.utc).timestamp()*1000)
DESC=(ms("2023-01-01"),ms("2025-01-01")); VALID=(ms("2025-01-01"),ms("2026-07-01")); HOLD=(ms("2026-07-01"),ms("2026-12-20"))
SEM=[(ms("2025-01-01"),ms("2025-07-01")),(ms("2025-07-01"),ms("2026-01-01")),(ms("2026-01-01"),ms("2026-07-01"))]
BE=mt.empate(0.85)

def sinal_rompe240(h,l,c):
    H=pd.Series(h).rolling(240).max().shift(1).values; L=pd.Series(l).rolling(240).min().shift(1).values
    up=c>H; dn=c<L
    up_on=up&~np.roll(up,1); dn_on=dn&~np.roll(dn,1)
    return np.where(up_on,-1,np.where(dn_on,1,0))          # contra
def sinal_z15(c,k=2.5,L=15):
    r1=np.diff(np.log(c),prepend=np.log(c[0])); sd60=pd.Series(r1).rolling(60).std().shift(1).values
    r=np.log(c)-np.log(np.roll(c,L)); z=r/np.maximum(sd60*np.sqrt(L),1e-9)
    return np.where(np.abs(z)>k,-np.sign(r),0).astype(int)

def candidatos(t,c,sig):
    """todo sinal com entrada/vencimento válidos -> arrays (i, dir, entrada_ms, venc_ms, minutos, mov)"""
    I=[];E=[];V=[];M=[];MV=[]
    N=len(c)
    for i in np.flatnonzero(sig):
        if i<300 or i+1>=N: continue
        e=i+1; ent=int(t[e])+60000; mins=mt.minutos_ate_vencimento(ent); s=e+mins
        if s>=N or t[s]-t[e]!=mins*60000: continue
        I.append(i);E.append(ent);V.append(ent+mins*60000);M.append(mins);MV.append((c[s]/c[e]-1)*sig[i])
    I=np.array(I); return I, sig[I].astype(int), np.array(E), np.array(V), np.array(M), np.array(MV)

def nao_sobrepostas(sinal_ms,V,ok):
    sel=[];livre=-1
    for j in np.flatnonzero(ok):
        if sinal_ms[j] < livre: continue
        sel.append(j); livre=V[j]
    return np.array(sel,dtype=int)

def placar(ts,mov,per,margem=0.0):
    """empate exato fica fora; com margem, ganho só se o movimento a favor passar de `margem`"""
    m=(ts>=per[0])&(ts<per[1]); x=mov[m]; x=x[x!=0]; g=int((x>margem).sum()); n=len(x)
    return n,(g/n if n else float('nan')),mt.wilson_inf(g,n)

def main():
    ap=argparse.ArgumentParser(); ap.add_argument("dados"); ap.add_argument("--validar",default=""); ap.add_argument("--abrir-holdout",default="")
    ap.add_argument("--replays",type=int,default=10000); a=ap.parse_args()
    d=np.load(a.dados); t=d[:,0].astype(np.int64); h,l,c=d[:,2],d[:,3],d[:,4]
    m,dia0=mt.matriz_retornos(t,c)
    regras={"R1_rompe240":sinal_rompe240(h,l,c),"R2_z15":sinal_z15(c)}
    linhas=[]
    for nome,sig in regras.items():
        I,D,E,V,M,MV=candidatos(t,c,sig); S=t[I]+60000   # momento do sinal = fechamento do candle i
        base=nao_sobrepostas(S,V,np.ones(len(I),bool))
        # histórico calculado sobre as apostas da regra sem filtro
        res_b=np.sign(MV[base])
        hist={}
        for dias in (30,60):
            hist[dias]=mt.historico_regra(S[base],V[base],res_b,D[base],S,dias=dias)["acerto"]
        hdir=mt.historico_regra(S[base],V[base],res_b,D[base],S,dias=60,direcao_consulta=D)["acerto"]
        t0=time.time(); pmc=np.full(len(I),np.nan)
        for j in range(len(I)):
            dia=int(E[j]//mt.DIA_MS)-dia0
            if dia<mt.MIN_DIAS_POOL: continue
            r=mt.simular_binaria(m,dia,int((E[j]//60000)%1440),int(M[j]),int(D[j]),replays=a.replays)
            pmc[j]=r["p_ganho"]/max(r["p_ganho"]+r["p_perda"],1e-9)
        print(nome,len(I),"sinais candidatos; MC em",round(time.time()-t0),"s",flush=True)
        filtros={"base":np.ones(len(I),bool),"MC50":pmc>=0.50,"MC52":pmc>=0.52,"H60":hist[60]>=BE,"H60x56":hist[60]>=0.56,
                 "H30":hist[30]>=BE,"H60dir":hdir>=BE,"MC50+H60":(pmc>=0.50)&(hist[60]>=BE)}
        for f,ok in filtros.items():
            sel=nao_sobrepostas(S,V,ok); ts=S[sel]; mv=MV[sel]
            row=dict(regra=nome,filtro=f)
            n,hh,lo=placar(ts,mv,DESC); row.update(n_desc=n,acerto_desc=round(hh,4),lo_desc=round(lo,4),
                apostas_dia_desc=round(n/731,1))
            if f=="base" or f"{nome}:{f}" in a.validar.split(","):
                n,hh,lo=placar(ts,mv,VALID); row.update(n_val=n,acerto_val=round(hh,4),lo_val=round(lo,4),apostas_dia_val=round(n/546,1))
                n2,h2,_=placar(ts,mv,VALID,2e-4); row.update(acerto_val_2bp=round(h2,4))
                for k,s in enumerate(SEM): row[f"val_s{k+1}"]=round(placar(ts,mv,s)[1],4)
            if (f=="base" and a.abrir_holdout) or f"{nome}:{f}" in a.abrir_holdout.split(","):
                n,hh,lo=placar(ts,mv,HOLD); row.update(n_hold=n,acerto_hold=round(hh,4),lo_hold=round(lo,4))
                n2,h2,_=placar(ts,mv,HOLD,2e-4); row.update(acerto_hold_2bp=round(h2,4))
            linhas.append(row); print(row,flush=True)
        np.savez(Path(__file__).parent/f"cache_{nome}.npz",S=S,V=V,D=D,MV=MV,pmc=pmc,h30=hist[30],h60=hist[60],hdir=hdir)
    pd.DataFrame(linhas).to_csv(Path(__file__).parent/("resultado"+("_holdout" if a.abrir_holdout else "_val" if a.validar else "_desc")+".csv"),index=False)
if __name__=="__main__": main()
