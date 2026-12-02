"""Pluk de Liefde (plukdeliefde.nl/agenda): the Dutch community for polyamory and ethical non-monogamy. Its agenda lists
borrels, talks, dinners, workshops and parties across the country, its own and other organisers'; we keep the
Amsterdam ones.

The agenda page lists every activity with place, date and time. For the Amsterdam ones the event's own page is read
once (one per second) for the venue and the language ("De voertaal ... is Engels").
"""
import datetime, html as H, json, os, re, subprocess, time

BASE = "https://www.plukdeliefde.nl"
LIST = BASE + "/agenda/"
UA = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/128.0 Safari/537.36"
NL = set("de het een en van voor met over wat hoe jouw je jij niet ook maar naar bij zijn wordt worden deze dit die onze we wij elkaars elkaar al sinds aan iedereen is welkom kom".split())
NL_MONTHS = {m: i for i, m in enumerate(["januari", "februari", "maart", "april", "mei", "juni", "juli", "augustus",
                                          "september", "oktober", "november", "december"], 1)}


def _curl(url, out):
    r = subprocess.run(["curl", "-sS", "-L", "-m", "45", "-A", UA, "-o", out, "-w", "%{http_code}", url], capture_output=True, text=True)
    return r.stdout.strip()


def _text(s):
    return re.sub(r"\s+", " ", H.unescape(re.sub(r"<[^>]+>", " ", s or ""))).strip()


def _items(page):
    """(url, title, place, date text, time text, summary, categories) per agenda entry."""
    out = []
    for it in re.split(r'<div class=" pt-cv-content-item', page)[1:]:
        f = lambda k: _text((re.search(r'pt-cv-ctf-%s"><div class="pt-cv-ctf-value">(.*?)</div>' % k, it, re.S) or [None, ""])[1])
        t = re.search(r'class="pt-cv-title"><a href="([^"]+)"[^>]*>(.*?)</a>', it, re.S)
        if not t: continue
        summ = re.search(r'class="pt-cv-content">(.*?)</div>', it, re.S)
        cats = re.findall(r"cvp-term-category-([a-z0-9-]+)", it[:400])
        out.append((t.group(1), _text(t.group(2)), f("plaats"), f("datum"), f("tijd"), _text(summ.group(1) if summ else ""), cats))
    return out


def fetch(dirpath):
    """The agenda page plus the page of each Amsterdam entry. Returns the number of Amsterdam entries."""
    os.makedirs(os.path.join(dirpath, "detail"), exist_ok=True)
    lp = os.path.join(dirpath, "list.html")
    code = _curl(LIST, lp)
    if code != "200": raise RuntimeError(f"agenda HTTP {code}")
    items = [i for i in _items(open(lp, errors="ignore").read()) if "amsterdam" in i[2].lower()]
    for url, *_ in items:
        slug = url.rstrip("/").rsplit("/", 1)[-1]
        _curl(url, os.path.join(dirpath, "detail", slug + ".html")); time.sleep(1)
    return len(items)


def load(dirpath):
    lp = os.path.join(dirpath, "list.html")
    if not os.path.exists(lp): return "", {}
    det = {}
    dd = os.path.join(dirpath, "detail")
    for f in os.listdir(dd) if os.path.isdir(dd) else []:
        det[f[:-5]] = open(os.path.join(dd, f), errors="ignore").read()
    return open(lp, errors="ignore").read(), det


def _cat(title, summary, cats):
    s = (title + " " + summary + " " + " ".join(cats)).lower()
    if re.search(r"workshop|training|cursus", s): return "workshop"
    if re.search(r"samen-eten|diner|dinner|potluck|eten\b", s): return "food"
    if re.search(r"\bfeest\b|party|dansen|\bdance\b", s): return "club"
    if re.search(r"stories|lezing|talk|gesprek|presentatie|professioneel-event", s): return "talk"
    return "community"


def parse_pages(page, details, today):
    out = []
    for url, title, place, dtext, ttext, summ, cats in _items(page):
        if "amsterdam" not in place.lower(): continue
        m = re.match(r"(\d{1,2}) ([a-z]+) (\d{4})", dtext.lower())
        if not m or m.group(2) not in NL_MONTHS: continue
        d = datetime.date(int(m.group(3)), NL_MONTHS[m.group(2)], int(m.group(1)))
        if d < today: continue
        e = {"t": title, "d": d.isoformat(), "v": "Location after sign-up", "u": url, "c": _cat(title, summ, cats), "s": "plukdeliefde"}
        tm = re.findall(r"(\d{1,2})[:.](\d{2})", ttext)
        if tm: e["h"] = "%02d:%s" % (int(tm[0][0]), tm[0][1])
        if len(tm) > 1: e["eh"] = "%02d:%s" % (int(tm[1][0]), tm[1][1])
        body = _text(re.sub(r"<(script|style)[^>]*>.*?</\1>", "", details.get(url.rstrip("/").rsplit("/", 1)[-1], ""), flags=re.S))
        loc = re.search(r"Locatie\s+(.*?)\s+(?:Organi[sz]ed by|Voor wie|Door wie|Wat gaat|Kosten|Aanmelden|Prijs|Wanneer)", body)
        if loc and not re.search(r"registratie|aanmelding|sign.?up|registration|bekend|na inschrijving", loc.group(1), re.I):
            parts = [p.strip() for p in loc.group(1).split(",")]
            e["v"] = parts[0][:60]
            if len(parts) > 1: e["addr"] = ", ".join(p for p in parts[1:] if p.lower() not in ("nederland", "netherlands"))
        english = (re.search(r"voertaal[^.]{0,40}engels|primary language[^.]{0,30}english", body, re.I)
                   or re.search(r"international|\bin english\b|\(en\)", title + " " + summ, re.I))
        words = re.findall(r"[a-zà-ÿ]+", summ.lower())
        dutch = words and sum(w in NL for w in words) / len(words) > 0.12
        if dutch and not english: e["nl"] = 1
        if summ: e["b"] = summ[:220]
        out.append(e)
    return out
