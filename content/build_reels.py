#!/usr/bin/env python3
"""Add the daily reel list to content/calendar.json without changing posts or stories."""

from __future__ import annotations

import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CALENDAR = ROOT / "content" / "calendar.json"
MANIFEST = ROOT / "content" / "manifest.json"


def reel_caption(post: dict) -> str:
    first = post["caption"].strip().split("\n\n")[0].strip()
    tags = re.findall(r"#[\wÀ-ÿ]+", post["caption"])[:5]
    for extra in ("#casapratica", "#dicasdecasa", "#rotinadecasa"):
        if len(tags) >= 3:
            break
        if extra not in tags:
            tags.append(extra)
    return f"{first}\n\n{' '.join(tags)}\n\nSalve pra usar depois."


def build_reels(calendar: dict) -> list[dict]:
    reels = []
    for post in calendar["posts"]:
        if post.get("slot") != "12:30":
            continue
        date = post["date"]
        reels.append(
            {
                "id": f"{date}-reel-1800",
                "date": date,
                "slot": "18:00",
                "carousel_id": post["id"],
                "title": post["title"],
                "caption": reel_caption(post),
                "video": f"out/{date}/reel/reel.mp4",
                "cover": f"out/{date}/reel/cover.jpg",
            }
        )
    return reels


def main() -> None:
    calendar = json.loads(CALENDAR.read_text(encoding="utf-8"))
    posts_before = json.dumps(calendar["posts"], ensure_ascii=False, sort_keys=True)
    stories_before = json.dumps(calendar["stories"], ensure_ascii=False, sort_keys=True)
    calendar["reels"] = build_reels(calendar)
    if json.dumps(calendar["posts"], ensure_ascii=False, sort_keys=True) != posts_before:
        raise SystemExit("posts mudaram ao gerar reels")
    if json.dumps(calendar["stories"], ensure_ascii=False, sort_keys=True) != stories_before:
        raise SystemExit("stories mudaram ao gerar reels")
    CALENDAR.write_text(json.dumps(calendar, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
    manifest["reels"] = [
        {"id": reel["id"], "video": reel["video"], "cover": reel["cover"]}
        for reel in calendar["reels"]
    ]
    MANIFEST.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"escreveu {len(calendar['reels'])} reels")


if __name__ == "__main__":
    main()
