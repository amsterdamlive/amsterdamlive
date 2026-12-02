"""Jazzin' Amsterdam (jazzin.amsterdam): a near-complete calendar of live jazz in Amsterdam, from big halls to
weekly sessions in small bars, partly sent in by musicians and venues.

The front page carries its event list (about four weeks, up to 200 gigs) as data inside the page, so one request a
refresh is enough. Each gig has a title, date, time, venue, address, price and a link to the venue's own page.
Venues we already read from their own site are skipped here, so the venue's own listing wins.
"""
import datetime, json, re, subprocess

try:
    from _price import clean as clean_price
except ImportError:
    from parsers._price import clean as clean_price

URL = "https://jazzin.amsterdam/"
UA = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/128.0 Safari/537.36"
# Jazzin' source ids of venues that have their own reader on this site
OWN = {"bim", "bimhuis", "zaal100", "melkweg", "splendor", "nieuweanita", "volkshotel", "carre", "tolhuistuin", "paradiso",
       "muziekgebouw", "orgelpark", "omval", "ziggodome", "afaslive", "maloemelo", "comedycafe", "debalie", "pllek"}
OWN_VENUES = re.compile(r"^(bimhuis|zaal 100|melkweg|splendor|de nieuwe anita|volkshotel|carr[eé]|tolhuistuin|paradiso|muziekgebouw|orgelpark|maloe melo|mezrab)\b", re.I)


def fetch(out):
    r = subprocess.run(["curl", "-sS", "-L", "-m", "60", "-A", UA, "-o", out, "-w", "%{http_code}", URL], capture_output=True, text=True)
    if r.stdout.strip() != "200": raise RuntimeError(f"HTTP {r.stdout.strip()}")
    n = len(_items(open(out, errors="ignore").read()))
    if not n: raise RuntimeError("no gigs in page (layout change?)")
    return n


def _items(html):
    """The gig objects from the page's embedded data (Next.js flight chunks)."""
    chunks = re.findall(r'self\.__next_f\.push\(\[1,"(.*?)"\]\)', html, re.S)
    text = ""
    for c in chunks:
        try: text += json.loads('"' + c + '"')
        except ValueError: pass
    out, seen = [], set()
    for m in re.finditer(r'\{"calendar":"', text):
        try: o, _ = json.JSONDecoder().raw_decode(text[m.start():])
        except ValueError: continue
        if o.get("date") and o.get("title") and o.get("id") not in seen:
            seen.add(o.get("id")); out.append(o)
    return out


def _clean(s):
    return re.sub(r"\s+", " ", s or "").strip()


def parse(html, today):
    out = []
    for o in _items(html):
        if o.get("archive") or o.get("source") in OWN: continue
        d = o.get("date", "")
        if d < today.isoformat(): continue
        venue = _clean(o.get("venue")).rstrip(" ,")
        if not venue or OWN_VENUES.search(venue): continue
        addr = _clean(o.get("address"))
        pc = re.search(r"\b(\d{4}) ?[a-z]{2}\b", addr, re.I)
        if (pc and not 1000 <= int(pc.group(1)) <= 1109) or re.search(r"\((?!amsterdam)[a-z ]+\)\s*$", venue, re.I): continue   # Laren, Aalsmeer, Diemen and so on
        url = o.get("site") or URL
        if re.search(r"[?&](gclid|gad_source|gbraid|fbclid|utm_)", url): url = url.split("?")[0]
        e = {"t": _clean(o["title"]), "d": d, "v": venue, "u": url, "c": "live", "s": "jazzin"}
        tm = o.get("time") or ""
        if re.match(r"\d\d:\d\d", tm) and tm[:5] != "00:00": e["h"] = tm[:5]
        if addr: e["addr"] = addr
        price = _clean(str(o.get("price") or ""))
        if price:
            p = clean_price(price.replace("€", "").strip() if re.search(r"\d", price) else price)
            if p: e["p"] = p
        out.append(e)
    return out
