#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# Author: Omid Dabbaghchi Mokri
"""The open candle bank of entekhab.net: https://data.entekhab.net/bank/

Every coin's candles from the trades of the Hyperliquid blockchain (perpetual contracts, priced in dollars), as Amazon
publishes them in its open data programme: "AWS Public Blockchain Data", https://registry.opendata.aws/aws-public-blockchain
(its licence lets anyone use, copy, change, publish and distribute it; no account, no key). No exchange's own candles
are in here: every candle is made from the single trades.

  bank/index.json                  {"t": iso, "src": ..., "trades_from": s, "s": {SYM: {tf: [first_t, last_t, rows]}}}
  bank/<SYM>/<tf>/<chunk>.json     [[t, o, h, l, c, v, taker-buy v], ...]  closed candles, oldest first, t in seconds (UTC)
                                   chunk: "YYYY-MM" for 1h, "YYYY" for 4h, 1d and 1w: the layout of data/ohlc on the main site

  1h, 4h      from 2025-05-25, the first day of the trades there
  1d, 1w      the same, and before it (from 2023-05-20) days made of the contract's mark price, minute by minute: those
              rows have volume 0, because no single trades are published for them

What counts: a trade in the order book, once (the side that took the price). Not counted: auto-deleveraging, take-overs by
the liquidator and settlements, which happen at a set price outside the book. An hour without a trade has no candle.
SYM: the coin's own letters; Hyperliquid's kPEPE is a thousand PEPE and is stored as 1000PEPE. Wallet addresses are in
the source and are never read here.

  bank.py --day YYYY-MM-DD OUT        the day's hours, one small file (for the first fill)
  bank.py --mark YYYY-MM-DD OUT       the day's candle from the mark price
  bank.py --merge PARTS BANK [--old OLD]   builds the whole bank from those files
  bank.py --update BANK [--hours N]   adds what is new since the last run (exit 3: nothing new)
  bank.py --check BANK [--old OLD]    refuses a broken or shrunken bank (exit 1)
Test: python -I tests/test_bank.py"""
import datetime
import json
import os
import re
import sys

BUCKET = "aws-public-blockchain"
ROOT = BUCKET + "/v1.1/hyperliquid/parquet/"
SRC = "Hyperliquid trades, AWS Public Blockchain Data, https://registry.opendata.aws/aws-public-blockchain"
FIRST, FULL, MARK0 = "2025-05-25", "2025-05-26", "2023-05-20"      # first hour of trades, first whole day, first mark price
COIN = re.compile(r"^k?[A-Z0-9]{1,12}$")                            # not "xyz:NVDA", "@107", "#811" or "PURR/USDC"
OUTSIDE = ("Auto-Deleveraging", "Net Child Vaults", "Settlement")   # and every "Liquidated …": the liquidator's take-over
TFS = {"1h": 3600, "4h": 14400, "1d": 86400, "1w": 604800}
MONDAY = 345600                                                     # the first Monday after 1970-01-01
NOT_IN = {"APEX"}                                                   # no second source to hold its prices against (2026-12-26)
UTC = datetime.timezone.utc
_FS = None


def day_t(d):
    return int(datetime.datetime.strptime(d, "%Y-%m-%d").replace(tzinfo=UTC).timestamp())


def day_s(t):
    return datetime.datetime.fromtimestamp(t, UTC).strftime("%Y-%m-%d")


def sym(coin):
    return "1000" + coin[1:] if coin[0] == "k" else coin


def fs():
    global _FS
    if _FS is None:
        import pyarrow.fs as pf
        kw = {"proxy_options": os.environ["HTTPS_PROXY"]} if os.environ.get("HTTPS_PROXY") else {}
        _FS = pf.S3FileSystem(anonymous=True, region="us-east-2", request_timeout=60, connect_timeout=20, **kw)
    return _FS


def listing(folder):
    import pyarrow.fs as pf
    return sorted(x.path for x in fs().get_file_info(pf.FileSelector(ROOT + folder, allow_not_found=True)) if x.path.endswith(".parquet") and x.size)


def table(path, cols):
    import pyarrow.parquet as pq
    for i in range(4):
        try:
            return pq.ParquetFile(fs().open_input_file(path)).read(columns=cols)
        except OSError:
            if i == 3:
                raise


