"""Step 1 of a refresh: download every source into _data/ (no AI involved).

    python3 fetch.py            # everything
    python3 fetch.py mezrab ot301   # only some keys

Venue pages are rendered in headless Chromium (Playwright) and saved as markdown
(_data/<key>.md); Cinetol is also saved as raw HTML. radar.squat.net comes from its
JSON API and I amsterdam from its listing pages. De Zwijger and The School of Life block
automated browsers: if their files come back as 'blocked', fetch them with WebFetch
(see README).
"""
import asyncio, datetime, json, os, re, subprocess, sys, time, concurrent.futures as cf

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(HERE, "_data")
UA = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/128.0 Safari/537.36"
NL_MONTHS = ["januari","februari","maart","april","mei","juni","juli","augustus","september","oktober","november","december"]

def cavia_urls(today):
    urls = {}
    for i in range(3):
        m = (today.month - 1 + i) % 12; y = today.year + (today.month - 1 + i) // 12
        urls[f"cavia_{i}"] = f"https://www.filmhuiscavia.nl/programma/{NL_MONTHS[m]}-{y}"
    return urls

PAGES = {
    "supermercator": "https://www.supermercator.nl/cinemercator",
    "supermercator6040": "https://www.supermercator.nl/6040-playspace/6040-playspace-agenda",
    "mezrab": "https://mezrab.nl/full-program/",
    "vrankrijk": "https://vrankrijk.org/events/",
    "aralez": "https://stichtingaralez.com/events/",
    "desering": "https://desering.org/events",
    "amsterdamalternative": "https://www.amsterdamalternative.nl/agenda",
    "offbeat": "https://offbeat.amsterdam/",
    "likeminds": "https://likeminds.nl/agenda/",
    "garagenoord": "https://www.garagenoord.com/club/9-lives-of-garage-noord",
    "skatecafe": "https://skatecafe.weticket.io/",
    "deceuvel": "https://deceuvel.nl/en/events/",
    "nieuweanita": "https://denieuweanita.nl/",
    "verzetsmuseum": "https://www.verzetsmuseum.org/nl/agenda",
    "wereldmuseum": "https://amsterdam.wereldmuseum.nl/",
    "odessa": "https://www.odessa.amsterdam/",
    "ot301": "https://ot301.nl/agenda",
    "cinetol": "https://www.cinetol.nl/programma",
    "ccamstel": "https://ccamstel.nl/programma",
    "volkshotel": "https://www.volkshotel.nl/en/agenda/",
    "lab111": "https://www.lab111.nl/programma/",
    "tolhuistuin": "https://tolhuistuin.nl/en/agenda",
    "dezwijger": "https://dezwijger.nl/agenda",
    "schooloflife": "https://www.theschooloflife.com/amsterdam/agenda/",
    "verbroederij": "https://deverbroederij.nl/",
    "radion": "https://radion.amsterdam/program",
    "parallel": "https://parallel.am/",
    "opsolder": "https://opsolder.nl/agenda/",
    "grachten": "https://grachten.museum/en/temporary-exhibitions/",
    "dehallen": "https://www.dehallen-amsterdam.nl/en/agenda",
    "waterkant": "https://www.waterkantamsterdam.nl/agenda",
    "brecht": "https://www.cafebrecht.nl/agenda",
    "iisg": "https://iisg.amsterdam/nl/events",
    "frascati": "https://www.frascatitheater.nl/nl/agenda",
    "amsterdammuseum": "https://www.amsterdammuseum.nl/en/see-and-do/agenda",
    "marineterrein": "https://www.marineterrein.nl/agenda",
    "tanker": "https://www.detanker.nl/agenda",
    "prik": "https://www.prikamsterdam.nl",
}
KEEP_HTML = {"cinetol", "tolhuistuin"}
LOAD_MORE = {"tolhuistuin", "dehallen", "frascati"}
BLOCKED_OK = {"schooloflife"}  # Claude writes this file via WebFetch, keep it
EMPTY_HINTS = ["Sorry, no events right now"]

def to_md(html):
    from bs4 import BeautifulSoup
    from markdownify import markdownify as md
    s = BeautifulSoup(html, "html.parser")
    for t in s(["script", "style", "noscript", "svg", "iframe", "header", "footer"]): t.decompose()
    return re.sub(r"\n\s*\n+", "\n\n", md(str(s), strip=["img"], heading_style="ATX"))

