#!/usr/bin/env python3
"""Daily data fetcher for the Pre-Launch Coin Tracker.

Fetches public, keyless endpoints and writes ../data.json.
Every source is wrapped in try/except, so one failing source never breaks the rest.
Only the Python standard library is used (no pip install needed).
"""
import json
import os
import re
import sys
import time
import urllib.parse
import urllib.request
from datetime import datetime, timezone

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "data.json")
UA = {
    "User-Agent": "Mozilla/5.0 (compatible; prelaunch-tracker/1.0)",
    "Accept": "application/json",
}


def get(url, data=None, headers=None, timeout=25):
    h = dict(UA)
    if headers:
        h.update(headers)
    req = urllib.request.Request(url, data=data, headers=h)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8"))


def iso(ts_ms=None, ts_s=None):
    if ts_ms is not None:
        ts_s = float(ts_ms) / 1000.0
    if ts_s is None:
        return None
    return datetime.fromtimestamp(float(ts_s), tz=timezone.utc).isoformat()


def classify(title):
    t = title.lower()
    if "pre-market" in t or "premarket" in t:
        return "premarket"
    if any(k in t for k in ("airdrop", "launchpool", "launchpad", "megadrop", "hodler", "alpha", "wallet tge", "tge")):
        return "airdrop"
    if "seed tag" in t or "innovation zone" in t:
        return "listing"
    if any(k in t for k in ("will list", "to list", "lists ", "listing", "will add", "new listing")):
        return "listing"
    if "futures" in t or "perpetual" in t:
        return "futures"
    return "other"


def tickers(title):
    found = re.findall(r"\(([A-Z0-9]{2,12})\)", title)
    return list(dict.fromkeys(found))


def item(exchange, title, url, ts):
    return {
        "exchange": exchange,
        "title": title.strip(),
        "url": url,
        "date": ts,
        "category": classify(title),
        "tickers": tickers(title),
    }


# ---------- exchange announcements ----------
def binance():
    url = ("https://www.binance.com/bapi/composite/v1/public/cms/article/list/query"
           "?type=1&catalogId=48&pageNo=1&pageSize=30")
    d = get(url)
    out = []
    for cat in d["data"]["catalogs"]:
        for a in cat["articles"]:
            out.append(item("Binance", a["title"],
                            "https://www.binance.com/en/support/announcement/" + a["code"],
                            iso(ts_ms=a.get("releaseDate"))))
    return out


def okx():
    d = get("https://www.okx.com/api/v5/support/announcements?annType=announcements-new-listings")
    out = []
    for blk in d["data"]:
        for a in blk["details"]:
            out.append(item("OKX", a["title"], a["url"], iso(ts_ms=a.get("pTime"))))
    return out


def bybit():
    d = get("https://api.bybit.com/v5/announcements/index?locale=en-US&type=new_crypto&limit=30")
    out = []
    for a in d["result"]["list"]:
        out.append(item("Bybit", a["title"], a["url"], iso(ts_ms=a.get("dateTimestamp"))))
    return out


def kucoin():
    d = get("https://api.kucoin.com/api/v3/announcements?annType=new-listings&lang=en_US&pageSize=30")
    out = []
    for a in d["data"]["items"]:
        out.append(item("KuCoin", a["annTitle"], a["annUrl"], iso(ts_ms=a.get("cTime"))))
    return out


# ---------- funding (early-stage projects) ----------
def raises():
    d = get("https://api.llama.fi/raises", timeout=40)
    cutoff = time.time() - 45 * 86400
    rows = [r for r in d.get("raises", []) if (r.get("date") or 0) >= cutoff]
    rows.sort(key=lambda r: r["date"], reverse=True)
    out = []
    for r in rows[:100]:
        out.append({
            "name": r.get("name"),
            "round": r.get("round"),
            "amount_m": r.get("amount"),
            "sector": r.get("sector") or r.get("category"),
            "chains": r.get("chains") or [],
            "leads": r.get("leadInvestors") or [],
            "date": iso(ts_s=r["date"]),
            "url": r.get("source") or "",
        })
    return out


# ---------- prediction markets about upcoming token launches ----------
def polymarket():
    q = urllib.parse.quote("FDV")
    d = get("https://gamma-api.polymarket.com/public-search?q=%s&events_status=active&limit_per_type=25" % q)
    out = []
    for e in d.get("events", []):
        title = e.get("title") or ""
        tl = title.lower()
        if "fdv" not in tl and "market cap" not in tl and "launch" not in tl:
            continue
        out.append({
            "title": title,
            "url": "https://polymarket.com/event/" + (e.get("slug") or ""),
            "end": e.get("endDate"),
            "volume": e.get("volume"),
        })
    return out


# ---------- brand-new on-chain tokens (VERY high risk) ----------
def dexscreener():
    d = get("https://api.dexscreener.com/token-profiles/latest/v1")
    out = []
    for t in d[:40]:
        out.append({
            "chain": t.get("chainId"),
            "address": t.get("tokenAddress"),
            "description": (t.get("description") or "")[:160],
            "url": t.get("url"),
            "links": [l.get("url") for l in (t.get("links") or []) if l.get("url")][:3],
        })
    return out


def run(name, fn, status):
    try:
        res = fn()
        status[name] = {"ok": True, "count": len(res), "error": None}
        return res
    except Exception as ex:  # noqa: BLE001 - we want to catch everything per source
        status[name] = {"ok": False, "count": 0, "error": "%s: %s" % (type(ex).__name__, str(ex)[:140])}
        return []


def main():
    prev = {}
    if os.path.exists(OUT):
        try:
            with open(OUT, encoding="utf-8") as f:
                prev = json.load(f)
        except Exception:  # noqa: BLE001
            prev = {}
    prev_urls = {x.get("url") for x in prev.get("listings", [])}
    had_prev = bool(prev_urls)

    status = {}
    listings = []
    for name, fn in (("Binance", binance), ("OKX", okx), ("Bybit", bybit), ("KuCoin", kucoin)):
        listings += run(name, fn, status)
    for x in listings:
        x["new"] = had_prev and x["url"] not in prev_urls
    listings.sort(key=lambda x: x.get("date") or "", reverse=True)

    data = {
        "updated": datetime.now(timezone.utc).isoformat(),
        "status": status,
        "listings": listings,
        "polymarket": run("Polymarket", polymarket, status),
        "raises": run("DefiLlama Raises", raises, status),
        "onchain": run("DexScreener", dexscreener, status),
    }
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=1)
    ok = sum(1 for s in status.values() if s["ok"])
    print("Wrote data.json: %d/%d sources OK" % (ok, len(status)))
    for k, v in status.items():
        print(" -", k, "OK" if v["ok"] else "FAIL", v["count"], v["error"] or "")
    if ok == 0:
        sys.exit(1)


if __name__ == "__main__":
    main()