# ---------------------------------------------------------------------------------------------------- trades -> hours
def hours(tables):
    """[arrow tables of fills] -> {coin: {hour: [t, o, h, l, c, v, tb]}}; the order of the rows is the order of the trades"""
    import duckdb
    db, got = duckdb.connect(), {}
    seen = {}
    for n, T in enumerate(tables):
        db.register("f", T)
        skip = " and ".join(f"dir <> '{d}'" for d in OUTSIDE)
        q = f"""
          with x as (select coin, tid, epoch_ms(time) ms, px::double px, sz::double sz, side, row_number() over () n
                     from f where crossed and px > 0 and sz > 0 and regexp_full_match(coin, '{COIN.pattern[1:-1]}')
                       and {skip} and not starts_with(dir, 'Liquidated')),
               y as (select * from x qualify row_number() over (partition by coin, tid, px, sz, ms order by n) = 1)
          select coin, ms // 3600000 * 3600 h, arg_min(px, (ms, n)) o, max(px) hi, min(px) lo, arg_max(px, (ms, n)) c,
                 sum(sz) v, sum(sz) filter (side = 'B') tb, min(ms) a, max(ms) b from y group by all"""
        for coin, h, o, hi, lo, c, v, tb, a, b in db.execute(q).fetchall():
            tb = tb or 0.0
            k, r = (coin, int(h)), got.setdefault(coin, {}).get(int(h))
            if r is None:
                got[coin][int(h)] = [int(h), o, hi, lo, c, v, tb]
                seen[k] = [a, b]
                continue
            if a < seen[k][0]:
                r[1], seen[k][0] = o, a
            if b >= seen[k][1]:
                r[4], seen[k][1] = c, b
            r[2], r[3], r[5], r[6] = max(r[2], hi), min(r[3], lo), r[5] + v, r[6] + tb
        db.unregister("f")
    return got


COLS = ["time", "coin", "px", "sz", "side", "crossed", "tid", "dir"]


def files_of(day):
    """the day's files; on the day the source changed its layout an hour is there twice: the newer layout wins"""
    by = {}
    for p in listing(f"fills/date={day}"):
        m = re.search(r"/(node_fills(?:_by_block)?)-(\d\d)\.parquet$", p)
        if m and (m.group(2) not in by or "by_block" in m.group(1)):
            by[m.group(2)] = p
    return by


def day_hours(day, only=None):
    by = files_of(day)
    return hours(table(p, COLS) for h, p in sorted(by.items()) if only is None or int(h) in only), sorted(int(h) for h in by)


def day_mark(day):
    """{coin: [t, o, h, l, c, 0, 0]} from the mark price of every minute"""
    import duckdb
    rows, t0 = {}, day_t(day)
    for p in listing(f"asset_ctxs/date={day}"):
        T = table(p, ["time", "coin", "mark_px"])
        db = duckdb.connect()
        db.register("m", T)
        for c, n, o, hi, lo, cl in db.execute(f"""select coin, count(*), arg_min(mark_px, time), max(mark_px), min(mark_px), arg_max(mark_px, time)
                from m where mark_px > 0 and regexp_full_match(coin, '{COIN.pattern[1:-1]}') group by coin""").fetchall():
            if n >= 600:                                            # less than ten hours of minutes is no day
                rows[c] = [t0, o, hi, lo, cl, 0, 0]
    return rows


# ---------------------------------------------------------------------------------------------------- the store
def short(x):
    """volumes to 9 figures (a sum of floats has a tail of noise); prices stay exactly as traded"""
    return float(f"{x:.9g}") if x else 0


def clean(r):
    return [r[0], r[1], r[2], r[3], r[4], short(r[5]), short(min(r[6], r[5]))]


def start(tf, t):
    return t - (t - MONDAY) % 604800 if tf == "1w" else t - t % TFS[tf]


def derive(tf, rows):
    """bigger candles from smaller ones (exact for open, high, low, close and volume)"""
    out = []
    for r in rows:
        b = start(tf, r[0])
        if out and out[-1][0] == b:
            z = out[-1]
            z[2], z[3], z[4], z[5], z[6] = max(z[2], r[2]), min(z[3], r[3]), r[4], z[5] + r[5], z[6] + r[6]
        else:
            out.append([b, r[1], r[2], r[3], r[4], r[5], r[6]])
    return [clean(r) for r in out]


def chunk(tf, t):
    d = datetime.datetime.fromtimestamp(t, UTC)
    return f"{d.year:04d}-{d.month:02d}" if tf == "1h" else f"{d.year:04d}"


def load(p, default=None):
    try:
        with open(p, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return default


def dump(p, x):
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p + ".tmp", "w", encoding="utf-8") as f:
        json.dump(x, f, separators=(",", ":"))
    os.replace(p + ".tmp", p)


def read(bank, s, tf, since=None):
    d, out = os.path.join(bank, s, tf), []
    for n in sorted(os.listdir(d)) if os.path.isdir(d) else []:
        if since is None or n[:-5] >= chunk(tf, since):
            out += load(os.path.join(d, n), [])
    return out