async def render_one(browser, key, url, sem, status):
    async with sem:
        ctx = await browser.new_context(user_agent=UA, locale="en-GB", timezone_id="Europe/Amsterdam")   # sites that show times in the visitor's zone
        page = await ctx.new_page()
        try:
            r = await page.goto(url, timeout=45000, wait_until="domcontentloaded")
            code = r.status if r else 0
            await page.wait_for_timeout(4000)
            for _ in range(4):
                await page.mouse.wheel(0, 4000); await page.wait_for_timeout(700)
            # some sites fill their agenda widget late; give them up to 20 more seconds
            for _ in range(10):
                body = await page.inner_text("body")
                if not any(s in body for s in EMPTY_HINTS): break
                await page.wait_for_timeout(2000)
            if key in LOAD_MORE:
                for _ in range(15):
                    btn = page.get_by_text(re.compile(r"(load more|meer laden|show more|toon meer)", re.I))
                    if await btn.count() == 0: break
                    try: await btn.last.click(timeout=4000); await page.wait_for_timeout(1800)
                    except Exception: break
            html = await page.content()
            if code >= 400:
                # drop any older copy so build.py never parses stale data
                for ext in (".md", ".html"):
                    f = os.path.join(DATA, key + ext)
                    if os.path.exists(f) and not (key in BLOCKED_OK and ext == ".md"): os.remove(f)
                status[key] = f"blocked ({code})"; return
            if key in KEEP_HTML:
                open(os.path.join(DATA, f"{key}.html"), "w").write(html)
            open(os.path.join(DATA, f"{key}.md"), "w").write(f"SOURCE: {url}\n\n" + to_md(html))
            status[key] = f"ok ({len(html)//1000}k html)"
        except Exception as e:
            status[key] = f"error: {str(e)[:80]}"
        finally:
            await ctx.close()

async def render_all(pages, status):
    from playwright.async_api import async_playwright
    async with async_playwright() as pw:
        browser = await pw.chromium.launch()
        sem = asyncio.Semaphore(6)
        await asyncio.gather(*[render_one(browser, k, u, sem, status) for k, u in pages.items()])
        await browser.close()

async def render_theaternl(status):
    """theater.nl opera listing, 10 per page: read the first 5 pages one after another with a pause between them."""
    from playwright.async_api import async_playwright
    base = "https://www.theater.nl/voorstellingen/opera/amsterdam"
    parts, st = [], {}
    async with async_playwright() as pw:
        browser = await pw.chromium.launch()
        sem = asyncio.Semaphore(1)
        for i in range(5):
            key = f"theaternl_{i}"
            await render_one(browser, key, base if i == 0 else f"{base}?start={i * 10}", sem, st)
            f = os.path.join(DATA, key + ".md")
            if not str(st.get(key)).startswith("ok") or not os.path.exists(f): break
            parts.append(open(f).read()); os.remove(f)
            await asyncio.sleep(4)
        await browser.close()
    if parts and "Aanvang" in "".join(parts):
        open(os.path.join(DATA, "theaternl.md"), "w").write("\n".join(parts))
        status["theaternl"] = f"ok ({len(parts)} pages)"
    else:
        status["theaternl"] = "error: no listing"

def curl(url, out):
    r = subprocess.run(["curl", "-sS", "-g", "-m", "60", "-A", UA, "-o", out, "-w", "%{http_code}", url], capture_output=True, text=True)
    return r.stdout.strip()

def fetch_ruigoord(status):
    """Ruigoord's calendar feed (iCal). One request per refresh; their robots.txt asks for a crawl delay."""
    out = os.path.join(DATA, "ruigoord.ics")
    code = curl("https://ruigoord.nl/programma/lijst/?ical=1", out)
    try:
        ok = "BEGIN:VCALENDAR" in open(out, errors="ignore").read()[:200]
    except Exception:
        ok = False
    status["ruigoord"] = "ok" if ok else f"error {code} (not a calendar)"
    if not ok and os.path.exists(out): os.remove(out)   # build.py then keeps the previous Ruigoord events

