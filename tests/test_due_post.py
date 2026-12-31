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
from post import access_token, public_url, reel_container_params  # noqa: E402


class DuePostTests(unittest.TestCase):
    def test_public_url_joins_base_and_relative_path(self):
        url = public_url("https://raw.githubusercontent.com/example/repo/main/out/", "2026-12-31/1230/slide_01.jpg")
        self.assertEqual(url, "https://raw.githubusercontent.com/example/repo/main/out/2026-12-31/1230/slide_01.jpg")
        pages = public_url(
            "https://riicksouzaa.github.io/casa-pratica-conteudo/out",
            "out/2026-12-31/reel/reel.mp4",
        )
        self.assertEqual(pages, "https://riicksouzaa.github.io/casa-pratica-conteudo/out/2026-12-31/reel/reel.mp4")
        root = public_url(
            "https://riicksouzaa.github.io/casa-pratica-conteudo",
            "2026-12-31/1230/slide_01.jpg",
        )
        self.assertEqual(root, "https://riicksouzaa.github.io/casa-pratica-conteudo/out/2026-12-31/1230/slide_01.jpg")
        root_reel = public_url(
            "https://riicksouzaa.github.io/casa-pratica-conteudo/",
            "out/2026-12-31/reel/cover.jpg",
        )
        self.assertEqual(root_reel, "https://riicksouzaa.github.io/casa-pratica-conteudo/out/2026-12-31/reel/cover.jpg")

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

    def test_reel_queue_and_container_params(self):
        calendar = {
            "posts": [],
            "stories": [],
            "reels": [
                {
                    "id": "2026-12-31-reel-1800",
                    "date": "2026-12-31",
                    "slot": "18:00",
                    "title": "Fogão engordurado antes do almoço",
                    "caption": "Fogão engordurado pede pouco produto.\n\n#casapratica #cozinha #dicasdelimpeza\n\nSalve pra usar depois.",
                    "video": "out/2026-12-31/reel/reel.mp4",
                    "cover": "out/2026-12-31/reel/cover.jpg",
                }
            ],
        }
        items = due_post.queue(calendar)
        self.assertEqual(items[0]["item_type"], "reel")
        self.assertEqual(due_post.channel_for(items[0]), "instagram_reel")
        now = due_post.scheduled_at(items[0]).replace(hour=18, minute=5)
        self.assertLessEqual(due_post.scheduled_at(items[0]), now)
        self.assertLessEqual(now - due_post.scheduled_at(items[0]), due_post.LATE_LIMIT)

        params = reel_container_params(
            items[0],
            "https://example.test/out/2026-12-31/reel/reel.mp4",
            "https://example.test/out/2026-12-31/reel/cover.jpg",
        )
        self.assertEqual(params["media_type"], "REELS")
        self.assertEqual(params["share_to_feed"], "true")
        self.assertTrue(params["video_url"].endswith("/reel.mp4"))
        self.assertTrue(params["cover_url"].endswith("/cover.jpg"))
        self.assertIn("Salve pra usar depois.", params["caption"])

        late = now.replace(hour=19, minute=40)
        self.assertGreater(late - due_post.scheduled_at(items[0]), due_post.LATE_LIMIT)

    def test_seed_log_marks_today_as_already_posted(self):
        log = due_post.load_log(ROOT / "data" / "posted-log.json")
        carousel = {"id": "2026-12-31-1230", "item_type": "carousel"}
        story = {"id": "2026-12-31-promo-1235", "item_type": "story", "kind": "promo"}
        extra = log["posts"]["extra-2026-12-31-1045"]["instagram_story"]
        self.assertTrue(due_post.already_logged(log, carousel))
        self.assertTrue(due_post.already_logged(log, story))
        self.assertEqual(log["posts"]["2026-12-31-1230"]["instagram"]["media_id"], "18066554291549193")
        self.assertEqual(log["posts"]["2026-12-31-1230"]["instagram"]["status"], "published")
        self.assertEqual(extra["status"], "published")
        self.assertEqual(extra["media_id"], "18114831794261960")

    def test_recheck_sees_log_written_by_another_runner(self):
        item = {"id": "2026-12-31-reel-1800", "item_type": "reel", "video": "out/2026-12-31/reel/reel.mp4"}
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "posted-log.json"
            due_post.save_log(path, {"posts": {}})
            self.assertFalse(due_post.already_logged(due_post.load_log(path), item))
            due_post.save_log(
                path,
                {
                    "posts": {
                        "2026-12-31-reel-1800": {
                            "instagram_reel": {"status": "published", "media_id": "1"}
                        }
                    }
                },
            )
            self.assertTrue(due_post.already_logged(due_post.load_log(path), item))


if __name__ == "__main__":
    unittest.main()
