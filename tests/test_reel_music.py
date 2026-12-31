import hashlib
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from render_reel import load_tracks, track_for_day  # noqa: E402


class ReelMusicTests(unittest.TestCase):
    def test_tracks_are_cc0_and_rotate_by_day_index(self):
        tracks = load_tracks()
        self.assertGreaterEqual(len(tracks), 4)
        self.assertLessEqual(len(tracks), 6)
        licenses = (ROOT / "assets" / "music" / "LICENSES.md").read_text(encoding="utf-8")
        self.assertIn("https://creativecommons.org/publicdomain/zero/1.0/", licenses)
        for track in tracks:
            path = ROOT / "assets" / "music" / track["file"]
            self.assertTrue(path.is_file(), track["file"])
            digest = hashlib.sha256(path.read_bytes()).hexdigest()
            self.assertIn(track["title"], licenses)
            self.assertIn(digest, licenses)
            self.assertGreaterEqual(float(track["start"]), 0)

        self.assertEqual(track_for_day(0, tracks)["id"], tracks[0]["id"])
        self.assertEqual(track_for_day(1, tracks)["id"], tracks[1]["id"])
        self.assertEqual(track_for_day(len(tracks), tracks)["id"], tracks[0]["id"])
        self.assertEqual(track_for_day(len(tracks) + 2, tracks)["id"], tracks[2]["id"])

        calendar = json.loads((ROOT / "content" / "calendar.json").read_text(encoding="utf-8"))
        first = calendar["reels"][0]
        self.assertEqual(first["date"], "2026-12-31")
        self.assertEqual(track_for_day(0, tracks)["id"], "ukulele-song")


if __name__ == "__main__":
    unittest.main()
