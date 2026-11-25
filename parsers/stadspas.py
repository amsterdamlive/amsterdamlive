"""Stadspas Amsterdam deals (stadspas.amsterdam.nl/acties): the city's pass for residents on a low income.

Each deal page names the provider ("Aanbieder: Muziekgebouw aan 't IJ"), what the pass holder pays ("Voor € 2,50" or
"Gratis"), the regular price ("Van €40,00") and how long the deal runs ("geldig van 01-11-2026 t/m 31-01-2027").
build.py matches deals to events at the same venue within those dates and stores the Stadspas price in the event's
discount prices, plus a link to the deal so people can check the conditions (often once a month, book at the box office).
"""
import datetime, json, os, re, subprocess, time
from html import unescape

BASE = "https://stadspas.amsterdam.nl"
UA = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/128.0 Safari/537.36"


def _get(url):
    r = subprocess.run(["curl", "-sS", "-L", "-m", "30", "-A", UA, "-w", "\n%{http_code}", url], capture_output=True, text=True)
    body, _, code = r.stdout.rpartition("\n")
    return body if code.strip() == "200" else None


def _txt(s):
    s = re.sub(r"<(script|style)[^>]*>.*?</\1>", " ", s or "", flags=re.S)
    return re.sub(r"\s+", " ", unescape(re.sub(r"<[^>]+>", " ", s))).strip()


def fetch(dirpath):
    os.makedirs(dirpath, exist_ok=True)
    lst = _get(BASE + "/acties")
    if not lst: raise RuntimeError("stadspas acties not reachable")
    links = sorted(set(re.findall(r'href="(/aanbod/[a-z0-9-]+-\d+)"', lst)))
    pages = {}
    for l in links:
        h = _get(BASE + l)
        if h: pages[l] = _txt(h)
        time.sleep(1)
    json.dump(pages, open(os.path.join(dirpath, "deals.json"), "w"), ensure_ascii=False)
    return len(pages)


def _date(s):
    try: return datetime.datetime.strptime(s, "%d-%m-%Y").date()
    except ValueError: return None


def parse(pages):
    out = []
    for path, x in pages.items():
        m = re.search(r"Aanbieder:\s*(.+?)\s{1,2}(\S.+?)\s+(?:Trakteer|Bij |In |Kom |Ga |Neem |Ontdek |Beleef |Doe |Volg |Zing |Speel )", x)
        prov = re.search(r"Aanbieder:\s*(.+?)\s+(?=[A-Z][a-z]+ [a-z])", x)
        if not prov: continue
        provider = prov.group(1).strip()
        title = x[prov.end():prov.end() + 120].split("  ")[0]
        price = None
        pm = re.search(r"Voor\s*€\s*(\d+(?:,\d{2})?)", x)
        if pm: price = "€" + pm.group(1).replace(",00", "")
        elif re.search(r"Kosten voor pashouders[^.]{0,80}?\bGratis\b", x): price = "Free"
        v = re.search(r"geldig van (\d{2}-\d{2}-\d{4}) t/m (\d{2}-\d{2}-\d{4})", x)
        start, end = (_date(v.group(1)), _date(v.group(2))) if v else (None, None)
        out.append({"provider": provider, "url": BASE + path, "p": price, "from": start.isoformat() if start else None,
                    "to": end.isoformat() if end else None})
    return out


def load(dirpath):
    p = os.path.join(dirpath, "deals.json")
    return parse(json.load(open(p))) if os.path.exists(p) else []


GENERIC = {"amsterdam", "diverse locaties", "online", "centrum"}


def _norm(s):
    return re.sub(r"[^a-z0-9]+", " ", (s or "").lower()).strip()


def apply(events, deals):
    """Add the Stadspas price to events at a deal's venue within its dates. Returns how many events got one."""
    n = 0
    for d in deals:
        if not d["p"] or not d["to"]: continue
        prov = _norm(d["provider"])
        if len(prov) < 4: continue
        for e in events:
            v = _norm((e.get("v") or "").split(" · ")[0])
            if not v or v in GENERIC or not (v == prov or prov.startswith(v + " ") or v.startswith(prov + " ")): continue
            if e["d"] > d["to"] or (d["from"] and (e.get("ed") or e["d"]) < d["from"]): continue
            pd = e.setdefault("pd", {})
            if "stadspas" not in pd:
                pd["stadspas"] = d["p"]; e["spu"] = d["url"]; n += 1
    return n
