"""Regular adult admission for museums, so exhibitions there show a price.

museum.nl (the Museumkaart site) keeps a page per museum with a "Reguliere toegangsprijzen" table. fetch() reads the
page of each museum in MUSEUMS once per full refresh (one per second); apply() gives exhibitions at those museums
that have no price of their own the adult price ("€18"), or "Free" where adults go in free. Museum prices include VAT.
Add a museum by adding its venue pattern and museum.nl page name below.
"""
import datetime, html as H, json, os, re, subprocess, time

try:
    from _price import clean as clean_price
except ImportError:
    from parsers._price import clean as clean_price

UA = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/128.0 Safari/537.36"
BASE = "https://www.museum.nl/nl/"
MUSEUMS = [   # (venue name pattern, museum.nl page)
    (r"^stadsarchief", "stadsarchief-amsterdam"),
    (r"ons'? lieve heer op solder|\bop solder\b", "museum-ons-lieve-heer-op-solder"),
    (r"wereldmuseum", "wereldmuseum-amsterdam"),
    (r"^amsterdam museum", "amsterdam-museum"),
    (r"joods museum|jewish museum", "joods-museum"),
    (r"^foam\b", "foam-fotografiemuseum-amsterdam"),
    (r"allard pierson", "allard-pierson"),
    (r"huis marseille", "huis-marseille-museum-voor-fotografie"),
    (r"grachtenmuseum|museum of the canals", "grachtenmuseum-amsterdam"),
    (r"van gogh museum", "van-gogh-museum"),
    (r"^rijksmuseum", "rijksmuseum-amsterdam"),
    (r"^stedelijk", "stedelijk-museum-amsterdam"),
    (r"^nemo\b", "nemo-science-museum"),
    (r"h'?art museum", "hart-museum"),
    (r"verzetsmuseum|resistance museum", "verzetsmuseum-amsterdam"),
    (r"scheepvaartmuseum|maritime museum", "het-scheepvaartmuseum"),
    (r"^eye\b", "eye-filmmuseum"),
    (r"^de nieuwe kerk", "de-nieuwe-kerk"),
    (r"tot zover", "museum-tot-zover"),
    (r"holocaust ?museum", "nationaal-holocaustmuseum"),
    (r"museum weesp|stadsmuseum weesp", "museum-weesp"),
]


def _adult(html):
    """The adult price from the page's regular admission table, as shown on the site, or None."""
    t = re.sub(r"\s+", " ", H.unescape(re.sub(r"<[^>]+>", " ", re.sub(r"<(script|style)[^>]*>.*?</\1>", "", html, flags=re.S))))
    i = t.find("Reguliere toegangsprijzen")
    if i < 0: return None
    m = re.search(r"Volwassenen[^€]{0,90}?(gratis|€\s*\d+(?:[.,]\d{1,2})?)", t[i:i + 800], re.I)
    if not m: return None
    return "Free" if m.group(1).lower() == "gratis" else clean_price(m.group(1).replace("€", "").strip())


def fetch(out):
    got = {}
    for _, slug in MUSEUMS:
        tmp = out + ".page"
        r = subprocess.run(["curl", "-sS", "-L", "-m", "30", "-A", UA, "-o", tmp, "-w", "%{http_code}", BASE + slug], capture_output=True, text=True)
        if r.stdout.strip() == "200":
            p = _adult(open(tmp, errors="ignore").read())
            if p: got[slug] = p
        time.sleep(1)
    if os.path.exists(out + ".page"): os.remove(out + ".page")
    if not got: raise RuntimeError("no museum prices read")
    json.dump({"checked": datetime.date.today().isoformat(), "prices": got}, open(out, "w"), indent=0)
    return len(got)


def load(path):
    try: return json.load(open(path)).get("prices", {})
    except Exception: return {}


def apply(events, prices):
    """Give exhibitions without a price their museum's adult admission. Returns how many got one."""
    if not prices: return 0
    rules = [(re.compile(rx, re.I), prices[slug]) for rx, slug in MUSEUMS if slug in prices]
    n = 0
    for e in events:
        if e.get("c") != "exhibition" or e.get("p"): continue
        if re.match(r"(rondleiding|tour|guided)\b", e.get("t") or "", re.I): continue   # tours cost extra
        v = (e.get("v") or "").split(" · ")[0]
        for rx, p in rules:
            if rx.search(v): e["p"] = p; n += 1; break
    return n
