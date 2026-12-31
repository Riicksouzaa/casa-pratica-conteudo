#!/usr/bin/env python3
"""Write content/calendar.json from the frozen copy in this folder.

This script does not call a model. Edit the copy files, then run it again.
The queue starts on 2026-12-31 at the first slot still ahead that morning:
carousel 12:30, promo 12:35. Earlier slots that day stay empty.
"""

from __future__ import annotations

import json
import sys
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from build_reels import build_reels  # noqa: E402
from carousel_copy import POSTS  # noqa: E402
from tip_copy import TIPS  # noqa: E402
from casa_pipeline.calendar import carousel_image_paths, story_image_path  # noqa: E402

START = date(2026, 12, 31)
# 07:30, 07:35 and 10:00 on the start date are already past.
FIRST_CAROUSEL_SLOT = "12:30"
FIRST_PROMO_SLOT = "12:35"
FIRST_TIP_SLOT = "21:30"
SLOTS = ("07:30", "12:30", "19:30")
FORMATS = {"07:30": "quick_win", "12:30": "guia", "19:30": "rotina"}
PILLARS = ("limpeza", "organizacao", "cozinha", "lavanderia", "economia", "manutencao")
PROMO_SLOTS = ("07:35", "12:35", "19:35")
TIP_SLOTS = ("10:00", "21:30")
PROMO_FOR = {"07:30": "07:35", "12:30": "12:35", "19:30": "19:35"}

CTA = {
    "heading": "Salve pra usar depois",
    "body": "Siga @casapraticautilidade para mais guias práticos de casa.",
}


def slot_queue(start: date, slots: tuple[str, ...], first_slot: str, count: int) -> list[tuple[str, str]]:
    """Next free slots of one type, in order, skipping anything before first_slot on the start date."""
    chosen: list[tuple[str, str]] = []
    day = start
    started = False
    while len(chosen) < count:
        for slot in slots:
            if not started:
                if day == start and slot != first_slot:
                    continue
                started = True
            chosen.append((day.isoformat(), slot))
            if len(chosen) == count:
                return chosen
        day += timedelta(days=1)
    return chosen


def main() -> None:
    if len(POSTS) != 90:
        raise SystemExit(f"esperado 90 carrosséis, veio {len(POSTS)}")
    if len(TIPS) != 60:
        raise SystemExit(f"esperado 60 dicas, veio {len(TIPS)}")

    carousel_slots = slot_queue(START, SLOTS, FIRST_CAROUSEL_SLOT, len(POSTS))
    promo_slots = slot_queue(START, PROMO_SLOTS, FIRST_PROMO_SLOT, len(POSTS))
    tip_slots = slot_queue(START, TIP_SLOTS, FIRST_TIP_SLOT, len(TIPS))

    posts = []
    for index, raw in enumerate(POSTS):
        day, slot = carousel_slots[index]
        pillar = PILLARS[index % 6]
        if raw["pillar"] != pillar:
            raise SystemExit(f"post {index}: pilar {raw['pillar']} deveria ser {pillar}")
        original_slot = SLOTS[index % 3]
        post = {
            "id": f"{day}-{slot.replace(':', '')}",
            "date": day,
            "slot": slot,
            "pillar": pillar,
            "format": FORMATS[original_slot],
            "topic": raw["topic"],
            "title": raw["title"],
            "slides": raw["slides"],
            "cta": CTA,
            "caption": raw["caption"],
            "alt_text": raw["alt_text"],
        }
        post["images"] = carousel_image_paths(post, "png")
        post["publish_images"] = carousel_image_paths(post, "jpg")
        posts.append(post)

    stories = []
    for index, post in enumerate(posts):
        day, slot = promo_slots[index]
        expected = PROMO_FOR[post["slot"]]
        if slot != expected or day != post["date"]:
            raise SystemExit(f"promo {index} caiu em {day} {slot}, esperado {post['date']} {expected}")
        story = {
            "id": f"{day}-promo-{slot.replace(':', '')}",
            "date": day,
            "slot": slot,
            "kind": "promo",
            "carousel_id": post["id"],
            "label": "Post novo no feed",
            "title": post["title"],
            "alt_text": (
                f"Story da Casa Prática com o aviso Post novo no feed e o título {post['title']}."
            ),
        }
        story["images"] = [story_image_path(story, "png")]
        story["publish_images"] = [story_image_path(story, "jpg")]
        stories.append(story)

    for index, tip in enumerate(TIPS):
        day, slot = tip_slots[index]
        story = {
            "id": f"{day}-tip-{slot.replace(':', '')}",
            "date": day,
            "slot": slot,
            "kind": "tip",
            "pillar": tip["pillar"],
            "topic": tip["topic"],
            "title": tip["title"],
            "body": tip["body"],
            "safety": tip.get("safety"),
            "alt_text": tip["alt_text"],
        }
        story["images"] = [story_image_path(story, "png")]
        story["publish_images"] = [story_image_path(story, "jpg")]
        stories.append(story)

    stories.sort(key=lambda item: (item["date"], item["slot"]))
    calendar = {
        "brand": "Casa Prática Utilidades",
        "handle": "@casapraticautilidade",
        "timezone": "America/Sao_Paulo",
        "starts_on": START.isoformat(),
        "feed_slots": list(SLOTS),
        "story_slots": ["07:35", "10:00", "12:35", "19:35", "21:30"],
        "posts": posts,
        "stories": stories,
        "reel_slot": "18:00",
        "reels": [],
    }
    calendar["reels"] = build_reels(calendar)
    dest = Path(__file__).resolve().parent / "calendar.json"
    dest.write_text(json.dumps(calendar, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    manifest = {
        "output_root": "out",
        "images": [path for post in posts for path in post["images"]]
        + [path for story in stories for path in story["images"]],
        "publish_images": [path for post in posts for path in post["publish_images"]]
        + [path for story in stories for path in story["publish_images"]],
        "reels": [
            {"id": reel["id"], "video": reel["video"], "cover": reel["cover"]}
            for reel in calendar["reels"]
        ],
    }
    manifest_path = Path(__file__).resolve().parent / "manifest.json"
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"escreveu {dest} com {len(posts)} posts, {len(stories)} stories e {len(calendar['reels'])} reels")
    print(f"escreveu {manifest_path} com {len(manifest['images'])} PNG e {len(manifest['publish_images'])} JPEG")


if __name__ == "__main__":
    main()
