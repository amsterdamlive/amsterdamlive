"""KNIT (knit.amsterdam/events): a community-led, sex-positive club night series in Amsterdam (house to techno), mostly
invite-only, plus open collaborations with other collectives.

The events page lists upcoming nights above a "Past events" line; each night's own page has its details as schema.org
Event data (start, end, place, ticket link), read once per refresh. Locations are often secret until the night.
"""
import datetime, json, os, re, subprocess, time

BASE = "https://knit.amsterdam"
LIST = BASE + "/events"
UA = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/128.0 Safari/537.36"


def _curl(url, out):
    r = subprocess.run(["curl", "-sS", "-L", "-m", "45", "-A", UA, "-o", out, "-w", "%{http_code}", url], capture_output=True, text=True)
    return r.stdout.strip()


def _upcoming(page):
    """Links of the nights listed above the "Past events" line."""
    cut = page.find("Past events")
    head = page[:cut] if cut > 0 else page
    return list(dict.fromkeys(re.findall(r'href="(/events/[a-z0-9-]+)"', head)))


def fetch(dirpath):
    os.makedirs(dirpath, exist_ok=True)
    lp = os.path.join(dirpath, "list.html")
    code = _curl(LIST, lp)
    if code != "200": raise RuntimeError(f"events page HTTP {code}")
    links = _upcoming(open(lp, errors="ignore").read())
    for href in links:
        _curl(BASE + href, os.path.join(dirpath, href.rsplit("/", 1)[1] + ".html")); time.sleep(1)
    return len(links)


def load(dirpath):
    lp = os.path.join(dirpath, "list.html")
    if not os.path.exists(lp): return "", {}
    det = {f[:-5]: open(os.path.join(dirpath, f), errors="ignore").read() for f in os.listdir(dirpath) if f.endswith(".html") and f != "list.html"}
    return open(lp, errors="ignore").read(), det


def parse_pages(page, details, today):
    out = []
    for href in _upcoming(page):
        html = details.get(href.rsplit("/", 1)[1], "")
        ev = None
        for blob in re.findall(r'<script[^>]*ld\+json[^>]*>(.*?)</script>', html, re.S):
            try: j = json.loads(blob)
            except ValueError: continue
            if isinstance(j, dict) and j.get("@type") == "Event": ev = j; break
        if not ev or not ev.get("startDate"): continue
        try: st = datetime.datetime.fromisoformat(ev["startDate"])
        except ValueError: continue
        if st.date() < today: continue
        name = re.sub(r"^KNIT\s*[—–-]\s*", "", ev.get("name") or "").strip() or "KNIT"
        place = (ev.get("location") or {}).get("name") or ""
        secret = not place or re.search(r"secret|tba|tbd", place, re.I)
        e = {"t": name if name.upper().startswith("KNIT") else "KNIT: " + name, "d": st.date().isoformat(), "h": st.strftime("%H:%M"),
             "v": "Secret location (KNIT)" if secret else place, "u": BASE + href, "c": "club", "s": "knit"}
        try:
            en = datetime.datetime.fromisoformat(ev.get("endDate") or "")
            if en > st: e["eh"] = en.strftime("%H:%M")
        except ValueError: pass
        if ev.get("description"): e["b"] = ev["description"][:220]
        out.append(e)
    return out
