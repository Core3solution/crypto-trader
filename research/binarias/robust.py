import numpy as np, pandas as pd, datetime as dt
def ts(y,m=1): return int(dt.datetime(y,m,1,tzinfo=dt.timezone.utc).timestamp()*1000)
def bb(c,k):
    s=pd.Series(c); ma=s.rolling(20).mean().values; sd=s.rolling(20).std().values
    return np.where(c>ma+k*sd,-1,np.where(c<ma-k*sd,1,0))  # aposta contra
def rsi(c,n=14):
    d=np.diff(c,prepend=c[0]); up=pd.Series(np.where(d>0,d,0)).ewm(alpha=1/n,adjust=False).mean().values
    dn=pd.Series(np.where(d<0,-d,0)).ewm(alpha=1/n,adjust=False).mean().values
    r=100-100/(1+up/np.maximum(dn,1e-12)); return np.where(r<20,1,np.where(r>80,-1,0))
if __name__=="__main__":
  for sym in ('BTCUSDT','ETHUSDT','SOLUSDT'):
      a=np.load(sym+'.npy'); t=a[:,0]; c=a[:,4]
      for nm,sg in (('bb3',bb(c,3)),('rsi20',rsi(c))):
        for E in (1,5,15):
          for delay in (0,1):  # 0: entra no fechamento do candle do sinal; 1: entra 1 min depois
              ent=np.roll(c,-delay); ex=np.roll(c,-(delay+E)); fut=np.sign(ex-ent)
              out=[]
              for y in (2024,2025,2026):
                  idx=np.where((t>=ts(y))&(t<ts(y+1))&(sg!=0))[0]
                  idx=idx[idx<len(c)-E-2]
                  # sem sobreposicao: proximo sinal so depois de vencer a anterior
                  keep=[];last=-10**9
                  for i in idx:
                      if i>=last+E+delay: keep.append(i); last=i
                  keep=np.array(keep); f=fut[keep]; m=f!=0
                  hit=(sg[keep][m]==f[m]).mean(); ties=1-m.mean()
                  out.append(f"{y}: {hit:.3f} n={m.sum()} empates={ties:.1%}")
              print(sym,nm,f"exp={E}m atraso={delay}m |"," | ".join(out))
  