def write(bank, s, tf, rows):
    by = {}
    for r in rows:
        by.setdefault(chunk(tf, r[0]), []).append(r)
    for k, a in by.items():
        dump(os.path.join(bank, s, tf, k + ".json"), a)


def closed(tf, rows, until):
    return [r for r in rows if r[0] + TFS[tf] <= until]


def index(bank, until, old=None):
    s = {}
    for name in sorted(os.listdir(bank)):
        if not os.path.isdir(os.path.join(bank, name)):
            continue
        for tf in TFS:
            r = read(bank, name, tf)
            if r:
                s.setdefault(name, {})[tf] = [r[0][0], r[-1][0], len(r)]
    j = {"t": datetime.datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"), "until": until, "src": SRC, "trades_from": day_t(FIRST), "s": s}
    dump(os.path.join(bank, "index.json"), j)
    return j


def keep(rows1h, until):
    """a coin is in the bank while it trades: a trade in at least 60% of the last 30 days' hours, and 20 days of history"""
    lo = until - 30 * 86400
    n = sum(1 for r in rows1h if r[0] >= lo)
    return bool(rows1h) and n >= 0.6 * 720 and rows1h[0][0] <= until - 20 * 86400


def build(bank, s, h1, marks, until):
    h1 = [clean(r) for r in closed("1h", h1, until)]
    write(bank, s, "1h", h1)
    part = {"4h": day_t(FIRST) + 16 * 3600, "1w": start("1w", day_t(MARK0)) + 604800}       # the source starts inside these: no half candles
    write(bank, s, "4h", [r for r in closed("4h", derive("4h", h1), until) if r[0] >= part["4h"]])
    d1 = [r for r in derive("1d", h1) if r[0] >= day_t(FULL)]
    d1 = [clean(r) for r in marks if r[0] < day_t(FULL) and (not d1 or r[0] < d1[0][0])] + d1
    write(bank, s, "1d", closed("1d", d1, until))
    write(bank, s, "1w", [r for r in closed("1w", derive("1w", d1), until) if r[0] >= part["1w"]])


def merge(parts, bank, old=None):
    H, M, until = {}, {}, 0
    known = set((load(os.path.join(old, "index.json"), {}) if old else {}).get("s", {}))
    for n in sorted(os.listdir(parts)):
        j = load(os.path.join(parts, n))
        if j is None:
            raise SystemExit(f"broken part {n}")
        if n.startswith("day-"):
            if j["files"] != 24 and j["day"] not in (FIRST, max(x[4:14] for x in os.listdir(parts) if x.startswith("day-"))):
                print(f"::warning::{j['day']}: {j['files']} hours in the source")
            until = max(until, j["until"])
            for c, r in j["h"].items():
                H.setdefault(sym(c), []).extend(r)
        else:
            for c, r in j["d"].items():
                M.setdefault(sym(c), []).append(r)
    n = 0
    for s in sorted(H):
        by = {}
        for r in H[s]:                                              # an hour told by two days' files (a trade just past midnight)
            z = by.get(r[0])
            if z is None:
                by[r[0]] = r
            elif r[5] > z[5]:
                by[r[0]] = r
        h1 = [by[t] for t in sorted(by)]
        if s in NOT_IN or s not in known and not keep(h1, until):          # a coin once in the bank keeps its past
            continue
        n += 1
        build(bank, s, h1, sorted(M.get(s, [])), until)
    j = index(bank, until)
    print(f"{n} coins, until {day_s(until)} {until % 86400 // 3600:02d}:00")
    return j


def update(bank, most=96):
    j = load(os.path.join(bank, "index.json"))
    if not j or not j.get("s"):
        raise SystemExit("no bank to add to")
    until, got, t = j["until"], {}, j["until"]
    now = int(datetime.datetime.now(UTC).timestamp())
    while t < now and t < until + most * 3600:
        day = day_s(t)
        first = t % 86400 // 3600
        by = files_of(day)
        run = []
        for h in range(first, 24):                                  # whole hours in a row only; a missing one stops here
            if f"{h:02d}" not in by:
                break
            run.append(h)
        if not run:
            break
        for c, r in hours(table(by[f"{h:02d}"], COLS) for h in run).items():
            for k, z in r.items():
                if day_t(day) + run[0] * 3600 <= k <= day_t(day) + run[-1] * 3600:
                    got.setdefault(sym(c), {})[k] = z
        t = day_t(day) + (run[-1] + 1) * 3600
        if run[-1] != 23:
            break
    if t == until:
        print("nothing new in the source")
        return 3
    for s in j["s"]:
        new = [clean(got[s][k]) for k in sorted(got.get(s, {})) if k >= until]
        for tf in TFS:
            since = start(tf, until) if tf != "1h" else until
            small = {"4h": "1h", "1d": "1h", "1w": "1d"}.get(tf)
            if tf == "1h":
                add = new
            else:
                add = closed(tf, derive(tf, [r for r in read(bank, s, small, since) if r[0] >= since]), t)
            if not add:
                continue
            old = read(bank, s, tf, add[0][0])
            by = {r[0]: r for r in old}
            by.update({r[0]: r for r in add})
            write(bank, s, tf, [by[k] for k in sorted(by)])
    index(bank, t)
    print(f"{len(got)} coins seen, {(t - until) // 3600} new hours, until {day_s(t)} {t % 86400 // 3600:02d}:00")
    return 0


def check(bank, old=None):
    """a bank that lost a coin's past, has a broken candle or a price that jumped a hundredfold is never published"""
    j, bad = load(os.path.join(bank, "index.json")), []
    if not j or len(j.get("s", {})) < 50:
        return ["fewer than 50 coins"]
    for s, e in j["s"].items():
        for tf in TFS:
            rows = read(bank, s, tf)
            if (tf not in e or [rows[0][0], rows[-1][0], len(rows)] != e[tf]) if rows else (tf in e or tf in ("1h", "1d")):
                bad.append(f"{s} {tf}: not as the index says")
                continue
            p = None
            for r in rows:
                if len(r) != 7 or r[0] % TFS[tf] != (MONDAY % 604800 if tf == "1w" else 0) or not 0 < r[3] <= min(r[1], r[4]) or not r[2] >= max(r[1], r[4]) or r[5] < 0 or not 0 <= r[6] <= r[5] * 1.000001:
                    bad.append(f"{s} {tf} {r}: broken candle")
                    break
                if p and (r[0] <= p[0] or not 0.01 < r[1] / p[4] < 100):
                    bad.append(f"{s} {tf} {r[0]}: order or a jump")
                    break
                p = r
    o = load(os.path.join(old, "index.json")) if old else None
    if o:
        gone = [s for s in o["s"] if s not in j["s"]]
        if gone:
            bad.append("lost: " + " ".join(gone))
        for s, e in o["s"].items():
            for tf, z in e.items():
                y = j["s"].get(s, {}).get(tf)
                if y and (y[0] > z[0] or y[1] < z[1] or y[2] < z[2]):
                    bad.append(f"{s} {tf}: {z} became {y}")
    return bad


def back(bank, hours):
    """the last hours taken off, so that --update reads them again from the source (a repair, or a trial of the whole path)"""
    p = os.path.join(bank, "index.json")
    j = load(p)
    until = j["until"] - hours * 3600
    for s in j["s"]:
        for tf in TFS:
            rows = read(bank, s, tf)
            left = closed(tf, rows, until)
            for n in {chunk(tf, r[0]) for r in rows} - {chunk(tf, r[0]) for r in left}:
                os.remove(os.path.join(bank, s, tf, f"{n}.json"))
            write(bank, s, tf, left)
    index(bank, until)
    print(f"{hours} hours taken off, until {day_s(until)} {until % 86400 // 3600:02d}:00")


def main(a):
    if a[0] == "--day":
        h, f = day_hours(a[1])
        lo = day_t(a[1])
        h = {c: [clean(r[k]) for k in sorted(r) if lo <= k < lo + 86400] for c, r in h.items()}
        dump(os.path.join(a[2], f"day-{a[1]}.json"), {"day": a[1], "files": len(f), "until": lo + (max(f) + 1) * 3600, "h": h})
        print(a[1], len(f), "files", len(h), "coins")
    elif a[0] == "--mark":
        d = day_mark(a[1])
        dump(os.path.join(a[2], f"mark-{a[1]}.json"), {"day": a[1], "d": d})
        print(a[1], len(d), "coins by mark price")
    elif a[0] == "--merge":
        merge(a[1], a[2], a[a.index("--old") + 1] if "--old" in a else None)
    elif a[0] == "--update":
        return update(a[1], int(a[a.index("--hours") + 1]) if "--hours" in a else 96)
    elif a[0] == "--back":
        back(a[1], int(a[2]))
    elif a[0] == "--check":
        bad = check(a[1], a[a.index("--old") + 1] if "--old" in a else None)
        for b in bad[:30]:
            print("::error::" + b)
        print("bank ok" if not bad else f"{len(bad)} faults")
        return 1 if bad else 0
    else:
        raise SystemExit(__doc__)
    return 0


if __name__ == "__main__":
    if len(sys.argv) < 3:
        raise SystemExit(__doc__)
    sys.exit(main(sys.argv[1:]))
