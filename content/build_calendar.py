#!/usr/bin/env python3
"""Write content/calendar.json from the frozen copy in this folder.

This script does not call a model. Edit the copy files, then run it again.
"""

from __future__ import annotations

import json
import sys
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from carousel_copy import POSTS  # noqa: E402
from tip_copy import TIPS  # noqa: E402

START = date(2027, 1, 1)
SLOTS = ("07:30", "12:30", "19:30")
FORMATS = {"07:30": "quick_win", "12:30": "guia", "19:30": "rotina"}
PILLARS = ("limpeza", "organizacao", "cozinha", "lavanderia", "economia", "manutencao")
PROMO = {"07:30": "07:35", "12:30": "12:35", "19:30": "19:35"}
TIP_SLOTS = ("10:00", "21:30")

CTA = {
    "heading": "Salve pra usar depois",
    "body": "Siga @casapraticautilidade para mais guias práticos de casa.",
}


def main() -> None:
    if len(POSTS) != 90:
        raise SystemExit(f"esperado 90 carrosséis, veio {len(POSTS)}")
    if len(TIPS) != 60:
        raise SystemExit(f"esperado 60 dicas, veio {len(TIPS)}")

    posts = []
    for index, raw in enumerate(POSTS):
        day = START + timedelta(days=index // 3)
        slot = SLOTS[index % 3]
        pillar = PILLARS[index % 6]
        if raw["pillar"] != pillar:
            raise SystemExit(f"post {index}: pilar {raw['pillar']} deveria ser {pillar}")
        post_id = f"{day.isoformat()}-{slot.replace(':', '')}"
        posts.append(
            {
                "id": post_id,
                "date": day.isoformat(),
                "slot": slot,
                "pillar": pillar,
                "format": FORMATS[slot],
                "topic": raw["topic"],
                "title": raw["title"],
                "slides": raw["slides"],
                "cta": CTA,
                "caption": raw["caption"],
                "alt_text": raw["alt_text"],
            }
        )

    stories = []
    tip_index = 0
    for day_offset in range(30):
        day = START + timedelta(days=day_offset)
        day_posts = [post for post in posts if post["date"] == day.isoformat()]
        for post in day_posts:
            promo_slot = PROMO[post["slot"]]
            stories.append(
                {
                    "id": f"{day.isoformat()}-promo-{promo_slot.replace(':', '')}",
                    "date": day.isoformat(),
                    "slot": promo_slot,
                    "kind": "promo",
                    "carousel_id": post["id"],
                    "label": "Post novo no feed",
                    "title": post["title"],
                    "alt_text": (
                        f"Story da Casa Prática com o aviso Post novo no feed e o título {post['title']}."
                    ),
                }
            )
        for slot in TIP_SLOTS:
            tip = TIPS[tip_index]
            tip_index += 1
            stories.append(
                {
                    "id": f"{day.isoformat()}-tip-{slot.replace(':', '')}",
                    "date": day.isoformat(),
                    "slot": slot,
                    "kind": "tip",
                    "pillar": tip["pillar"],
                    "topic": tip["topic"],
                    "title": tip["title"],
                    "body": tip["body"],
                    "safety": tip.get("safety"),
                    "alt_text": tip["alt_text"],
                }
            )

    stories.sort(key=lambda item: (item["date"], item["slot"]))
    calendar = {
        "brand": "Casa Prática Utilidades",
        "handle": "@casapraticautilidade",
        "timezone": "America/Sao_Paulo",
        "feed_slots": list(SLOTS),
        "story_slots": ["07:35", "10:00", "12:35", "19:35", "21:30"],
        "posts": posts,
        "stories": stories,
    }
    dest = Path(__file__).resolve().parent / "calendar.json"
    dest.write_text(json.dumps(calendar, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"escreveu {dest} com {len(posts)} posts e {len(stories)} stories")


if __name__ == "__main__":
    main()
