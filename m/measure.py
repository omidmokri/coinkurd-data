# Author: Omid Dabbaghchi Mokri
"""the open bank against a second source: Binance's public daily and hourly closes, then OKX and Gate (read for this check only, never kept)"""
import json, statistics as st, subprocess, time, urllib.request, concurrent.futures as cf
subprocess.run("git clone -q --depth 1 -b bank https://github.com/omidmokri/coinkurd-data /tmp/bk", shell=True, check=True)
R = "/tmp/bk/bank/"
J = json.load(open(R + "index.json"))["s"]
def get(u):
    for i in range(3):
        try:
            return json.load(urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": "Mozilla/5.0"}), timeout=20))
        except urllib.error.HTTPError as e:
            if e.code in (400, 404): return None
            time.sleep(2)
        except Exception: time.sleep(2)
def rows(s, tf, k):
    return {r[0]: r for r in json.load(open(f"{R}{s}/{tf}/{k}.json"))}
def binance(c, iv):
    a = get(f"https://data-api.binance.vision/api/v3/klines?symbol={c}USDT&interval={iv}&limit=300")
    return {x[0] // 1000: [float(y) for y in x[1:5]] for x in a} if a else None
def okx(c, iv):
    a = get(f"https://www.okx.com/api/v5/market/candles?instId={c}-USDT-SWAP&bar={'1Dutc' if iv == '1d' else '1H'}&limit=300") or {}
    return {int(x[0]) // 1000: [float(y) for y in x[1:5]] for x in a.get("data") or []} or None
def gate(c, iv):
    a = get(f"https://api.gateio.ws/api/v4/spot/candlesticks?currency_pair={c}_USDT&interval={iv}&limit=300")
    return {int(x[0]): [float(x[5]), float(x[3]), float(x[4]), float(x[2])] for x in a} if a else None
def one(s):
    c, k = (s[4:], 1000) if s.startswith("1000") else (s, 1)
    for n, f in (("binance", binance), ("okx", okx), ("gate", gate)):
        out = []
        for tf, ks in (("1d", ["2026"]), ("1h", ["2026-12"])):
            b = f(c, tf)
            if not b: break
            m = {}
            for q in ks: m.update(rows(s, tf, q))
            t = [x for x in m if x in b and x > time.time() - 300 * 86400 and b[x][3] > 0]
            if len(t) < 20: break
            d = [abs(m[x][4] / k / b[x][3] - 1) * 1e4 for x in t]
            h = [abs(m[x][2] / k / b[x][1] - 1) * 1e4 for x in t]
            l = [abs(m[x][3] / k / b[x][2] - 1) * 1e4 for x in t]
            out.append([tf, len(t), round(st.median(d), 1), round(max(d)), round(st.median(h), 1), round(st.median(l), 1)])
        if len(out) == 2: return s, n, out
    return s, "none", []
with cf.ThreadPoolExecutor(4) as ex: O = list(ex.map(one, sorted(J)))
print("SOURCES", {n: sum(1 for o in O if o[1] == n) for n in ("binance", "okx", "gate", "none")})
print("NONE", [o[0] for o in O if o[1] == "none"])
G = [o for o in O if o[2]]
for i, tf in ((0, "1d"), (1, "1h")):
    print("ALL", tf, "median of medians (bp) close", st.median([o[2][i][2] for o in G]), "high", st.median([o[2][i][4] for o in G]), "low", st.median([o[2][i][5] for o in G]), "candles", sum(o[2][i][1] for o in G))
print("WORST")
for o in sorted(G, key=lambda o: -max(o[2][0][2], o[2][1][2]))[:30]: print(" ", o)
