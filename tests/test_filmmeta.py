"""Tests for the looser TMDB match (tm9), with fake TMDB answers (no key needed).

Run:  python3 -m unittest discover -s tests
"""
import datetime, os, sys, unittest, urllib.parse

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, ".."))
import filmmeta   # noqa: E402

TODAY = datetime.date(2026, 12, 8)


def fake(search, details=None, alts=None):
    """search: {query: [results]}. Details: a minimal film with an overview."""
    def get(url, headers=()):
        u = urllib.parse.urlparse(url)
        if u.path.endswith("/search/movie"):
            q = urllib.parse.parse_qs(u.query)["query"][0]
            return {"results": search.get(q, [])}
        if u.path.endswith("/alternative_titles"):
            mid = int(u.path.split("/")[-2])
            return {"titles": [{"title": t} for t in (alts or {}).get(mid, [])]}
        mid = int(u.path.rsplit("/", 1)[1])
        d = (details or {}).get(mid, {})
        return {"id": mid, "release_date": d.get("release_date", ""), "overview": d.get("overview", "x"), "runtime": d.get("runtime")}
    return get


class LooseMatch(unittest.TestCase):
    def setUp(self):
        self._get, self._sleep = filmmeta._get, filmmeta.time.sleep
        filmmeta.time.sleep = lambda s: None

    def tearDown(self):
        filmmeta._get, filmmeta.time.sleep = self._get, self._sleep

    def run_it(self, title, search, year=None, details=None, alts=None, loose=True):
        filmmeta._get = fake(search, details, alts)
        m = filmmeta.from_tmdb(title, "k", year, loose=loose, today=TODAY)
        return m and m["tmid"]

    def test_leading_the(self):
        s = {"Lord of the Rings: The Fellowship of the Ring": [{"id": 120, "title": "The Lord of the Rings: The Fellowship of the Ring", "release_date": "2001-12-18"}]}
        self.assertEqual(self.run_it("Lord of the Rings: The Fellowship of the Ring", s), 120)
        self.assertIsNone(self.run_it("Lord of the Rings: The Fellowship of the Ring", s, loose=False))

    def test_year_in_brackets(self):
        s = {"The Hole": [{"id": 9, "title": "The Hole", "release_date": "2009-01-01"}, {"id": 10, "title": "The Hole", "release_date": "1998-05-01"}]}
        self.assertEqual(self.run_it("The Hole (1998)", s), 10)

    def test_subtitle_only_top_result_in_year(self):
        s = {"Dune: Part One": [{"id": 438631, "title": "Dune", "release_date": "2021-09-15"}, {"id": 841, "title": "Dune", "release_date": "1984-12-14"}]}
        self.assertEqual(self.run_it("Dune: Part One", s, year=2020), 438631)
        self.assertIsNone(self.run_it("Dune: Part One", s))            # no year: never by subtitle alone
        self.assertIsNone(self.run_it("Dune: Part One", s, year=1990))  # wrong year

    def test_new_release_without_runtime(self):
        s = {"Spinoza": [{"id": 5, "title": "Spinoza", "release_date": "2026-11-26"}]}
        self.assertEqual(self.run_it("Spinoza", s, year=2026), 5)
        self.assertIsNone(self.run_it("Spinoza", s, year=2026, loose=False))

    def test_generic_title_prefers_recent(self):
        s = {"Hope": [{"id": 1, "title": "Hope", "release_date": "2013-01-01"}, {"id": 2, "title": "Hope", "release_date": "2025-06-01"}]}
        self.assertEqual(self.run_it("Hope", s), 2)

    def test_alternative_title(self):
        s = {"The Living Dead at the Manchester Morgue": [{"id": 77, "title": "Let Sleeping Corpses Lie", "release_date": "1974-11-28"}]}
        self.assertEqual(self.run_it("The Living Dead at the Manchester Morgue", s, alts={77: ["The Living Dead at the Manchester Morgue"]}), 77)
        self.assertIsNone(self.run_it("The Living Dead at the Manchester Morgue", s, alts={77: ["Non si deve profanare il sonno dei morti"]}))

    def test_programmes_never_match(self):
        s = {"SHORT": [{"id": 4, "title": "Short", "release_date": "2025-01-01"}], "Sneak Preview": [{"id": 6, "title": "Sneak Preview", "release_date": "2026-01-01"}]}
        self.assertIsNone(self.run_it("SHORT", s))
        self.assertIsNone(self.run_it("Sneak Preview", s))

    def test_no_wrong_film(self):
        s = {"Racing Johnny": [{"id": 3, "title": "Racing Stripes", "release_date": "2005-01-01"}]}
        self.assertIsNone(self.run_it("Racing Johnny", s))


if __name__ == "__main__":
    unittest.main()
