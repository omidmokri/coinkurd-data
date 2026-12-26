# Author: Omid Dabbaghchi Mokri
"""python -I tests/test_bank.py — the open candle bank with made-up trades, no network"""
import datetime
import importlib.util
import json
import os
import shutil
import sys
import tempfile

import pyarrow as pa

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
spec = importlib.util.spec_from_file_location("bank", os.path.join(HERE, "bank.py"))
B = importlib.util.module_from_spec(spec)
spec.loader.exec_module(B)
bad = 0


def ok(name, yes, more=""):
    global bad
    bad += not yes
    print("PASS" if yes else "FAIL", name, more if not yes else "")


T0 = B.day_t("2026-01-05")                                          # a Monday


def fills(rows):
    """rows: (seconds after T0, coin, price, size, side, crossed, tid, dir)"""
    c = list(zip(*rows))
    return pa.table({"time": pa.array([datetime.datetime.fromtimestamp(T0 + x, B.UTC) for x in c[0]], pa.timestamp("ms", tz="UTC")), "coin": c[1],
                     "px": pa.array([float(x) for x in c[2]]), "sz": pa.array([float(x) for x in c[3]]), "side": c[4], "crossed": c[5], "tid": c[6], "dir": c[7]})


one = [(5, "AAVE", 100, 1, "B", True, 1, "Open Long"), (5, "AAVE", 100, 1, "A", False, 1, "Close Long"), (5, "AAVE", 103, 2, "B", True, 2, "Open Long"),
       (900, "AAVE", 97, 1, "A", True, 3, "Close Long"), (3599, "AAVE", 99, 1, "A", True, 4, "Open Short"), (3599, "AAVE", 99, 1, "A", True, 4, "Open Short"),
       (950, "AAVE", 20, 9, "B", True, 5, "Auto-Deleveraging"), (951, "AAVE", 21, 9, "B", True, 6, "Liquidated Cross Long"), (960, "xyz:NVDA", 5, 1, "B", True, 7, "Open Long"),
       (961, "@107", 5, 1, "B", True, 8, "Buy"), (962, "PURR/USDC", 5, 1, "B", True, 9, "Buy"), (10, "kPEPE", 0.01, 5, "B", True, 10, "Open Long")]
two = [(3600, "AAVE", 99.5, 3, "B", True, 11, "Open Long"), (3598, "AAVE", 98, 1, "B", True, 12, "Open Long")]
g = B.hours([fills(one), fills(two)])
ok("only plain coins", sorted(g) == ["AAVE", "kPEPE"], sorted(g))
ok("each trade once, take-overs left out, first and last by time", g["AAVE"][T0] == [T0, 100, 103, 97, 99, 6, 4], g["AAVE"][T0])
ok("the next hour is its own candle", g["AAVE"][T0 + 3600] == [T0 + 3600, 99.5, 99.5, 99.5, 99.5, 3, 3], g["AAVE"])
ok("a thousand PEPE", B.sym("kPEPE") == "1000PEPE" and B.sym("KAS") == "KAS")

h = [[T0 + 3600 * i, 10 + i, 12 + i, 9 + i, 11 + i, 2, 1] for i in range(24 * 8)]
ok("days from hours", B.derive("1d", h)[0] == [T0, 10, 35, 9, 34, 48, 24], B.derive("1d", h)[0])
w = B.derive("1w", B.derive("1d", h))
ok("weeks start on Monday", [x[0] for x in w] == [T0, T0 + 604800], w)

# a whole bank from parts, then new hours on top
tmp = tempfile.mkdtemp()
parts, bank = os.path.join(tmp, "parts"), os.path.join(tmp, "bank")
B.keep = lambda rows, until: len(rows) > 5
names = ["C%d" % i for i in range(60)]
base = B.day_t("2026-01-05")
for d in range(3):
    t = base + d * 86400
    B.dump(os.path.join(parts, f"day-{B.day_s(t)}.json"), {"day": B.day_s(t), "files": 24 if d < 2 else 6, "until": t + (24 if d < 2 else 6) * 3600,
           "h": {c: [[t + 3600 * i, 10, 11, 9, 10.5, 2, 1] for i in range(24 if d < 2 else 6)] for c in names}})
B.dump(os.path.join(parts, "mark-2025-05-01.json"), {"day": "2025-05-01", "d": {"C1": [B.day_t("2025-05-01"), 10, 11, 9, 10, 0, 0]}})
j = B.merge(parts, bank)
ok("the last, unfinished day is not a daily candle", j["s"]["C0"]["1d"] == [base, base + 86400, 2] and j["s"]["C0"]["1h"][2] == 54, j["s"]["C0"])
ok("the mark-price days come first", j["s"]["C1"]["1d"][0] == B.day_t("2025-05-01") and j["s"]["C1"]["1d"][2] == 3, j["s"]["C1"])
ok("an unfinished week is left out", "1w" not in j["s"]["C0"], j["s"]["C0"])
ok("a sound bank passes", B.check(bank) == [], B.check(bank)[:3])

old = os.path.join(tmp, "old")
shutil.copytree(bank, old)
SRC = {}
B.files_of = lambda day: {f"{x:02d}": (day, x) for x in SRC.get(day, [])}
B.table = lambda p, cols: fills([(B.day_t(p[0]) - T0 + p[1] * 3600 + 7, c, 10 + p[1] / 10, 1, "B", True, p[1], "Open Long") for c in names])
SRC = {"2026-01-07": list(range(24)), "2026-01-08": [0, 1, 3]}
ok("update says yes", B.update(bank) == 0)
j = B.load(os.path.join(bank, "index.json"))
ok("whole hours in a row only", j["until"] == base + 3 * 86400 + 2 * 3600 and j["s"]["C0"]["1h"][1:] == [base + 3 * 86400 + 3600, 74], j["s"]["C0"])
ok("the finished day is in", j["s"]["C0"]["1d"][1:] == [base + 2 * 86400, 3], j["s"]["C0"])
d = B.read(bank, "C0", "1d")[-1]
ok("it holds the old hours and the new ones", d == [base + 2 * 86400, 10, 12.3, 9, 12.3, 30, 24], d)
ok("4 hours too", B.read(bank, "C0", "4h")[-1][0] == base + 2 * 86400 + 20 * 3600)
ok("the new bank passes against the old one", B.check(bank, old) == [], B.check(bank, old)[:3])
ok("nothing new, nothing written", B.update(bank) == 3)
ok("the older bank in the place of the newer one is refused", bool(B.check(old, bank)))
shutil.rmtree(os.path.join(bank, "C5"))
B.index(bank, j["until"])
ok("a lost coin is refused", any("lost" in x for x in B.check(bank, old)))
p = os.path.join(bank, "C6", "1h", "2026-01.json")
r = json.load(open(p))
r[3][2] = 1
json.dump(r, open(p, "w"))
ok("a broken candle is refused", any("C6" in x and "broken" in x for x in B.check(bank)))
r[3][2] = 11
r[9][1:5] = [5000, 5000, 5000, 5000]
json.dump(r, open(p, "w"))
ok("a price that jumps a hundredfold is refused", any("C6" in x and "jump" in x for x in B.check(bank)))
shutil.rmtree(tmp)
sys.exit(1 if bad else 0)
