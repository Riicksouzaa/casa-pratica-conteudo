import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from casa_pipeline.calendar import load_calendar
from casa_pipeline.validate import validate_calendar


class CalendarTests(unittest.TestCase):
    def test_calendar_rules(self):
        errors = validate_calendar(load_calendar())
        self.assertEqual(errors, [])

    def test_queue_starts_today_and_keeps_order(self):
        calendar = load_calendar()
        self.assertEqual(len(calendar["posts"]), 90)
        self.assertEqual(len(calendar["stories"]), 150)
        self.assertEqual(len({post["topic"] for post in calendar["posts"]}), 90)

        first = calendar["posts"][0]
        self.assertEqual(first["date"], "2026-12-31")
        self.assertEqual(first["slot"], "12:30")
        self.assertEqual(first["title"], "Fogão engordurado antes do almoço")
        self.assertEqual(first["publish_images"][0], "2026-12-31/1230/slide_01.jpg")

        second = calendar["posts"][1]
        self.assertEqual((second["date"], second["slot"]), ("2026-12-31", "19:30"))
        self.assertEqual(second["title"], "O que vai em cada prateleira da geladeira")

        third = calendar["posts"][2]
        self.assertEqual((third["date"], third["slot"]), ("2027-01-01", "07:30"))
        self.assertEqual(third["title"], "Deixe a cozinha pronta para amanhã")

        stories = {(story["date"], story["slot"]): story for story in calendar["stories"]}
        self.assertNotIn(("2026-12-31", "07:35"), stories)
        self.assertNotIn(("2026-12-31", "10:00"), stories)
        self.assertEqual(stories[("2026-12-31", "12:35")]["title"], first["title"])
        self.assertEqual(stories[("2026-12-31", "21:30")]["title"], "Rodo no box")
        self.assertEqual(stories[("2026-12-31", "12:35")]["publish_images"], ["2026-12-31/stories/1235/story.jpg"])


if __name__ == "__main__":
    unittest.main()
