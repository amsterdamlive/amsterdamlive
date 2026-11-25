"""Perdu (perdu.nl/agenda): poetry readings, book launches, music and guest programmes on the Kloveniersburgwal.
One server-rendered page; each div.event has a meta line ("28 nov om 19:45 | Doors open: 19.15 | kaarten: € 15,00"),
a title and a short text. Programmes marked Nederlandstalig carry nl=1."""
import datetime, re
try:
    from _listpage import txt, fetch_to, NL_MON, year_for
    from _price import clean as clean_price
except ImportError:
    from parsers._listpage import txt, fetch_to, NL_MON, year_for
    from parsers._price import clean as clean_price

LIST = "https://www.perdu.nl/agenda/"


def fetch(dirpath):
    return len(parse(fetch_to(dirpath, LIST), datetime.date.today()))


def load(dirpath):
    from os.path import join, exists
    p = join(dirpath, "list.html")
    return (open(p, errors="ignore").read() if exists(p) else ""), {}


def parse(html, today):
    out, seen = [], set()
    for blk in html.split('<div class="event"')[1:]:
        meta = re.search(r'class="event__meta">(.*?)</div>', blk, re.S)
        title = re.search(r'class="event__title">(.*?)</h3>', blk, re.S)
        if not (meta and title): continue
        m = txt(meta.group(1))
        dm = re.search(r"(\d{1,2})\s+([a-z]{3})\w*\s+(?:om|at)\s+(\d{1,2})[:.](\d{2})", m, re.I)
        if not dm or dm.group(2).lower() not in NL_MON: continue
        d = year_for(today, NL_MON[dm.group(2).lower()], int(dm.group(1)))
        if not d or d < today: continue
        t = txt(title.group(1))
        desc = re.search(r'class="event__desc">(.*?)</div>', blk, re.S)
        desc = txt(desc.group(1)) if desc else ""
        if re.search(r"geannuleerd|afgelast|cancel+ed", t + " " + m, re.I): continue
        link = re.search(r'href="(https://perdu\.nl/agenda/[^"]+)"', blk)
        types = re.search(r'data-event-types="([^"]*)"', '<div class="event"' + blk[:400])
        types = (types.group(1) if types else "").lower()
        so = bool(re.search(r"uitverkocht|sold out", t + " " + desc, re.I))
        t = re.sub(r"\s*\*{0,2}(uitverkocht|sold out)\*{0,2}\s*", " ", t, flags=re.I).strip()
        c = "live" if "muziek" in types else ("talk" if re.search(r"lezing|boekpresentatie|po[eë]zie", types + " " + t, re.I) else "talk")
        if re.search(r"comedy|theatre|theater|spettacolo|voorstelling", t + " " + desc, re.I): c = "stage"
        e = {"t": t, "d": d.isoformat(), "h": f"{int(dm.group(3)):02d}:{dm.group(4)}", "v": "Perdu",
             "u": link.group(1) if link else LIST, "c": c, "s": "perdu"}
        pm = re.search(r"€\s*(\d+(?:[.,]\d{1,2})?)", m)
        if pm: e["p"] = clean_price(pm.group(1))
        elif re.search(r"gratis|free entry|vrije toegang", m, re.I): e["p"] = "Free"
        if so: e["so"] = 1
        if "nederlandstalig" in types: e["nl"] = 1
        if desc: e["b"] = desc[:220]
        k = (t, e["d"], e["h"])
        if k in seen: continue
        seen.add(k); out.append(e)
    return out


def parse_pages(html, details, today):
    return parse(html, today)
