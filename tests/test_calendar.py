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

    def test_thirty_days_and_stories(self):
        calendar = load_calendar()
        self.assertEqual(len(calendar["posts"]), 90)
        self.assertEqual(len(calendar["stories"]), 150)
        self.assertEqual(len({post["topic"] for post in calendar["posts"]}), 90)


if __name__ == "__main__":
    unittest.main()
