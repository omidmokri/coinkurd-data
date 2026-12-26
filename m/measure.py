# Author: Omid Dabbaghchi Mokri
import json, statistics as st, urllib.request
g = lambda u: json.load(urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": "Mozilla/5.0"}), timeout=20))
B = "https://raw.githubusercontent.com/omidmokri/coinkurd-data/bank/bank/"
def cmp(s, b):
    m = {r[0]: r for r in g(f"{B}{s}/1d/2026.json")}
    d = [abs(m[t][4] / c - 1) * 1e4 for t, c in b.items() if t in m]
    print("CHECK", s, len(d), "days, close differs by", round(st.median(d), 1), "bp, most", round(max(d)))
k = g("https://api.kraken.com/0/public/OHLC?pair=XMRUSD&interval=1440")["result"]
cmp("XMR", {int(x[0]): float(x[4]) for x in next(v for n, v in k.items() if n != "last")[:-1]})
try: cmp("APEX", {int(x[0]) // 1000: float(x[4]) for x in g("https://api.kucoin.com/api/v1/market/candles?type=1day&symbol=APEX-USDT")["data"] and [] })
except Exception as e: print("CHECK APEX", e)
try: cmp("APEX", {int(x[0]): float(x[4]) for x in g("https://api.mexc.com/api/v3/klines?symbol=APEXUSDT&interval=1d&limit=200") and []})
except Exception as e: print("CHECK APEX", e)
try:
    a = g("https://api.mexc.com/api/v3/klines?symbol=APEXUSDT&interval=1d&limit=200"); cmp("APEX", {x[0] // 1000: float(x[4]) for x in a[:-1]})
except Exception as e: print("CHECK APEX", e)
