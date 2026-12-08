"""films.json: one entry per film, for the film page and the pictures on the Cinema tab.

events.json has one row per screening. Facts that belong to the film (picture, trailer, cast, full synopsis, IMDb id,
Cineville page) would repeat on every row, so build.py moves them here instead, keyed the same way the Cinema tab
groups screenings (filmKey in template.html: lower case, no bracketed bits, letters and digits only).

Where a picture comes from, in order:
  still   Cineville's cover image, else TMDB's backdrop
  poster  Cineville's poster, else TMDB's poster
  trailer Cineville's, else TMDB's YouTube trailer (played only after a tap)
Versions of one film (Amélie, Amélie | Cinebaby, Amélie - 25th Anniversary) share what one of them is missing,
matched by TMDB or IMDb id. A quick or design-only refresh has no fresh Cineville data, so missing film facts are
carried over from the previous films.json.
"""
import json, re, subprocess

MOVE = ("cv", "ps", "st", "tr", "cs")          # per-film facts that leave events.json
PAGE = ("xsf", "xps", "xst", "xtr")              # from filmpages.py (Filmladder or the cinema's own page): only where nothing better exists
TMDB_IMG = "https://image.tmdb.org/t/p/"
YT = "https://www.youtube-nocookie.com/embed/"
SHARE = ("cv", "ps", "st", "tr", "cs", "yr", "du", "dr", "gn", "rt", "sy", "sf", "im", "ol")   # not lg: a dubbed version speaks another language


def key(t):
    k = re.sub(r"\([^)]*\)|\[[^\]]*\]", " ", (t or "").lower())
    k = re.sub(r"[\W_]+", " ", k).strip()
    return k or t


def load_previous(events_url):
    """films.json next to the previous events.json (URL or path)."""
    if not events_url: return {}
    url = re.sub(r"events\.json$", "films.json", events_url)
    try:
        if url.startswith("http"):
            r = subprocess.run(["curl", "-sS", "-f", "-m", "60", url], capture_output=True, text=True)
            return json.loads(r.stdout or "{}")
        return json.load(open(url))
    except Exception:
        return {}


def build(events, meta, previous=None, norm=None):
    """Return {key: film}. Pops the MOVE fields off the screenings. meta is filmmeta.json, norm its title key."""
    previous = previous or {}
    out = {}
    for e in events:
        if e.get("c") != "film" or (e.get("ed") and e["ed"] != e["d"]): continue
        k = key(e["t"])
        f = out.setdefault(k, {"t": e["t"]})
        if not e.get("dub") and re.search(r"\((?:NL|nederlands)", f["t"], re.I): f["t"] = e["t"]   # name the film by its original version
        for x in MOVE + PAGE:
            if e.get(x) and not f.get(x): f[x] = e[x]
        for x in ("yr", "du", "dr", "gn", "rt", "sy", "qr"):
            if e.get(x) and not f.get(x): f[x] = e[x]
        if e.get("lg") and not e.get("dub") and not f.get("lg"): f["lg"] = e["lg"]
        m = (meta or {}).get(norm(e["t"])) if norm else None
        if m:
            for a, b in (("im", "im"), ("sf", "sf"), ("ol", "ol"), ("tmid", "tm")):
                if m.get(a) and not f.get(b): f[b] = m[a]
            if m.get("ca") and not f.get("cs"): f["cs"] = m["ca"]
            if m.get("pp") and not f.get("pt"): f["pt"] = TMDB_IMG + "w342" + m["pp"]
            if m.get("bd") and not f.get("bt"): f["bt"] = TMDB_IMG + "w780" + m["bd"]
            if m.get("yt") and not f.get("yt"): f["yt"] = m["yt"]
    for e in events:
        if e.get("c") == "film":
            for x in MOVE + PAGE: e.pop(x, None)
    groups = {}
    for f in out.values():
        g = ("tm", f["tm"]) if f.get("tm") else ("im", f["im"]) if f.get("im") else None
        if g: groups.setdefault(g, []).append(f)
    for fs in groups.values():                       # versions of one film fill each other's gaps
        if len(fs) < 2: continue
        for x in SHARE:
            have = next((f[x] for f in fs if f.get(x)), None)
            if have:
                for f in fs:
                    if not f.get(x): f[x] = have
    fixed = {key(e["t"]) for e in events if norm and ((meta or {}).get(norm(e["t"])) or {}).get("fix")}
    for k, f in out.items():
        p = {} if k in fixed else previous.get(k) or {}   # a corrected film: the old films.json may hold the namesake's picture
        for x in ("cv", "ps", "st", "tr", "cs", "im", "sf", "tm"):
            if not f.get(x) and p.get(x): f[x] = p[x]
        # one picture of each kind, Cineville first
        if not f.get("ps") and f.get("pt"): f["ps"] = f["pt"]
        if not f.get("st") and f.get("bt"): f["st"] = f["bt"]
        if not f.get("tr") and f.get("yt"): f["tr"] = YT + f["yt"]
        if not f.get("ps") and not f.get("st"):     # page pictures only for a film with no Cineville or TMDB picture
            if f.get("xps"): f["ps"] = f["xps"]
            if f.get("xst"): f["st"] = f["xst"]
        if not f.get("sf") and f.get("xsf"): f["sf"] = f["xsf"]
        if not f.get("tr") and f.get("xtr"): f["tr"] = YT + f["xtr"]
        if f.get("sf") and f.get("sy") and f["sf"] == f["sy"]: f.pop("sf")
        for x in ("pt", "bt", "yt") + PAGE: f.pop(x, None)
    return out
