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
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36",
    "Accept": "application/json",
}


def get(url, data=None, headers=None, timeout=25):
    h = dict(UA)
    if headers:
        h.update(headers)
    req = urllib.request.Request(url, data=data, headers=h)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8"))


def first_ok(attempts):
    """Try several (url, headers) options in order; return the first JSON that works."""
    last = None
    for url, headers in attempts:
        try:
            return get(url, headers=headers)
        except Exception as ex:  # noqa: BLE001
            last = ex
    raise last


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
    if any(k in t for k in ("airdrop", "launchpool", "launchpad", "megadrop", "hodler", "wallet tge", "tge")):
        return "airdrop"
    if ("world premiere" in t or " listed on " in t or "seed tag" in t or "innovation zone" in t
            or ("will launch" in t and "spot" in t)):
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
    hdr = {"clienttype": "web", "lang": "en", "Accept-Language": "en-US,en;q=0.9"}
    base = "https://www.binance.com/bapi/composite/v1/public/cms/article/"
    attempts = [
        (base + "catalog/list/query?catalogId=48&pageNo=1&pageSize=30", hdr),
        (base + "list/query?type=1&catalogId=48&pageNo=1&pageSize=30", hdr),
        (base + "list/query?type=1&pageNo=1&pageSize=30&catalogId=48&lang=en", None),
    ]
    d = first_ok(attempts)
    data = d.get("data") or {}
    arts = []
    for cat in data.get("catalogs") or []:
        arts += cat.get("articles") or []
    arts += data.get("articles") or []
    if not arts:
        raise ValueError("no articles in response")
    return [item("Binance", a["title"],
                 "https://www.binance.com/en/support/announcement/" + a["code"],
                 iso(ts_ms=a.get("releaseDate"))) for a in arts]


def okx():
    d = get("https://www.okx.com/api/v5/support/announcements?annType=announcements-new-listings")
    out = []
    for blk in d["data"]:
        for a in blk["details"]:
            out.append(item("OKX", a["title"], a["url"], iso(ts_ms=a.get("pTime"))))
    return out


def bybit():
    path = "/v5/announcements/index?locale=en-US&type=new_crypto&limit=30"
    attempts = [("https://%s%s" % (h, path), None) for h in ("api.bybit.com", "api.bytick.com", "api.bybit.nl")]
    d = first_ok(attempts)
    return [item("Bybit", a["title"], a["url"], iso(ts_ms=a.get("dateTimestamp")))
            for a in d["result"]["list"]]


def kucoin():
    d = get("https://api.kucoin.com/api/v3/announcements?annType=new-listings&lang=en_US&pageSize=30")
    out = []
    for a in d["data"]["items"]:
        out.append(item("KuCoin", a["annTitle"], a["annUrl"], iso(ts_ms=a.get("cTime"))))
    return out


# ---------- tokens that are expected to launch (prediction markets) ----------
def polymarket():
    q = urllib.parse.quote("FDV")
    d = get("https://gamma-api.polymarket.com/public-search?q=%s&events_status=active&limit_per_type=50" % q)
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
    out.sort(key=lambda x: float(x.get("volume") or 0), reverse=True)
    return out


# ---------- newly tracked DeFi protocols (many have no token yet = possible future airdrop) ----------
def protocols():
    d = get("https://api.llama.fi/protocols", timeout=90)
    cutoff = time.time() - 30 * 86400
    rows = [p for p in d if (p.get("listedAt") or 0) >= cutoff]
    rows.sort(key=lambda p: p["listedAt"], reverse=True)
    out = []
    for p in rows[:80]:
        sym = (p.get("symbol") or "").strip()
        no_token = sym in ("", "-")
        out.append({
            "name": p.get("name"),
            "category": p.get("category"),
            "chains": (p.get("chains") or [])[:3],
            "tvl": p.get("tvl"),
            "no_token": no_token,
            "symbol": None if no_token else sym,
            "date": iso(ts_s=p["listedAt"]),
            "url": p.get("url") or "",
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
        "protocols": run("DefiLlama New Protocols", protocols, status),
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
