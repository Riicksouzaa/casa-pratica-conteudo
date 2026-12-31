import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))

import due_post  # noqa: E402
from post import access_token, public_url  # noqa: E402


class DuePostTests(unittest.TestCase):
    def test_public_url_joins_base_and_relative_path(self):
        url = public_url("https://raw.githubusercontent.com/example/repo/main/out/", "2026-12-31/1230/slide_01.jpg")
        self.assertEqual(url, "https://raw.githubusercontent.com/example/repo/main/out/2026-12-31/1230/slide_01.jpg")

    def test_token_file(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "token.txt"
            path.write_text("token-from-file\n", encoding="utf-8")
            old_token = os.environ.pop("META_ACCESS_TOKEN", None)
            old_file = os.environ.get("META_ACCESS_TOKEN_FILE")
            os.environ["META_ACCESS_TOKEN_FILE"] = str(path)
            try:
                self.assertEqual(access_token(), "token-from-file")
            finally:
                if old_token is None:
                    os.environ.pop("META_ACCESS_TOKEN", None)
                else:
                    os.environ["META_ACCESS_TOKEN"] = old_token
                if old_file is None:
                    os.environ.pop("META_ACCESS_TOKEN_FILE", None)
                else:
                    os.environ["META_ACCESS_TOKEN_FILE"] = old_file

    def test_late_item_is_skipped_and_future_item_waits(self):
        calendar = {
            "posts": [
                {
                    "id": "late",
                    "date": "2026-12-31",
                    "slot": "12:30",
                    "title": "Atrasado",
                }
            ],
            "stories": [
                {
                    "id": "future",
                    "date": "2026-12-31",
                    "slot": "21:30",
                    "kind": "tip",
                    "title": "Ainda não",
                }
            ],
        }
        items = due_post.queue(calendar)
        now = due_post.scheduled_at(calendar["posts"][0]).replace(hour=14, minute=10)
        late = now - due_post.scheduled_at(items[0])
        self.assertGreater(late, due_post.LATE_LIMIT)
        self.assertGreater(due_post.scheduled_at(items[1]), now)

        with tempfile.TemporaryDirectory() as folder:
            log_path = Path(folder) / "posted-log.json"
            log = {"posts": {}}
            item = items[0]
            log["posts"][item["id"]] = {
                "instagram": {"status": "skipped", "reason": "late"}
            }
            due_post.save_log(log_path, log)
            loaded = json.loads(log_path.read_text(encoding="utf-8"))
            self.assertTrue(due_post.already_logged(loaded, item))


if __name__ == "__main__":
    unittest.main()
