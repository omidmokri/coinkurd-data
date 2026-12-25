# Author: Omid Dabbaghchi Mokri
import json, time, re, concurrent.futures as cf, urllib.request, urllib.error, collections
UA={"User-Agent":"entekhab.net data check"}
def get(u,t=25,h=None,raw=False):
    t0=time.time()
    try:
        r=urllib.request.urlopen(urllib.request.Request(u,headers={**UA,**(h or {})}),timeout=t); b=r.read(); hd=dict(r.headers)
        return r.status,(b if raw else json.loads(b)),time.time()-t0,hd
    except urllib.error.HTTPError as e: return e.code,None,time.time()-t0,dict(e.headers)
    except Exception as e: return type(e).__name__,None,time.time()-t0,{}
now=time.time()
S="https://77-216-236-152.sslip.io/v1/"; O={"Origin":"https://entekhab.net"}
for n,u,h in [("binance ping","https://data-api.binance.vision/api/v3/ping",None),("fapi","https://fapi.binance.com/fapi/v1/ping",None),
  ("bybit","https://api.bybit.com/v5/market/time",None),("okx","https://www.okx.com/api/v5/public/time",None),("bitstamp","https://www.bitstamp.net/api/v2/ohlc/btcusd/?step=3600&limit=2",None),
  ("coinbase","https://api.exchange.coinbase.com/time",None),("kraken","https://api.kraken.com/0/public/Time",None),
  ("tgju hist","https://dashboard-api.tgju.org/v1/tv2/history?symbol=price_eur&resolution=60&from=0&to=%d"%now,None),("tgju today","https://api.tgju.org/v1/market/indicator/today-table-data/price_eur?start=0&length=1",None),
  ("tgju ajax","https://call4.tgju.org/ajax.json",None),("server perp",S+"candles?s=BTC_PERP&tf=1h",O),("server spot",S+"candles?s=BTC&tf=1h",O),("server fx",S+"candles?s=FX_EURUSD&tf=1h",O),("server health",S+"health",O)]:
    st,j,dt,hd=get(u,h=h); x=json.dumps(j)[:160] if j is not None else ""
    print(f"{n:14} {st} {dt:.2f}s {len(json.dumps(j)) if j is not None else 0} {x}")
st,lg,_,_=get("https://entekhab.net/data/logos/index.json"); L=set(lg or []); print("logos",len(L))
st,ex,_,hd=get("https://data-api.binance.vision/api/v3/exchangeInfo?permissions=SPOT",60)
if ex:
    t=[s for s in ex["symbols"] if s["status"]=="TRADING"]; us=[s["baseAsset"] for s in t if s["quoteAsset"]=="USDT"]; xq=[s for s in t if s["quoteAsset"] in("BTC","ETH","BNB")]
    print("spot USDT trading",len(us),"with logo",len([x for x in us if x in L]),"no logo",sorted(x for x in us if x not in L)); print("xq trading",len(xq),"logo&usdt",len([s for s in xq if s["baseAsset"] in L and s["baseAsset"] in us]))
st,m,_,hd=get("https://data.entekhab.net/manifest.json?v=%d"%now)
if m:
    c=collections.Counter(); 
    print("data host",m["t"],m["n"],m["bytes"]/1e6)
for p in ["data/market.json","data/ticker.json","data/ohlc/index.json","data/fxo/index.json","data/markets/index.json","data/mm.json","data/iran_daily.json","data/quotes.json","data/fx/latest.json","data/candles/BTC_1h.json"]:
    st,j,dt,hd=get("https://entekhab.net/%s?v=%d"%(p,now)); t=None
    if isinstance(j,dict): t=j.get("updated_at") or j.get("t") or j.get("at") or j.get("d")
    print(p,st,f"{dt:.2f}",str(t)[:40],hd.get("Last-Modified"),hd.get("cf-cache-status"),hd.get("Cache-Control"))
st,i,_,_=get("https://entekhab.net/data/ohlc/index.json?v=%d"%now)
if i:
    for tf in("1w","1d","4h","1h"):
        sp=[(now-v[tf][1])/3600 for k,v in i["s"].items() if tf in v and not k.endswith("_PERP")]; pp=[(now-v[tf][1])/3600 for k,v in i["s"].items() if tf in v and k.endswith("_PERP")]
        print("ohlc",tf,"spot",len(sp),"%.1f..%.1f h"%(min(sp),max(sp)),"perp",len(pp),"%.1f..%.1f h"%(min(pp),max(pp)))
st,i,_,_=get("https://entekhab.net/data/fxo/index.json?v=%d"%now)
if i:
    for tf in("1d","1h","15m"):
        a=[(now-v[tf][1])/3600 for v in i["s"].values() if tf in v]; print("fxo",i["t"],tf,len(a),"%.1f..%.1f h"%(min(a),max(a)))
# speed: 200 coins x 4 tf
if ex:
    jobs=[(s,tf) for s in us[:200] for tf in("15m","1h","4h","1d")]; t0=time.time(); w=0; bad=0; by=0
    def f(a):
        return get("https://data-api.binance.vision/api/v3/klines?symbol=%sUSDT&interval=%s&limit=1000"%a,30)
    with cf.ThreadPoolExecutor(24) as p:
        for st,j,dt,hd in p.map(f,jobs):
            if st!=200: bad+=1
            else: by+=len(j); w=max(w,int(hd.get("x-mbx-used-weight-1m") or 0))
    print("klines",len(jobs),"in %.0fs"%(time.time()-t0),"bad",bad,"rows",by,"max weight/min",w)
