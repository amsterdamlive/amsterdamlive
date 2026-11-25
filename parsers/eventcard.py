"""Theatres on the same ticketing website platform as Muziekgebouw and Bijlmer Parktheater: a server-rendered
agenda of li.eventCard items, 20 per page (?p54_page=N), with date, time, hall and a price table per show
(Normaal / Regulier, CJP, Stadspas, student...). The sites need a cookie jar (they redirect without one).
Add a theatre to SITES to read it."""
import datetime, json, os, re, subprocess, tempfile, time
from bs4 import BeautifulSoup

try:
    from _price import clean as clean_price
    from _listpage import NL_MON, year_for
except ImportError:
    from parsers._price import clean as clean_price
    from parsers._listpage import NL_MON, year_for

UA = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/128.0 Safari/537.36"
SITES = {
    "bellevue": {"base": "https://www.theaterbellevue.nl", "path": "/agenda", "v": "Theater Bellevue", "c": "stage", "nl": True},
    "kleinekomedie": {"base": "https://www.dekleinekomedie.nl", "path": "/agenda", "v": "De Kleine Komedie", "c": "comedy", "nl": True},
}
MAX_PAGES = 8
DATE = re.compile(r"(\d{1,2})\s+([a-z]{3})\w*\s+(\d{4})", re.I)
DAYMON = re.compile(r"(\d{1,2})\s+([a-z]{3})\w*", re.I)
DISC = (("cjp", r"\bcjp\b"), ("stadspas", r"stadspas"), ("student", r"student|13-30|early bird|jongeren|t/m 2\d"))


def _get(url, jar):
    r = subprocess.run(["curl", "-sS", "-L", "--max-redirs", "6", "-m", "45", "-A", UA, "-c", jar, "-b", jar,
                        "-w", "\n%{http_code}", url], capture_output=True, text=True)
    body, _, code = r.stdout.rpartition("\n")
    return body if code.strip() == "200" else None


def fetch(dirpath, keys=None):
    os.makedirs(dirpath, exist_ok=True)
    total = 0
    for k, cfg in SITES.items():
        if keys and k not in keys: continue
        jar = tempfile.mktemp(suffix=".cookies")
        pages, seen = [], set()
        try:
            for n in range(1, MAX_PAGES + 1):
                h = _get(cfg["base"] + cfg["path"] + ("" if n == 1 else f"?p54_page={n}"), jar)
                if not h: break
                ids = set(re.findall(r'data-entry-id="(\d+)"', h)) or set(re.findall(r'href="(/[^"]+)" tabindex', h))
                if not ids - seen: break
                seen |= ids; pages.append(h)
                time.sleep(2)
        finally:
            if os.path.exists(jar): os.remove(jar)
        if pages:
            json.dump(pages, open(os.path.join(dirpath, f"{k}.json"), "w"))
            total += len(seen)
    if not total: raise RuntimeError("no theatre agenda reachable")
    return total


def load(dirpath):
    out = {}
    for k in SITES:
        p = os.path.join(dirpath, f"{k}.json")
        if os.path.exists(p): out[k] = json.load(open(p))
    return out


def parse_site(k, pages, today):
    cfg = SITES[k]; out, seen = [], set()
    for html in pages:
        for c in BeautifulSoup(html, "html.parser").select("li.eventCard"):
            t = c.select_one(".title"); a = c.select_one("a.desc[href]")
            st = c.select_one(".start") or c.select_one("[data-event-start]")
            if not (t and a): continue
            raw = c.select_one("[data-event-start]")
            d = h = None
            if raw and re.match(r"\d{4}-\d{2}-\d{2} \d{2}:\d{2}", raw.get("data-event-start") or ""):
                ds = raw["data-event-start"]; d = datetime.date.fromisoformat(ds[:10]); h = ds[11:16]
            elif st:
                m = DATE.search(st.get_text(" ", strip=True)) or DAYMON.search(st.get_text(" ", strip=True))
                if m and m.group(2).lower()[:3] in NL_MON:
                    try:
                        if m.re is DATE: d = datetime.date(int(m.group(3)), NL_MON[m.group(2).lower()[:3]], int(m.group(1)))
                        else: d = year_for(today, NL_MON[m.group(2).lower()[:3]], int(m.group(1)))
                    except ValueError: d = None
                tm = c.select_one(".time")
                hm = re.search(r"\d{1,2}[:.]\d{2}", tm.get_text(" ", strip=True)) if tm else None
                if hm: h = hm.group(0).replace(".", ":").zfill(5)
            if not d or d < today: continue
            labels = " ".join(l.get_text(" ", strip=True) for l in c.select(".label, .status-info")).lower()
            if c.select_one(".status-geannuleerd, .status-afgelast"): continue
            if re.search(r"geannuleerd|afgelast|verplaatst", labels): continue
            title = re.sub(r"\s+", " ", t.get_text(" ", strip=True))
            sub = c.select_one(".subtitle"); sub = sub.get_text(" ", strip=True) if sub else ""
            href = a["href"]; u = href if href.startswith("http") else cfg["base"] + href
            genres = " ".join(g.get_text(" ", strip=True) for g in c.select(".genres__link")).lower()
            cat = "comedy" if re.search(r"cabaret|comedy|kleinkunst|stand-?up", genres) else ("live" if re.search(r"muziek|concert|jazz", genres) else cfg["c"])
            e = {"t": title, "d": d.isoformat(), "v": cfg["v"], "u": u, "c": cat, "s": k}
            if h: e["h"] = h
            if cfg.get("nl") and not re.search(r"english|engels|surtit", title + " " + sub, re.I): e["nl"] = 1
            tiers = {}
            for r in c.select("tr"):
                kk, v = r.select_one(".pricetype"), r.select_one("td.price")
                if kk and v:
                    num = re.search(r"\d+(?:,\d{2})?", v.get_text(" ", strip=True))
                    if num: tiers[kk.get_text(" ", strip=True)] = num.group(0)
            reg = tiers.get("Normaal") or tiers.get("Regulier") or tiers.get("Standaard") or next(
                (v for n, v in tiers.items() if not re.search(r"cjp|stadspas|kind|baby|student|early|jong|65|t/m", n, re.I)), None)
            if reg: e["p"] = clean_price(reg)
            pd = {}
            for n, v in tiers.items():
                for key, rx in DISC:
                    if re.search(rx, n, re.I) and key not in pd: pd[key] = clean_price(v)
            pd = {a: b for a, b in pd.items() if b}
            if pd: e["pd"] = pd
            if "uitverkocht" in labels: e["so"] = 1
            if sub: e["b"] = sub[:220]
            key = (title, e["d"], h)
            if key in seen: continue
            seen.add(key); out.append(e)
    return out
