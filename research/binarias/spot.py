import numpy as np, pandas as pd, datetime as dt
from robust import rsi, ts
for sym in ('BTCUSDT','ETHUSDT','SOLUSDT'):
    a=np.load(sym+'.npy'); t=a[:,0]; c=a[:,4]; sg=rsi(c); E=15
    ent=np.roll(c,-1); ex=np.roll(c,-16); r=(ex/ent-1)*sg
    idx=np.where(sg!=0)[0]; idx=idx[idx<len(c)-20]
    keep=[];last=-10**9
    for i in idx:
        if i>=last+16: keep.append(i); last=i
    keep=np.array(keep)
    df=pd.DataFrame({'t':pd.to_datetime(t[keep],unit='ms'),'r':r[keep],'w':r[keep]>0})
    df=df[r[keep]!=0]
    m=df.groupby(df.t.dt.to_period('Q')).agg(acerto=('w','mean'),n=('w','size'),ret_bps=('r',lambda x: x.mean()*1e4))
    print(sym,'retorno medio por trade (bps):',round(df.r.mean()*1e4,1),' (taxa spot ida+volta ~20 bps)')
    print(m.round(3).T.to_string())
