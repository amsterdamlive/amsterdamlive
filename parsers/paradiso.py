"""Paradiso (paradiso.nl/en/program): concerts and club nights at Paradiso and the halls it programmes elsewhere.

The program page is server-rendered with the next few days of events embedded as Next.js data ("eventType" objects with
startDateTime in local time, subtitle, location and a soldOut flag). Later events load in the browser only, so this
part is covered by the list page. Later dates come from Paradiso's public sitemap: every event page holds schema.org
Event data (start, end, place, price, availability), read once and kept in paradiso_cache.json, so each run only opens
pages it has not seen (and re-checks events in the next 10 days for sold out). Each event's own page
gives the ticket price ("Ticket € 45,40", plus a note when a membership is needed); those pages are fetched once
(one per second). Highlight blocks on the page use another time format and are ignored.
"""
import datetime, json, os, re, subprocess, time
from html import unescape

try:
    from _price import clean as clean_price
except ImportError:
    from parsers._price import clean as clean_price

BASE = "https://www.paradiso.nl"
LIST = BASE + "/en/program"
UA = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/128.0 Safari/537.36"
CLUB = re.compile(r"club ?night|clubnacht|\bdj\b|\bparty\b|rave", re.I)


def _curl(url, out):
    r = subprocess.run(["curl", "-sS", "-L", "-m", "45", "-A", UA, "-o", out, "-w", "%{http_code}", url], capture_output=True, text=True)
    return r.stdout.strip()


def _payload(html):
    parts = re.findall(r'self\.__next_f\.push\(\[1,"(.*?)"\]\)', html, re.S)
    out = []
    for p in parts:
        try: out.append(json.loads('"' + p + '"'))
        except ValueError: pass
    return "".join(out)


def _events(html):
    s, dec, out = _payload(html), json.JSONDecoder(), {}
    for m in re.finditer(r'\{"__typename":"eventType"', s):
        try: o, _ = dec.raw_decode(s[m.start():])
        except ValueError: continue
        if o.get("id") and o.get("startDateTime") and o.get("title"): out[o["id"]] = o
    return list(out.values())


CACHE = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "paradiso_cache.json")
MAX_NEW = 80        # pages per run; the cache fills up over a few runs
BUDGET = 240        # seconds per run for the sitemap pages, so the refresh stays inside its time limit


def _get(url):
    r = subprocess.run(["curl", "-sS", "-L", "-m", "30", "-A", UA, "-w", "\n%{http_code}", url], capture_output=True, text=True)
    body, _, code = r.stdout.rpartition("\n")
    return body if code.strip() == "200" else None


def _ld(html):
    m = re.search(r'<script type="application/ld\+json">(.*?)</script>', html or "", re.S)
    try: d = json.loads(m.group(1)) if m else None
    except ValueError: return None
    return d if isinstance(d, dict) and d.get("@type") == "Event" else None


def fetch_sitemap(skip_ids, today):
    """Read event pages listed in Paradiso's sitemap that the list page does not show. Returns how many were read."""
    try: cache = json.load(open(CACHE))
    except Exception: cache = {}
    cache = {k: v for k, v in cache.items() if (v.get("d") or "9999") >= today.isoformat()}
    idx = _get(BASE + "/sitemap.xml") or ""
    since = (today - datetime.timedelta(days=200)).isoformat()
    todo = []
    floor = (min(int(i) for i in skip_ids if str(i).isdigit()) - 60000) if skip_ids else 2800000   # older ids are past events
    for sm in re.findall(r"<loc>(https://www\.paradiso\.nl/sitemap/event_\d+\.xml)</loc>", idx):
        body = _get(sm) or ""
        items = re.findall(r'<url>.*?href="(https://www\.paradiso\.nl/en/program/[^"]+/(\d+))" hreflang="en".*?</url>', body, re.S)
        mods = re.findall(r"<lastmod>([^<]+)</lastmod>", body)
        if not mods or max(mods) < since or not items or max(int(i) for _, i in items) < floor: break   # files run from newest to oldest
        soon = (today + datetime.timedelta(days=10)).isoformat()
        for url, eid in items:
            if eid in skip_ids or int(eid) < floor: continue
            c = cache.get(eid)
            if c is None or (c.get("d", "") <= soon and c.get("chk") != today.isoformat()): todo.append((url, eid))
        time.sleep(1)
    n = 0; t0 = time.time()
    for url, eid in todo[:MAX_NEW]:
        if time.time() - t0 > BUDGET: break
        html = _get(url); time.sleep(1)
        ld = _ld(html)
        if not ld or not ld.get("startDate"):
            cache[eid] = {"d": "0000", "chk": today.isoformat()}; continue    # archive or non-event page: forget next run
        st = ld["startDate"]; en = ld.get("endDate") or ""
        price, room = _detail(html)
        offer = ld.get("offers") or {}
        cache[eid] = {"t": unescape(ld.get("name") or ""), "st": st, "en": en, "d": st[:10], "u": url,
                      "loc": ((ld.get("location") or {}).get("name") or "Paradiso"), "room": room, "p": price,
                      "so": 1 if "SoldOut" in (offer.get("availability") or "") else 0,
                      "status": (ld.get("eventStatus") or "").rsplit("/", 1)[-1], "chk": today.isoformat()}
        n += 1
    json.dump(cache, open(CACHE, "w"), indent=0, sort_keys=True, ensure_ascii=False)
    return n


