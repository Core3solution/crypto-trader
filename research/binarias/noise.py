import numpy as np
from robust import rsi
rng=np.random.default_rng(0)
for sym in ('BTCUSDT','ETHUSDT','SOLUSDT'):
    a=np.load(sym+'.npy'); c=a[:,4]; sg=rsi(c)
    idx=np.where(sg!=0)[0]; idx=idx[idx<len(c)-20]
    keep=[];last=-10**9
    for i in idx:
        if i>=last+16: keep.append(i); last=i
    keep=np.array(keep); r=(c[keep+16]/c[keep+1]-1)*sg[keep]*1e4
    r=r[r!=0]
    line=[f"{sym}: acerto base {np.mean(r>0):.3f}"]
    for s in (1,2,3,5):
        line.append(f"vies contra {s}bps {np.mean(r>s):.3f}")
    for s in (2,5):
        nz=r+rng.normal(0,s,len(r))  # ruido no preco de entrada/saida do feed da corretora
        line.append(f"ruido {s}bps {np.mean(nz>0):.3f}")
    line.append(f"vitorias com <3bps: {np.mean((r>0)&(r<3))/np.mean(r>0):.0%}")
    print(' | '.join(line))