def fetch_radar(status):
    url = ("https://radar.squat.net/api/1.2/search/events.json?facets[city][]=Amsterdam"
           "&fields=title,date_time,offline,url,category&limit=500")
    out = os.path.join(DATA, "radar.json")
    for attempt in range(3):                      # the radar API sometimes times out; try a few times
        code = curl(url, out)
        try:
            json.load(open(out)); status["radar"] = "ok"; return
        except Exception:
            status["radar"] = f"error {code} (not valid data)"; time.sleep(5)
    if os.path.exists(out): os.remove(out)        # build.py then keeps the previous radar events

def fetch_ade(status, today, max_pages=80):
    """ADE's public programme listing (JSON, 40 per page). Politely: one page per second, stops at the first empty page."""
    d = os.path.join(DATA, "ade"); os.makedirs(d, exist_ok=True)
    for f in os.listdir(d): os.remove(os.path.join(d, f))
    to = today + datetime.timedelta(days=60)
    n = 0
    for p in range(max_pages):
        url = ("https://www.amsterdam-dance-event.nl/api/program/filter/?section=events&type=8262%2C8263"
               f"&from={today.isoformat()}&to={to.isoformat()}&page={p}")
        out = os.path.join(d, f"p{p:03d}.json")
        if curl(url, out) != "200": status["ade"] = f"error on page {p}"; return
        try: items = json.load(open(out)).get("data", [])
        except Exception: status["ade"] = f"unreadable page {p}"; return
        if not items: os.remove(out); break
        n += len(items); time.sleep(1.0)
    status["ade"] = f"ok ({n} listings)"

def fetch_cinemas(status, today):
    """Cinemas whose programme comes from an API or per-day request. Each writes one file in _data/ for its parser."""
    sys.path.insert(0, os.path.join(HERE, "parsers"))
    import eye, rialto, uitkijk, studiok, ketelhuis, cineville_common
    jobs = {
        "eye": lambda p: eye.fetch_json(today, p),
        "rialto": lambda p: rialto.fetch_text(today, p),
        "uitkijk": lambda p: uitkijk.fetch(p),
        "studiok": lambda p: studiok.fetch(p, today),
        "ketelhuis": lambda p: ketelhuis.fetch(p, today),
        "themovies": lambda p: curl("https://themovies.nl/fk-feed/agenda", p),
        "filmhallen": lambda p: curl("https://filmhallen.nl/fk-feed/agenda", p),
        "hyena": lambda p: curl("https://tickets.fchyena.nl/fchyena/nl/flow_configs/1/z_events_list", p),
        "cinecenter": lambda p: curl("https://www.cinecenter.nl/programma", p),
        "melkwegcinema": lambda p: curl("https://www.melkweg.nl/nl/agenda/", p),
        "filmladder": lambda p: curl("https://www.filmladder.nl/amsterdam/bioscopen", p),
    }
    for k in ("amstelveen", "devlugt", "thepulse", "omval", "docpaviljoen", "kriterion"):
        jobs[k] = (lambda kk: lambda p: cineville_common.fetch_venue(kk, today, p))(k)
    for k, job in jobs.items():
        out = os.path.join(DATA, f"{k}.cin")
        try:
            job(out)
            status[k] = "ok" if os.path.exists(out) and os.path.getsize(out) > 20 else "empty"
        except Exception as ex:
            status[k] = f"error {str(ex)[:60]}"
        time.sleep(1.0)

