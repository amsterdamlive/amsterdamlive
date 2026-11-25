"""Zaal 100 (zaal100.nl/programma): volunteer-run stage in De Baarsjes for improvised music, jazz, poetry and vegan
community dinners. One server-rendered page; each article.agenda-item has day, date (dd mm), time, price, a line above
the title, the title and a line below it."""
import datetime, re
try:
    from _listpage import txt, fetch_to, load, year_for
    from _price import clean as clean_price
except ImportError:
    from parsers._listpage import txt, fetch_to, load, year_for
    from parsers._price import clean as clean_price

LIST = "https://www.zaal100.nl/programma/"


def fetch(dirpath):
    return len(parse(fetch_to(dirpath, LIST), datetime.date.today()))


def _cat(s):
    s = s.lower()
    if re.search(r"restaurant|dinner|eten|koken|food", s): return "food"
    if re.search(r"stand-?up|comedy", s): return "comedy"
    if re.search(r"po[eë]zie|poetry|open mic", s): return "talk"
    if re.search(r"workshop|meedoen|cursus", s): return "class"
    return "live"


def parse(html, today):
    out, seen = [], set()
    for art in re.findall(r'<article class="agenda-item">(.*?)</article>', html, re.S):
        a = re.search(r'<a href="([^"]+)"', art)
        dd = re.search(r'class="datum">(\d{1,2})</span><span class="maand">(\d{1,2})<', art)
        title = re.search(r'class="titel">(.*?)</h2>', art, re.S)
        if not (a and dd and title): continue
        d = year_for(today, int(dd.group(2)), int(dd.group(1)))
        if not d or d < today: continue
        t = txt(title.group(1))
        pre = re.search(r'class="voor-titel">(.*?)</h4>', art, re.S); post = re.search(r'class="na-titel">(.*?)</h5>', art, re.S)
        pre, post = txt(pre.group(1)) if pre else "", txt(post.group(1)) if post else ""
        if re.search(r"afgelast|geannuleerd|moest afzeggen", t + " " + pre + " " + post, re.I): continue
        e = {"t": t, "d": d.isoformat(), "v": "Zaal 100", "u": a.group(1), "c": _cat(" ".join([t, pre, post])), "s": "zaal100"}
        tm = re.search(r'class="tijd[^"]*">(\d{1,2}[:.]\d{2})', art)
        if tm: e["h"] = tm.group(1).replace(".", ":").zfill(5)
        pr = re.search(r'class="prijs">(.*?)</div>', art, re.S)
        if pr:
            p = txt(pr.group(1))
            if re.search(r"gratis|free", p, re.I): e["p"] = "Free"
            elif re.search(r"sliding|pay what|donati", p, re.I):
                m = re.search(r"(\d+)\s*-\s*(\d+)", p); e["p"] = f"€{m.group(1)}–{m.group(2)}, pay what you can" if m else "Pay what you can"
            else:
                m = re.search(r"(\d+(?:[.,]\d{1,2})?)", p)
                if m: e["p"] = clean_price(m.group(1))
        b = " · ".join(x for x in (pre, post) if x)
        if b: e["b"] = b[:220]
        k = (e["t"], e["d"], e.get("h"))
        if k in seen: continue
        seen.add(k); out.append(e)
    return out


def parse_pages(html, details, today):
    return parse(html, today)
