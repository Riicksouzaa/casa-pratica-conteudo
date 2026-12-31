#!/usr/bin/env python3
"""Publish the feed post or story whose slot is due in America/Sao_Paulo.

No model calls. Intended for cron. Refuses to publish unless POSTING_ENABLED=1.
"""

from __future__ import annotations

import argparse
import os
import subprocess
import sys
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[1]
# Carousel, then promo story a few minutes later, plus two tip stories.
FEED_SLOTS = ("07:30", "12:30", "19:30")
STORY_SLOTS = ("07:35", "10:00", "12:35", "19:35", "21:30")
TZ = ZoneInfo("America/Sao_Paulo")


def current_slot(now: datetime, slots: tuple[str, ...], grace_minutes: int) -> str | None:
    minutes = now.hour * 60 + now.minute
    for slot in slots:
        hour, minute = map(int, slot.split(":"))
        start = hour * 60 + minute
        if start <= minutes <= start + grace_minutes:
            return slot
    return None


def run(command: list[str]) -> None:
    subprocess.run(command, check=True, cwd=ROOT)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--grace-minutes", type=int, default=20)
    parser.add_argument("--feed", choices=FEED_SLOTS, help="Publica este carrossel, sem olhar o relógio")
    parser.add_argument("--story", choices=STORY_SLOTS, help="Publica este story, sem olhar o relógio")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--facebook", action="store_true")
    args = parser.parse_args()

    if os.environ.get("POSTING_ENABLED") != "1" and not args.dry_run:
        raise SystemExit("Postagem desligada. Defina POSTING_ENABLED=1 só depois de revisar as credenciais.")

    now = datetime.now(TZ)
    date = now.date().isoformat()
    if args.feed or args.story:
        feed_slot = args.feed
        story_slot = args.story
    else:
        feed_slot = current_slot(now, FEED_SLOTS, args.grace_minutes)
        story_slot = current_slot(now, STORY_SLOTS, args.grace_minutes)
        if feed_slot and story_slot:
            raise SystemExit("Dois horários coincidiram. Passe --feed ou --story no cron.")
        if not feed_slot and not story_slot:
            print(f"Nenhum horário devido em {now.isoformat()}")
            return

    if feed_slot:
        run([sys.executable, str(ROOT / "render.py"), "--date", date, "--slot", feed_slot])
        run([sys.executable, str(ROOT / "scripts" / "stage_public.py")])
        command = [sys.executable, str(ROOT / "post.py"), "--date", date, "--slot", feed_slot]
        if args.facebook:
            command.append("--facebook")
    else:
        run([sys.executable, str(ROOT / "render.py"), "--stories", "--date", date, "--slot", story_slot])
        run([sys.executable, str(ROOT / "scripts" / "stage_public.py")])
        command = [sys.executable, str(ROOT / "post.py"), "--stories", "--date", date, "--slot", story_slot]

    if args.dry_run:
        command.append("--dry-run")
    run(command)


if __name__ == "__main__":
    main()
