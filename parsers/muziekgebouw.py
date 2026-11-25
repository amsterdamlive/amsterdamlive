"""Muziekgebouw aan 't IJ (muziekgebouw.nl/agenda): contemporary, classical, jazz and world music, plus family
concerts. Server-rendered list (li.eventCard), 20 per page (?p54_page=N). Each card has title, subtitle, date
("do 26 nov 2026"), time, hall and a price table with ticket types (Normaal, CJP, Stadspas, Kind...). The Normaal
price is the price; CJP, Stadspas and student/young tiers go into the discount prices (pd)."""
import datetime, json, os, re, subprocess, tempfile, time
from bs4 import BeautifulSoup

try:
    from _price import clean as clean_price
    from _listpage import NL_MON
except ImportError:
    from parsers._price import clean as clean_price
    from parsers._listpage import NL_MON

BASE = "https://www.muziekgebouw.nl"
UA = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/128.0 Safari/537.36"
MAX_PAGES = 8
DATE = re.compile(r"(\d{1,2})\s+([a-z]{3})\w*\s+(\d{4})", re.I)


def _get(url, jar):
    r = subprocess.run(["curl", "-sS", "-L", "-m", "45", "-A", UA, "-c", jar, "-b", jar, "-w", "\n%{http_code}", url],
                       capture_output=True, text=True)
    body, _, code = r.stdout.rpartition("\n")
    return body if code.strip() == "200" else None


def fetch(dirpath):
    os.makedirs(dirpath, exist_ok=True)
    jar = tempfile.mktemp(suffix=".cookies")
    pages, seen = [], set()
    try:
        for n in range(1, MAX_PAGES + 1):
            h = _get(BASE + "/agenda" + ("" if n == 1 else f"?p54_page={n}"), jar)
            if not h: break
            ids = set(re.findall(r'data-entry-id="(\d+)"', h))
            if not ids - seen: break
            seen |= ids; pages.append(h)
            time.sleep(2)
    finally:
        if os.path.exists(jar): os.remove(jar)
    if not pages: raise RuntimeError("muziekgebouw agenda not reachable")
    json.dump(pages, open(os.path.join(dirpath, "pages.json"), "w"))
    return len(seen)


def load(dirpath):
    p = os.path.join(dirpath, "pages.json")
    return (json.load(open(p)) if os.path.exists(p) else []), {}


def _cat(t):
    t = t.lower()
    if re.search(r"maanden|jaar\)|\(\d+\+\)|kinder|familie|frisse oren", t): return "community"
    if re.search(r"jazz|world|wereld|elektron|pop", t): return "live"
    return "classical"


def parse_pages(pages, details, today):
    out, seen = [], set()
    for html in pages:
        for c in BeautifulSoup(html, "html.parser").select("li.eventCard"):
            t = c.select_one("h3.title"); st = c.select_one(".top-date .start"); tm = c.select_one(".top-date .time")
            a = c.select_one("a.desc[href]")
            if not (t and st and a): continue
            m = DATE.search(st.get_text(" ", strip=True))
            if not m or m.group(2).lower()[:3] not in NL_MON: continue
            try: d = datetime.date(int(m.group(3)), NL_MON[m.group(2).lower()[:3]], int(m.group(1)))
            except ValueError: continue
            if d < today: continue
            title = re.sub(r"\s+", " ", t.get_text(" ", strip=True))
            sub = c.select_one(".subtitle"); sub = sub.get_text(" ", strip=True) if sub else ""
            h = re.search(r"\d{1,2}[:.]\d{2}", tm.get_text(" ", strip=True)) if tm else None
            labels = " ".join(l.get_text(" ", strip=True) for l in c.select(".label")).lower()
            if re.search(r"geannuleerd|afgelast|verplaatst", labels): continue
            hall = c.select_one(".venue"); hall = hall.get_text(" ", strip=True) if hall else ""
            e = {"t": title, "d": d.isoformat(), "v": "Muziekgebouw aan 't IJ" + (f" · {hall}" if hall else ""),
                 "u": BASE + a["href"], "c": _cat(title + " " + sub), "s": "muziekgebouw"}
            if h: e["h"] = h.group(0).replace(".", ":").zfill(5)
            tiers = {}
            for r in c.select("tr"):
                k, v = r.select_one(".pricetype"), r.select_one("td.price")
                if k and v:
                    num = re.search(r"\d+(?:,\d{2})?", v.get_text(" ", strip=True))
                    if num: tiers[k.get_text(" ", strip=True)] = num.group(0)
            reg = tiers.get("Normaal") or next((v for k, v in tiers.items() if not re.search(r"cjp|stadspas|kind|baby|student|early|jong|65", k, re.I)), None)
            if reg: e["p"] = clean_price(reg)
            pd = {}
            for k, v in tiers.items():
                for key, rx in (("cjp", r"\bcjp\b"), ("stadspas", r"stadspas"), ("student", r"student|13-30|early bird")):
                    if re.search(rx, k, re.I) and key not in pd: pd[key] = clean_price(v)
            if pd: e["pd"] = pd
            if "uitverkocht" in labels: e["so"] = 1
            b = ". ".join(x for x in [sub, (c.select_one(".tagline").get_text(" ", strip=True) if c.select_one(".tagline") else "")] if x)
            if b: e["b"] = b[:220]
            k = (title, e["d"], e.get("h"))
            if k in seen: continue
            seen.add(k); out.append(e)
    return out
