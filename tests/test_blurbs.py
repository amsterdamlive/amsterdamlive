import datetime, os, tempfile, unittest
import blurbs

PAGE = '<meta name="description" content="%s">'


class Blurbs(unittest.TestCase):
    def test_tidy(self):
        self.assertEqual(blurbs.tidy("On Friday, Band will perform at Paradiso in Amsterdam. Click here for more info."), "")
        self.assertTrue(blurbs.tidy("Wednesday, Dec 16, 2026 @ 7:00 pm - 8:30 pm - A weekly hour where groups meet and help you out.").startswith("A weekly"))
        self.assertIn("rhythms A musical", blurbs.tidy("Brazilian and jazz rhythmsA musical evening to warm the soul."))
        self.assertLessEqual(len(blurbs.tidy("word " * 200)), blurbs.LENGTH + 1)

    def test_fill(self):
        ev = [{"t": "A", "d": "2026-12-20", "s": "x", "c": "music", "u": "https://a.nl/1"},
              {"t": "B", "d": "2026-12-20", "s": "x", "c": "music", "u": "https://a.nl/2", "b": "kept"}]
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "c.json"); asked = []
            get = lambda u: asked.append(u) or PAGE % "An evening of new songs from three local writers."
            blurbs.fill(ev, datetime.date(2026, 12, 16), path, get)
            blurbs.fill(ev, datetime.date(2026, 12, 16), path, get)
        self.assertEqual(asked, ["https://a.nl/1"])
        self.assertTrue(ev[0]["x"].startswith("An evening"))
        self.assertNotIn("x", ev[1])


if __name__ == "__main__":
    unittest.main()
