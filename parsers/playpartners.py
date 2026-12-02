"""Play Partners (playpartners.nl/events): consent-based workshops and play spaces around intimacy, sexuality,
non-monogamy and kink, mostly in Amsterdam (some in Utrecht, which are left out).

The site runs on Squarespace, whose events page also answers as JSON (?format=json) with every upcoming event's
title, start and end, and address, so one request a refresh is enough.
"""
import datetime, html as H, json, re, subprocess
from zoneinfo import ZoneInfo

try:
    from _price import clean as clean_price
except ImportError:
    from parsers._price import clean as clean_price

BASE = "https://www.playpartners.nl"
URL = BASE + "/events?format=json"
UA = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/128.0 Safari/537.36"
AMS = ZoneInfo("Europe/Amsterdam")
PRICE = re.compile(r"(?:tickets?|price|prijs|costs?|investment|contribution)\s*:?\s*(?:from |vanaf )?€\s*(\d+(?:[.,]\d{1,2})?)", re.I)


def fetch(out):
    r = subprocess.run(["curl", "-sS", "-L", "-m", "60", "-A", UA, "-o", out, "-w", "%{http_code}", URL], capture_output=True, text=True)
    if r.stdout.strip() != "200": raise RuntimeError(f"HTTP {r.stdout.strip()}")
    d = json.load(open(out))
    # keep only what the parser needs: the full answer is several MB
    slim = [{k: e.get(k) for k in ("title", "startDate", "endDate", "location", "fullUrl", "excerpt", "body")} for e in d.get("upcoming") or []]
    json.dump(slim, open(out, "w"))
    return len(slim)


def _text(s):
    return re.sub(r"\s+", " ", H.unescape(re.sub(r"<[^>]+>", " ", s or ""))).strip()


def parse(raw, today):
    out = []
    for e in json.loads(raw):
        loc = e.get("location") or {}
        where = " ".join(str(loc.get(k) or "") for k in ("addressTitle", "addressLine1", "addressLine2"))
        if "amsterdam" not in where.lower(): continue
        try:
            st = datetime.datetime.fromtimestamp(e["startDate"] / 1000, AMS); en = datetime.datetime.fromtimestamp(e["endDate"] / 1000, AMS)
        except (KeyError, TypeError, ValueError): continue
        if st.date() < today: continue
        title = re.sub(r"\s*\(copy\)\s*$", "", _text(e.get("title")), flags=re.I)
        venue = (loc.get("addressTitle") or "").split(",")[0].strip() or "Play Partners"
        ev = {"t": title, "d": st.date().isoformat(), "h": st.strftime("%H:%M"), "v": venue, "u": BASE + (e.get("fullUrl") or "/events"),
              "c": "club" if re.search(r"\bparty\b|playcastle|play ?space", title, re.I) else "workshop", "s": "playpartners"}
        if en > st and en.date() == st.date(): ev["eh"] = en.strftime("%H:%M")
        addr = ", ".join(x for x in (loc.get("addressLine1"), loc.get("addressLine2")) if x)
        if addr: ev["addr"] = addr
        body = _text(e.get("body") or "")
        pm = PRICE.search(body)
        if pm:
            p = clean_price(pm.group(1))
            if p: ev["p"] = ("from " + p) if re.search(r"from|vanaf", pm.group(0), re.I) else p
        ex = _text(e.get("excerpt") or "")
        if not ex or ex.lower() == title.lower(): ex = body
        if ex and ex.lower() != title.lower(): ev["b"] = ex[:220]
        out.append(ev)
    return out
