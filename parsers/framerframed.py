"""Framer Framed (framerframed.nl/en/agenda): contemporary art, talks, book launches and workshops in Oost and Noord.
One server-rendered page with exhibitions (date ranges: "30 Oct – 17 Jan 2027") and agenda items ("25 Nov 2026
19:30 - 21:30"). Exhibitions go to the Exhibitions tab with their run; single days go to the Agenda."""
import datetime, re
try:
    from _listpage import txt, fetch_to, NL_MON, year_for
except ImportError:
    from parsers._listpage import txt, fetch_to, NL_MON, year_for

LIST = "https://framerframed.nl/en/agenda/"
DAY = re.compile(r"^(\d{1,2})\s+([A-Za-z]{3})\w*\s+(\d{4})(?:\s+(\d{1,2}:\d{2})(?:\s*-\s*(\d{1,2}:\d{2}))?)?$")
RANGE = re.compile(r"^(\d{1,2})\s+([A-Za-z]{3})\w*(?:\s+(\d{4}))?\s*[–-]\s*(\d{1,2})\s+([A-Za-z]{3})\w*\s+(\d{4})$")


def fetch(dirpath):
    return len(parse(fetch_to(dirpath, LIST), datetime.date.today()))


def load(dirpath):
    from os.path import join, exists
    p = join(dirpath, "list.html")
    return (open(p, errors="ignore").read() if exists(p) else ""), {}


def _d(day, mon, year):
    try: return datetime.date(int(year), NL_MON[mon.lower()[:3]], int(day))
    except (KeyError, ValueError): return None


def _cat(t):
    t = t.lower()
    if re.search(r"workshop|unlearning|reading group|leesgroep", t): return "class"
    if re.search(r"screening|film", t): return "film"
    if re.search(r"concert|performance|music", t): return "live"
    return "talk"


def parse(html, today):
    out, seen = [], set()
    for blk in re.split(r'<a class="events-event', html)[1:]:
        href = re.search(r'href="([^"]+)"', blk)
        tm = re.search(r'<time class="events-event-text-date">(.*?)</time>', blk, re.S)
        h4 = re.search(r"<h4>(.*?)</h4>", blk, re.S)
        if not (href and tm and h4): continue
        when, title = txt(tm.group(1)), txt(h4.group(1))
        sub = re.search(r"<h6>(.*?)</h6>", blk, re.S); sub = txt(sub.group(1)) if sub else ""
        e = {"t": title, "v": "Framer Framed", "u": href.group(1), "s": "framerframed"}
        if "noord" in title.lower(): e["v"] = "Framer Framed Noord"
        m = DAY.match(when); r = RANGE.match(when)
        if m:
            d = _d(m.group(1), m.group(2), m.group(3))
            if not d or d < today: continue
            e.update({"d": d.isoformat(), "c": _cat(title + " " + sub)})
            if m.group(4): e["h"] = m.group(4).zfill(5)
            if m.group(5): e["eh"] = m.group(5).zfill(5)
        elif r:
            end = _d(r.group(4), r.group(5), r.group(6)); start = _d(r.group(1), r.group(2), r.group(3) or r.group(6))
            if start and end and start > end: start = start.replace(year=start.year - 1)
            if not (start and end) or end < today: continue
            e.update({"d": start.isoformat(), "ed": end.isoformat(), "c": "exhibition"})
            e["t"] = re.sub(r"^(Exhibition|Presentation)( Framer Framed Noord)?:\s*", "", title)
            if "/exposities/" in e["u"]: e["p"] = "Free"   # every exhibition page: "Free entry, pay what you can"
        else:
            continue
        if sub: e["b"] = sub[:220]
        k = (e["t"], e["d"])
        if k in seen: continue
        seen.add(k); out.append(e)
    return out


def parse_pages(html, details, today):
    return parse(html, today)
