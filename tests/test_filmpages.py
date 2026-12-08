"""Tests for filmpages.py: reading Filmladder and cinema pages, the same-blurb filter and the language rule.

Run:  python3 -m unittest discover -s tests
"""
import datetime, os, sys, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, ".."))
import filmpages as fp   # noqa: E402

TODAY = datetime.date(2026, 12, 8)
SYN = "Een lange beschrijving van de film, met genoeg woorden om als echte samenvatting te tellen voor de site en de lezer, ook op een telefoon."


class Readers(unittest.TestCase):
    def test_filmladder(self):
        r = ('<meta property="og:image" content="https://assets.filmladder.nl/p.jpg">'
             '<img alt="x - still" class="still" src="https://assets.filmladder.nl/s.jpg" />'
             '<p class="synopsis" itemprop="description">In deel 1 &amp; meer.</p>')
        self.assertEqual(fp.read_filmladder(r), {"d": "In deel 1 & meer.", "ps": "https://assets.filmladder.nl/p.jpg", "st": "https://assets.filmladder.nl/s.jpg"})

    def test_filmhallen_cast_gap(self):
        r = f'<meta property="og:description" content=" Jelle de Jonge Laura Bakker, John Buijsman     {SYN}">'
        self.assertEqual(fp.read_page(r)["d"], SYN)

    def test_paragraph_fallback_and_one_trailer(self):
        r = f'<footer><p>{SYN} ©</p></footer><p>Kort.</p><p>{SYN}</p><iframe src="https://www.youtube.com/embed/abcdefghijk"></iframe>'
        self.assertEqual(fp.read_page(r), {"d": SYN, "y": "abcdefghijk"})
        two = r + '<iframe src="https://www.youtube.com/embed/zyxwvutsrqp"></iframe>'
        self.assertNotIn("y", fp.read_page(two))

    def test_sentence_space(self):
        self.assertEqual(fp._clean("groot doek!Is het"), "groot doek! Is het")


class Enrich(unittest.TestCase):
    def run_it(self, events, pages):
        cache = {"_pages": {u: {**c, "tried": "2026-12-08"} for u, c in pages.items()}}
        done = []
        fp.enrich(events, cache, TODAY, fetch=False, translate=lambda items: [i.update(b="EN " + i["b"]) or done.append(1) for i in items])
        return done

    def test_same_blurb_dropped_and_filmladder_shared(self):
        ev = [{"t": "Fleabag", "c": "film", "d": "2026-12-10", "s": "filmladder", "u": "x", "fl": "fleabag-2026", "nl": 1},
              {"t": "NT Live 2026 – Fleabag", "c": "film", "d": "2026-12-10", "s": "hyena", "u": "https://h.nl/a"},
              {"t": "Film A", "c": "film", "d": "2026-12-10", "s": "eye", "u": "https://e.nl/a"},
              {"t": "Film B", "c": "film", "d": "2026-12-10", "s": "eye", "u": "https://e.nl/b"}]
        self.run_it(ev, {fp.FL + "fleabag-2026": {"d": SYN}, "https://e.nl/a": {"d": "Welkom bij het filmmuseum. " * 4}, "https://e.nl/b": {"d": "Welkom bij het filmmuseum. " * 4}})
        self.assertTrue(ev[0]["sy"].startswith("Een lange") and ev[1]["sy"].startswith("Een lange"))
        self.assertNotIn("sy", ev[2]); self.assertNotIn("sy", ev[3])
        self.assertNotIn("fl", ev[0])

    def test_dutch_to_english_only_when_english_friendly(self):
        ev = [{"t": "A", "c": "film", "d": "2026-12-10", "s": "eye", "u": "https://e.nl/a", "ef": 1},
              {"t": "B", "c": "film", "d": "2026-12-10", "s": "eye", "u": "https://e.nl/b", "nl": 1}]
        self.run_it(ev, {"https://e.nl/a": {"d": SYN}, "https://e.nl/b": {"d": SYN + " Nog meer."}})
        self.assertTrue(ev[0]["sy"].startswith("EN "))
        self.assertTrue(ev[1]["sy"].startswith("Een lange"))


if __name__ == "__main__":
    unittest.main()