def fetch_iamsterdam(status, max_pages=300):
    d = os.path.join(DATA, "iamsterdam"); os.makedirs(d, exist_ok=True)
    for f in os.listdir(d): os.remove(os.path.join(d, f))
    def get(p):
        out = os.path.join(d, f"p{p:03d}.html")
        return p, curl(f"https://www.iamsterdam.com/uit/agenda?page={p}", out), out
    # probe the first page for the result count so we only fetch what exists
    _, code, first = get(1)
    total = 4200
    try:
        m = re.search(r"([\d.]+) resultaten", open(first, errors="ignore").read())
        if m: total = int(m.group(1).replace(".", ""))
    except Exception: pass
    pages = min(max_pages, total // 16 + 2)
    with cf.ThreadPoolExecutor(6) as ex:
        res = list(ex.map(get, range(2, pages + 1)))
    bad = [p for p, c, _ in res if c != "200"]
    status["iamsterdam"] = f"ok ({pages} pages{', %d failed' % len(bad) if bad else ''})"
    fetch_iamsterdam_ballet(status, d)

def fetch_iamsterdam_ballet(status, listing_dir):
    """Ballet nights: the listing only gives a run, each event page has the full night list."""
    sys.path.insert(0, os.path.join(HERE, "parsers"))
    import iamsterdamballet
    d = os.path.join(DATA, "iamsterdam_ballet"); os.makedirs(d, exist_ok=True)
    pages = [open(os.path.join(listing_dir, f), errors="ignore").read() for f in sorted(os.listdir(listing_dir))]
    links = iamsterdamballet.find_links(pages)
    got = 0
    for href in links:
        code = curl("https://www.iamsterdam.com" + href, os.path.join(d, href.rsplit("/", 1)[1] + ".html.tmp"))
        tmp = os.path.join(d, href.rsplit("/", 1)[1] + ".html.tmp")
        if code == "200":
            os.replace(tmp, tmp[:-4]); got += 1
        elif os.path.exists(tmp): os.remove(tmp)
        time.sleep(1.0)
    status["iamsterdamballet"] = f"ok ({got} productions)" if got else "error: no ballet pages found"

def fetch_extras(status, today, want):
    """Sources read from an API or a plain page, no browser needed. Each failure keeps the previous data (see build.py)."""
    sys.path.insert(0, os.path.join(HERE, "parsers"))
    if not want or "dehallen" in want:
        # De Hallen's agenda (Webflow) pages with ?<id>_page=N; read every page and add it to the browser render.
        try:
            first = subprocess.run(["curl", "-sS", "-L", "-m", "40", "-A", UA, "https://www.dehallen-amsterdam.nl/en/agenda"], capture_output=True, text=True).stdout
            pm = re.search(r'href="\?([a-z0-9]+)_page=2"', first)
            parts, seen = [to_md(first)], set(re.findall(r'href="(/en/agenda/[a-z0-9-]+)"', first))
            for n in range(2, 12) if pm else []:
                body = subprocess.run(["curl", "-sS", "-L", "-m", "40", "-A", UA, f"https://www.dehallen-amsterdam.nl/en/agenda?{pm.group(1)}_page={n}"], capture_output=True, text=True).stdout
                got = set(re.findall(r'href="(/en/agenda/[a-z0-9-]+)"', body))
                if not got - seen: break
                seen |= got; parts.append(to_md(body)); time.sleep(1.5)
            if len(parts) > 1:
                f = os.path.join(DATA, "dehallen.md")
                old = open(f).read() if os.path.exists(f) else "SOURCE: https://www.dehallen-amsterdam.nl/en/agenda\n\n"
                open(f, "w").write(old + "\n\n" + "\n\n".join(parts))
                status["dehallen"] = f"ok ({len(seen)} agenda pages linked, {len(parts)} list pages)"
        except Exception as ex:
            status["dehallen"] = f"paged fetch error {str(ex)[:50]}"
    if not want or "frascati" in want:
        # Frascati's agenda is paged (?p54_page=N, 10 productions a page) and needs a cookie jar; read every page,
        # convert to the same markdown the browser render gives, and replace the one-page render.
        import tempfile, time as _t
        jar = tempfile.mktemp(suffix=".cookies"); parts, seen = [], set()
        try:
            for n in range(1, 9):
                url = "https://www.frascatitheater.nl/nl/agenda" + ("" if n == 1 else f"?p54_page={n}")
                r = subprocess.run(["curl", "-sS", "-L", "--max-redirs", "8", "-m", "40", "-A", UA, "-c", jar, "-b", jar, "-w", "\n%{http_code}", url], capture_output=True, text=True)
                body, _, code = r.stdout.rpartition("\n")
                ids = set(re.findall(r'data-entry-id="(\d+)"', body)) if code.strip() == "200" else set()
                if not ids - seen: break
                seen |= ids; parts.append(to_md(body)); _t.sleep(1.5)
        except Exception as ex:
            status["frascati"] = f"paged fetch error {str(ex)[:50]}"
        finally:
            if os.path.exists(jar): os.remove(jar)
        if len(seen) >= 10:
            open(os.path.join(DATA, "frascati.md"), "w").write("SOURCE: https://www.frascatitheater.nl/nl/agenda\n\n" + "\n\n".join(parts))
            status["frascati"] = f"ok ({len(seen)} productions, {len(parts)} pages)"
    if not want or "ra" in want:
        import ra
        try: status["ra"] = f"ok ({ra.fetch(os.path.join(DATA, 'ra'), today)} listings)"
        except Exception as ex:
            status["ra"] = f"error {str(ex)[:60]}"
            import shutil; shutil.rmtree(os.path.join(DATA, "ra"), ignore_errors=True)   # build.py then keeps the previous RA events
    if not want or "delamar" in want:
        import delamar
        try: status["delamar"] = f"ok ({delamar.fetch(os.path.join(DATA, 'delamar'))} show pages)"
        except Exception as ex:
            status["delamar"] = f"error {str(ex)[:60]}"
            import shutil; shutil.rmtree(os.path.join(DATA, "delamar"), ignore_errors=True)   # build.py then keeps the previous events
    if not want or {"bigvenues", "ziggodome", "afaslive", "arena", "carre"} & want:
        import bigvenues          # Ziggo Dome, AFAS Live, Johan Cruijff ArenA, Carré (a failed venue keeps its previous events)
        bw = None if not want or "bigvenues" in want else want
        status.update(bigvenues.fetch(os.path.join(DATA, "bigvenues"), bw))
    if not want or "offlineclub" in want:
        import offlineclub
        out = os.path.join(DATA, "offlineclub.html")
        code = offlineclub.fetch(out)
        if code != "200":
            status["offlineclub"] = f"error {code}"
            if os.path.exists(out): os.remove(out)
        else: status["offlineclub"] = "ok"
    if not want or "debalie" in want:
        import debalie
        out = os.path.join(DATA, "debalie.json")
        try: status["debalie"] = f"ok ({debalie.fetch(out)} items)"
        except Exception as ex:
            status["debalie"] = f"error {str(ex)[:60]}"
            if os.path.exists(out): os.remove(out)   # build.py then keeps the previous events
    if not want or "bimhuis" in want:
        import bimhuis, shutil
        try: status["bimhuis"] = f"ok ({bimhuis.fetch(os.path.join(DATA, 'bimhuis'))} events)"
        except Exception as ex:
            status["bimhuis"] = f"error {str(ex)[:60]}"
            shutil.rmtree(os.path.join(DATA, "bimhuis"), ignore_errors=True)
    if not want or "nieuweliefde" in want:
        import nieuweliefde, shutil
        try: status["nieuweliefde"] = f"ok ({nieuweliefde.fetch(os.path.join(DATA, 'nieuweliefde'))} events)"
        except Exception as ex:
            status["nieuweliefde"] = f"error {str(ex)[:60]}"
            shutil.rmtree(os.path.join(DATA, "nieuweliefde"), ignore_errors=True)
    if not want or "zaal100" in want:
        import zaal100
        try: status["zaal100"] = f"ok ({zaal100.fetch(os.path.join(DATA, 'zaal100'))} events)"
        except Exception as ex: status["zaal100"] = f"error {str(ex)[:60]}"
    if not want or "perdu" in want:
        import perdu
        try: status["perdu"] = f"ok ({perdu.fetch(os.path.join(DATA, 'perdu'))} events)"
        except Exception as ex: status["perdu"] = f"error {str(ex)[:60]}"
    if not want or "framerframed" in want:
        import framerframed
        try: status["framerframed"] = f"ok ({framerframed.fetch(os.path.join(DATA, 'framerframed'))} events)"
        except Exception as ex: status["framerframed"] = f"error {str(ex)[:60]}"
    if not want or "pllek" in want:
        import pllek, shutil
        try: status["pllek"] = f"ok ({pllek.fetch(os.path.join(DATA, 'pllek'))} events)"
        except Exception as ex:
            status["pllek"] = f"error {str(ex)[:60]}"
            shutil.rmtree(os.path.join(DATA, "pllek"), ignore_errors=True)
    import tribe
    if not want or any(k in want for k in tribe.SITES):
        import shutil
        try: status["tribe"] = f"ok ({tribe.fetch(os.path.join(DATA, 'tribe'), [k for k in tribe.SITES if not want or k in want])} events)"
        except Exception as ex:
            status["tribe"] = f"error {str(ex)[:60]}"
    if not want or "stadspas" in want:
        import stadspas
        try: status["stadspas"] = f"ok ({stadspas.fetch(os.path.join(DATA, 'stadspas'))} deals)"
        except Exception as ex: status["stadspas"] = f"error {str(ex)[:60]}"
    if not want or "muziekgebouw" in want:
        import muziekgebouw
        try: status["muziekgebouw"] = f"ok ({muziekgebouw.fetch(os.path.join(DATA, 'muziekgebouw'))} events)"
        except Exception as ex: status["muziekgebouw"] = f"error {str(ex)[:60]}"
    if not want or "splendor" in want:
        import splendor
        try: status["splendor"] = f"ok ({splendor.fetch(os.path.join(DATA, 'splendor'))} events)"
        except Exception as ex: status["splendor"] = f"error {str(ex)[:60]}"
    if not want or "orgelpark" in want:
        import orgelpark
        try: status["orgelpark"] = f"ok ({orgelpark.fetch(os.path.join(DATA, 'orgelpark'))} events)"
        except Exception as ex: status["orgelpark"] = f"error {str(ex)[:60]}"
    import eventcard
    if not want or any(k in want for k in eventcard.SITES):
        try: status["eventcard"] = f"ok ({eventcard.fetch(os.path.join(DATA, 'eventcard'), [k for k in eventcard.SITES if not want or k in want])} shows)"
        except Exception as ex: status["eventcard"] = f"error {str(ex)[:60]}"
    if not want or "paradiso" in want:
        import paradiso, shutil
        try: status["paradiso"] = f"ok ({paradiso.fetch(os.path.join(DATA, 'paradiso'))} events)"
        except Exception as ex:
            status["paradiso"] = f"error {str(ex)[:60]}"
            shutil.rmtree(os.path.join(DATA, "paradiso"), ignore_errors=True)
    if not want or "melkweg" in want:
        import melkweg, shutil
        try: status["melkweg"] = f"ok ({melkweg.fetch(os.path.join(DATA, 'melkweg'))} events)"
        except Exception as ex:
            status["melkweg"] = f"error {str(ex)[:60]}"
            shutil.rmtree(os.path.join(DATA, "melkweg"), ignore_errors=True)
    if not want or "felixmeritis" in want:
        import felixmeritis, shutil
        try: status["felixmeritis"] = f"ok ({felixmeritis.fetch(os.path.join(DATA, 'felixmeritis'))} events)"
        except Exception as ex:
            status["felixmeritis"] = f"error {str(ex)[:60]}"
            shutil.rmtree(os.path.join(DATA, "felixmeritis"), ignore_errors=True)   # build.py then keeps the previous events
    import shutil
    for key in ("jck", "allardpierson", "mediamatic"):      # directory sources: list page plus detail pages
        if want and key not in want: continue
        mod = __import__(key)
        try: status[key] = f"ok ({mod.fetch(os.path.join(DATA, key))} items)"
        except Exception as ex:
            status[key] = f"error {str(ex)[:60]}"
            shutil.rmtree(os.path.join(DATA, key), ignore_errors=True)   # build.py then keeps the previous events
    for key, fn in (("bijlmerparktheater", "bijlmerparktheater.json"), ("westergas", "westergas.json"), ("pinknieuwwest", "pinknieuwwest.ics")):
        if want and key not in want: continue
        mod = __import__(key); out = os.path.join(DATA, fn)
        try: status[key] = f"ok ({mod.fetch(out)} items)"
        except Exception as ex:
            status[key] = f"error {str(ex)[:60]}"
            if os.path.exists(out): os.remove(out)
    if not want or "aktieagenda" in want:
        import aktieagenda
        out = os.path.join(DATA, "aktieagenda.html")
        try: status["aktieagenda"] = f"ok ({aktieagenda.fetch(out)} Amsterdam entries)"
        except Exception as ex:
            status["aktieagenda"] = f"error {str(ex)[:60]}"
            if os.path.exists(out): os.remove(out)
    if not want or "activismeagenda" in want:
        import activismeagenda
        out = os.path.join(DATA, "activismeagenda.json")
        try: status["activismeagenda"] = f"ok ({activismeagenda.fetch(out)} entries)"
        except Exception as ex:
            status["activismeagenda"] = f"error {str(ex)[:60]}"
            if os.path.exists(out): os.remove(out)   # build.py then keeps the previous events
    if not want or "waag" in want:
        import waag
        out = os.path.join(DATA, "waag.html")
        try: status["waag"] = f"ok ({waag.fetch(out)} page)"
        except Exception as ex:
            status["waag"] = f"error {str(ex)[:60]}"
            if os.path.exists(out): os.remove(out)
    if not want or "amsterdamcal" in want:
        import amsterdamcal
        out = os.path.join(DATA, "amsterdamcal.json")
        try: status["amsterdamcal"] = f"ok ({amsterdamcal.fetch(out)} pages)"
        except Exception as ex:
            status["amsterdamcal"] = f"error {str(ex)[:60]}"
            if os.path.exists(out): os.remove(out)   # build.py then keeps the previous events
    if not want or "luma" in want:
        import luma
        out = os.path.join(DATA, "luma.json")
        try: status["luma"] = f"ok ({luma.fetch(out)} entries)"
        except Exception as ex:
            status["luma"] = f"error {str(ex)[:60]}"
            if os.path.exists(out): os.remove(out)   # build.py then keeps the previous events
    # Protest and activism agendas: national lists, the parsers keep Amsterdam only. A failure keeps the previous events (see build.py).
    import shutil
    for key, mod in (("watkanikdoen", "watkanikdoen"), ("rightsforum", "rightsforum"), ("xr", "xr")):
        if want and key not in want: continue
        m = __import__(mod)
        try: status[key] = f"ok ({m.fetch(os.path.join(DATA, key), today)} listings)" if key != "rightsforum" else f"ok ({m.fetch(os.path.join(DATA, key))} pages)"
        except Exception as ex:
            status[key] = f"error {str(ex)[:60]}"
            shutil.rmtree(os.path.join(DATA, key), ignore_errors=True)
    if not want or "socialisme" in want:
        import socialisme
        out = os.path.join(DATA, "socialisme.html")
        code = socialisme.fetch(out)
        if code != "200":
            status["socialisme"] = f"error {code}"
            if os.path.exists(out): os.remove(out)
        else: status["socialisme"] = "ok"

def fetch_details(status, today, want):
    """Event pages for sources whose list leaves out times or prices (see parsers/_detail.py)."""
    import _detail, importlib, shutil
    for key in _detail.SOURCES:
        if want and key not in want: continue
        md = os.path.join(DATA, f"{key}.md")
        if not os.path.exists(md): continue
        try: evs = importlib.import_module(key).parse(open(md, errors="ignore").read(), today)
        except Exception as ex: status[key + "_detail"] = f"error {str(ex)[:60]}"; continue
        ddir = os.path.join(DATA, "detail", key)
        shutil.rmtree(ddir, ignore_errors=True); os.makedirs(ddir, exist_ok=True)
        todo = [e for e in evs if e.get("u") and (not e.get("eh") or not e.get("p") or not e.get("h"))
                and e.get("d", "") <= (today + datetime.timedelta(days=45)).isoformat()]
        urls = list(dict.fromkeys(e["u"] for e in todo))[:_detail.MAX]
        got = 0
        for u in urls:
            r = subprocess.run(["curl", "-sS", "-L", "-m", "30", "-A", UA, "-o", os.path.join(ddir, _detail.fname(u)), "-w", "%{http_code}", u], capture_output=True, text=True)
            if r.stdout.strip() == "200": got += 1
            time.sleep(_detail.PAUSE.get(key, 1))
        status[key + "_detail"] = f"ok ({got} pages)"


def main():
    os.makedirs(DATA, exist_ok=True)
    today = datetime.date.today()
    want = set(sys.argv[1:])
    pages = dict(PAGES); pages.update(cavia_urls(today))
    if want: pages = {k: v for k, v in pages.items() if k in want or (k.startswith("cavia") and "cavia" in want)}
    status = {}
    if pages: asyncio.run(render_all(pages, status))
    if not want or "theaternl" in want: asyncio.run(render_theaternl(status))
    if not want or "ruigoord" in want: fetch_ruigoord(status)
    if not want or "radar" in want: fetch_radar(status)
    if not want or "iamsterdam" in want: fetch_iamsterdam(status)
    if not want or "ade" in want: fetch_ade(status, today)
    if not want or "cinemas" in want: fetch_cinemas(status, today)
    fetch_extras(status, today, want)
    fetch_details(status, today, want)
    json.dump({"fetched": today.isoformat(), "status": status}, open(os.path.join(DATA, "fetch_status.json"), "w"), indent=1)
    for k in sorted(status): print(f"{k:22} {status[k]}")

if __name__ == "__main__":
    main()
