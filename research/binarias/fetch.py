import sys, time, json, urllib.request, numpy as np
sym, start, end, out = sys.argv[1], sys.argv[2], sys.argv[3], sys.argv[4]
import datetime as dt
t0=int(dt.datetime.fromisoformat(start).replace(tzinfo=dt.timezone.utc).timestamp()*1000)
t1=int(dt.datetime.fromisoformat(end).replace(tzinfo=dt.timezone.utc).timestamp()*1000)
rows=[]
t=t0
while t<t1:
    u=f"https://data-api.binance.vision/api/v3/klines?symbol={sym}&interval=1m&startTime={t}&limit=1000"
    for k in range(5):
        try:
            d=json.load(urllib.request.urlopen(u,timeout=30));break
        except Exception as e:
            time.sleep(2*(k+1))
    if not d: break
    for r in d:
        if r[0]>=t1: break
        rows.append((r[0],float(r[1]),float(r[2]),float(r[3]),float(r[4])))
    t=d[-1][0]+60000
a=np.array(rows); np.save(out,a); print(sym,len(a))
