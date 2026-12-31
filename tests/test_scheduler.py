import contextlib
import io
import json
import os
import sys
import unittest
from datetime import datetime, timedelta
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))
import scheduler
from due_post import TZ, channel_for, queue, scheduled_at


class SchedulerTests(unittest.TestCase):
    def test_two_days_publish_each_item_once_on_time(self):
        calendar = json.loads((ROOT / "content/calendar.json").read_text())
        days = {"2027-01-01", "2027-01-02"}
        calendar = {k: ([x for x in v if x["date"] in days] if k in ("posts", "stories", "reels") else v)
                    for k, v in calendar.items()}
        log = {"posts": {}}
        clock = [datetime(2026, 12, 31, 23, 0, tzinfo=TZ)]
        outputs = {}
        published = []
        chain = []

        def advance(seconds):
            clock[0] += timedelta(seconds=seconds)

        def output(**kw):
            outputs.update(kw)

        def dispatch(workflow, inputs=None):
            if workflow == "scheduler.yml":
                chain.append(inputs)
                return 2
            for item in queue(calendar):
                when = scheduled_at(item)
                entry = log["posts"].get(item["id"], {})
                if when <= clock[0] and not entry:
                    published.append((item["id"], clock[0], when))
                    log["posts"][item["id"]] = {channel_for(item): {"status": "published"}}
            advance(60)
            return 1

        def sleep_until(target):
            if target > clock[0]:
                clock[0] = target

        cycles = 0
        with contextlib.ExitStack() as stack:
            for name, value in {
                "now_utc": lambda: clock[0],
                "state": lambda: (calendar, log),
                "enabled": lambda: True,
                "active_runs": lambda workflow: [],
                "output": output,
                "dispatch": dispatch,
                "wait_publisher": lambda *a, **k: None,
                "sleep_until": sleep_until,
            }.items():
                stack.enter_context(patch.object(scheduler, name, value))
            stack.enter_context(patch.dict(os.environ, {"GITHUB_RUN_ID": "10", "PARENT_RUN": "", "PROBE": "false"}))
            stack.enter_context(contextlib.redirect_stdout(io.StringIO()))
            while cycles < 100:
                outputs.clear()
                chain.clear()
                scheduler.plan()
                if outputs.get("go") != "1":
                    break
                cycles += 1
                advance(30)
                if outputs.get("environment"):
                    advance(int(outputs["environment"].split("-")[-1]) * 60)
                    advance(15)
                with patch.dict(os.environ, {"MODE": outputs["mode"]}):
                    scheduler.tick()
                self.assertEqual(len(chain), 1)

        self.assertLess(cycles, 100)
        expected = sorted(item["id"] for item in queue(calendar))
        self.assertEqual(sorted(p[0] for p in published), expected)
        for item_id, actual, when in published:
            self.assertGreaterEqual(actual, when, item_id)
            self.assertLessEqual(actual - when, timedelta(minutes=3), item_id)
        print(f"\nSimulation: {cycles} cycles for {len(published)} posts over two days.")

    def test_wait_never_passes_target(self):
        for seconds in range(0, 12 * 3600, 17):
            wait = scheduler.choose_wait(seconds)
            if wait:
                self.assertLessEqual(wait * 60 + scheduler.MARGIN, seconds)

    def test_expired_and_logged_items_are_not_due(self):
        now = datetime(2027, 1, 1, 12, 0, tzinfo=TZ)
        calendar = {"posts": [
            {"id": "old", "date": "2027-01-01", "slot": "07:30"},
            {"id": "future", "date": "2027-01-01", "slot": "12:30"},
        ]}
        due, future = scheduler.pending(calendar, {"posts": {}}, now)
        self.assertEqual(due, [])
        self.assertEqual(len(future), 1)


if __name__ == "__main__":
    unittest.main()
