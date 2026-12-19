import sys, numpy as np, datetime as dt
BE = 1/1.8  # payout 80% -> 55.6%
def ts(y): return int(dt.datetime(y,1,1,tzinfo=dt.timezone.utc).timestamp()*1000)
def rsi(c,n=14):
    d=np.diff(c,prepend=c[0]); up=np.where(d>0,d,0); dn=np.where(d<0,-d,0)
    a=1/n; ru=np.zeros_like(c); rd=np.zeros_like(c)
    # EMA via loop-free approx: use pandas-like ewm with numpy
    import pandas as pd
    ru=pd.Series(up).ewm(alpha=a,adjust=False).mean().values; rd=pd.Series(dn).ewm(alpha=a,adjust=False).mean().values
    return 100-100/(1+ru/np.maximum(rd,1e-12))
def signals(c,o):
    import pandas as pd
    S={}
    for k in (1,5,15,60):
        m=np.sign(c-np.roll(c,k)); m[:k]=0; S[f'mom{k}']=m
    col=np.sign(c-o)
    st=np.zeros(len(c))
    run=0
    for i in range(len(c)):
        if col[i]==0: run=0
        elif i>0 and col[i]==col[i-1]: run+=1
        else: run=1
        st[i]=run
    for n in (3,5,7):
        S[f'seq{n}']=np.where(st>=n,col,0)
    r=rsi(c)
    for lo in (20,30):
        S[f'rsi{lo}']=np.where(r<lo,1,np.where(r>100-lo,-1,0))  # "follow" = continuation; fade = contrario
    s=pd.Series(c); ma=s.rolling(20).mean().values; sd=s.rolling(20).std().values
    S['bb2']=np.where(c>ma+2*sd,1,np.where(c<ma-2*sd,-1,0))
    S['bb3']=np.where(c>ma+3*sd,1,np.where(c<ma-3*sd,-1,0))
    return S
res=[]
for f in sys.argv[1:]:
    a=np.load(f); t=a[:,0]; o=a[:,1]; c=a[:,4]
    S=signals(c,o)
    for E in (1,5,15,60):
        fut=np.sign(np.roll(c,-E)-c); fut[-E:]=0
        for name,sg in S.items():
            for y in (2024,2025,2026):
                msk=(t>=ts(y))&(t<ts(y+1))&(sg!=0)&(fut!=0)
                n=msk.sum()
                if n<100: continue
                hit=(sg[msk]==fut[msk]).mean()
                for mode,h in (('seguir',hit),('contra',1-hit)):
                    res.append((f.split('.')[0],E,name,mode,y,n,h))
import pandas as pd
df=pd.DataFrame(res,columns=['ativo','exp_min','sinal','modo','ano','n','acerto'])
df.to_csv('binarias_resultados.csv',index=False)
p=df.pivot_table(index=['ativo','exp_min','sinal','modo'],columns='ano',values='acerto').reset_index()
print('variantes:',len(p))
print('melhor em 2024 (descoberta):')
top=p.sort_values(2024,ascending=False).head(15); print(top.round(4).to_string())
print('acima do empate 55,6% em 2024:',(p[2024]>BE).sum(),' em 2025:',(p[2025]>BE).sum(), ' em 2026:',(p[2026]>BE).sum())
print('acerto max por ano:',p[[2024,2025,2026]].max().round(4).to_dict())
print('acima de 52% em 2024 e 2025:', ((p[2024]>.52)&(p[2025]>.52)).sum())
print(p[(p[2024]>.52)&(p[2025]>.52)].round(4).to_string())
# EV per R$5 bet at 80% payout
p['ev25']=p[2025]*0.8-(1-p[2025])
print('EV medio por R$1 apostado (2025):',p['ev25'].mean().round(4),' melhor:',p['ev25'].max().round(4))