def from_cache(skip_ids, today):
    try: cache = json.load(open(CACHE))
    except Exception: return []
    out = []
    for eid, c in cache.items():
        if eid in skip_ids or not c.get("st") or c["d"] < today.isoformat(): continue
        if c.get("status") in ("EventCancelled", "EventPostponed"): continue
        try: st = datetime.datetime.fromisoformat(c["st"])
        except ValueError: continue
        title = re.sub(r"\s+", " ", c["t"]).strip()
        e = {"t": title, "d": st.date().isoformat(), "h": st.strftime("%H:%M"), "v": c.get("loc") or "Paradiso", "u": c["u"],
             "c": "club" if CLUB.search(title) else "music", "s": "paradiso"}
        if e["v"] == "Paradiso" and c.get("room"): e["v"] = "Paradiso · " + c["room"]
        try:
            en = datetime.datetime.fromisoformat(c["en"]) if c.get("en") else None
            if en and en > st and en - st < datetime.timedelta(hours=14): e["eh"] = en.strftime("%H:%M")
        except ValueError: pass
        if c.get("p"): e["p"] = c["p"]
        if c.get("so"): e["so"] = 1
        out.append(e)
    return out


def fetch(dirpath):
    os.makedirs(os.path.join(dirpath, "detail"), exist_ok=True)
    path = os.path.join(dirpath, "list.html")
    if _curl(LIST, path) != "200": raise RuntimeError("paradiso program not reachable")
    evs = _events(open(path, errors="ignore").read())
    if not evs: raise RuntimeError("paradiso: no events in page (layout change?)")
    for o in evs:
        _curl(BASE + "/en/" + o["uri"], os.path.join(dirpath, "detail", o["id"] + ".html"))
        time.sleep(1)
    try: fetch_sitemap({o["id"] for o in evs}, datetime.date.today())
    except Exception as ex: print(f"  paradiso sitemap skipped ({ex})")
    return len(evs)


def _detail(html):
    x = re.sub(r"<(script|style)[^>]*>.*?</\1>", "", html, flags=re.S)
    x = re.sub(r"\s+", " ", unescape(re.sub(r"<[^>]+>", " ", x)))
    price = None
    m = re.search(r"Ticket\s*€\s*(\d+(?:[.,]\d+)?)", x)
    if m:
        price = clean_price(m.group(1))
        if price and re.search(r"Excluding € ?[\d,]+ monthly membership", x): price += " + membership"
    elif re.search(r"\bFree\b(?! service)", x[:3000]) and "Ticket" in x[:3000]:
        price = "Free"
    room = None
    m = re.search(r"In Paradiso - ([A-Z][\w ]+?) (?:Doors|Start)", x)
    if m: room = m.group(1).strip()
    return price, room


def parse_pages(list_html, details, today):
    out = []
    for o in _events(list_html):
        try: st = datetime.datetime.fromisoformat(o["startDateTime"])
        except ValueError: continue
        if st.date() < today or o.get("eventStatus") in ("canceled", "cancelled", "postponed"): continue
        loc = (o.get("location") or {}).get("title") or "Paradiso"
        title = re.sub(r"\s+", " ", o["title"]).strip()
        sub = o.get("subtitle") or ""
        e = {"t": title, "d": st.date().isoformat(), "h": st.strftime("%H:%M"),
             "v": loc,
             "u": BASE + "/en/" + o["uri"], "c": "club" if CLUB.search(sub + " " + title) else "music", "s": "paradiso"}
        price, room = _detail(details[o["id"]]) if o["id"] in details else (None, None)
        if e["v"] == "Paradiso" and room: e["v"] = "Paradiso · " + room
        if o.get("soldOut") == "yes": e["so"] = 1
        if price: e["p"] = price
        sub = re.sub(r"\s*/\s*[^/]+$", "", sub) if "/" in sub else sub
        if sub: e["b"] = sub[:220]
        out.append(e)
    out += from_cache({o["id"] for o in _events(list_html)}, today)     # later dates, from the sitemap pages
    return out


def load(dirpath):
    lp = os.path.join(dirpath, "list.html")
    lh = open(lp, errors="ignore").read() if os.path.exists(lp) else ""
    dd = os.path.join(dirpath, "detail")
    det = {f[:-5]: open(os.path.join(dd, f), errors="ignore").read() for f in os.listdir(dd) if f.endswith(".html")} if os.path.isdir(dd) else {}
    return lh, det
