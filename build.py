#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# Author: Omid Dabbaghchi Mokri
"""data.entekhab.net: copies the heavy public folders of entekhab.net into the site folder and writes its manifest.

  python -I build.py SRC SITE [BANK]              SRC: a checkout of omidmokri/coinkurd, SITE: a new folder,
                                                  BANK: a checkout of this repository's branch bank (bank.py)
  python -I build.py --status SITE FILE WEEK      a small status file for the repository

  /manifest.json   {"t": iso, "n": files, "bytes": total, "f": {"data/ohlc/BTC/1h/2020-01.json": "<first 16 hex of sha256>", ...}}

Only the folders and file types listed here are ever published, and never a link or a hidden file. A site over LIMIT
stops the run, so the last good one stays online: that is the moment to open the next repository."""
import datetime
import hashlib
import json
import os
import re
import shutil
import sys

SETS = {"data/ohlc": (".json",), "data/fxo": (".json",), "data/deepimg": (".jpg", ".webp"), "data/postimg": (".jpg", ".webp")}
NAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]*$")
LIMIT = 950 * 1000 * 1000                       # GitHub Pages: a published site may be no larger than 1 GB
LEAST = 5000                                    # fewer files than this means a broken checkout, not a smaller archive
PAGE = """<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="robots" content="noindex"><meta name="author" content="Omid Dabbaghchi Mokri"><title>entekhab.net data</title>
<style>body{margin:0;min-height:100vh;display:grid;place-items:center;background:#0b0b0d;color:#eee;font:16px/1.7 system-ui,sans-serif;text-align:center}a{color:#f7931a}</style>
</head><body><p>Data files of <a href="https://entekhab.net/">entekhab.net</a><br><small>&copy; Omid Dabbaghchi Mokri</small></p></body></html>
"""


def build(src, site, bank=None):
    if os.path.exists(site):
        raise SystemExit(f"{site} exists already")
    files, total = {}, 0
    for src, base, kinds in [(src, b, k) for b, k in SETS.items()] + ([(bank, "bank", (".json",))] if bank else []):
        for folder, dirs, names in os.walk(os.path.join(src, base)):
            dirs[:] = sorted(d for d in dirs if NAME.match(d) and not os.path.islink(os.path.join(folder, d)))
            for n in sorted(names):
                p = os.path.join(folder, n)
                if not NAME.match(n) or not n.endswith(kinds) or os.path.islink(p):
                    continue
                rel = os.path.relpath(p, src).replace(os.sep, "/")
                blob = open(p, "rb").read()
                if n.endswith(".json"):
                    json.loads(blob)                            # a broken file never goes out
                out = os.path.join(site, rel)
                os.makedirs(os.path.dirname(out), exist_ok=True)
                shutil.copyfile(p, out)
                files[rel] = hashlib.sha256(blob).hexdigest()[:16]
                total += len(blob)
    if bank and "bank/index.json" not in files:
        raise SystemExit("the bank has no index")
    if len(files) < LEAST:
        raise SystemExit(f"only {len(files)} files: the checkout is not whole")
    if total > LIMIT:
        raise SystemExit(f"{total / 1e6:.0f} MB is over the limit of one Pages site: time for the next repository")
    if total > LIMIT * 0.85:
        print(f"::warning::{total / 1e6:.0f} MB: this Pages site is nearly full")
    now = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    with open(os.path.join(site, "manifest.json"), "w", encoding="utf-8") as f:
        json.dump({"t": now, "n": len(files), "bytes": total, "f": files}, f, separators=(",", ":"))
    for n in ("index.html", "404.html"):
        with open(os.path.join(site, n), "w", encoding="utf-8") as f:
            f.write(PAGE)
    print(f"{len(files)} files, {total / 1e6:.1f} MB")


def status(site, out, week):
    m = json.load(open(os.path.join(site, "manifest.json"), encoding="utf-8"))
    with open(out, "w", encoding="utf-8") as f:
        json.dump({"week": week, "t": m["t"], "files": m["n"], "bytes": m["bytes"]}, f, indent=1)
        f.write("\n")


if __name__ == "__main__":
    a = sys.argv[1:]
    if len(a) == 4 and a[0] == "--status":
        status(*a[1:])
    elif len(a) in (2, 3):
        build(*a)
    else:
        raise SystemExit(__doc__)
