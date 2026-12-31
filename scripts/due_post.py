#!/usr/bin/env python3
"""Post calendar items that are due and not yet logged.

An item is due when its America/Sao_Paulo time is <= now. Items more than
90 minutes late are written to the log as skipped and are not published.
Refuses to publish unless POSTING_ENABLED=1. --dry-run never calls the API
and never writes the log.
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from casa_pipeline.calendar import DEFAULT_CALENDAR, load_calendar  # noqa: E402

TZ = ZoneInfo("America/Sao_Paulo")
LATE_LIMIT = timedelta(minutes=90)
DEFAULT_LOG = ROOT / "data" / "posted-log.json"


def load_log(path: Path) -> dict:
    if not path.exists():
        return {"posts": {}}
    with path.open(encoding="utf-8") as handle:
        data = json.load(handle)
    data.setdefault("posts", {})
    return data


def save_log(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    tmp.replace(path)


def scheduled_at(item: dict) -> datetime:
    hour, minute = map(int, item["slot"].split(":"))
    year, month, day = map(int, item["date"].split("-"))
    return datetime(year, month, day, hour, minute, tzinfo=TZ)


def channel_for(item: dict) -> str:
    if item.get("item_type") == "reel" or item.get("video"):
        return "instagram_reel"
    return "instagram_story" if item.get("kind") in {"promo", "tip"} else "instagram"


def already_logged(log: dict, item: dict) -> bool:
    entry = log["posts"].get(item["id"]) or {}
    status = (entry.get(channel_for(item)) or {}).get("status")
    return status in {"published", "skipped"}


def queue(calendar: dict) -> list[dict]:
    items = []
    for post in calendar["posts"]:
        items.append({**post, "item_type": "carousel"})
    for story in calendar.get("stories") or []:
        items.append({**story, "item_type": "story"})
    for reel in calendar.get("reels") or []:
        items.append({**reel, "item_type": "reel"})
    items.sort(key=lambda item: (scheduled_at(item), item["id"]))
    return items


def run_post(item: dict, dry_run: bool, facebook: bool) -> None:
    command = [sys.executable, str(ROOT / "post.py"), "--id", item["id"]]
    if item["item_type"] == "story":
        command.append("--stories")
    if item["item_type"] == "reel":
        command.append("--reels")
    if facebook and item["item_type"] == "carousel":
        command.append("--facebook")
    if dry_run:
        command.append("--dry-run")
    subprocess.run(command, check=True, cwd=ROOT)


def main() -> None:
    parser = argparse.ArgumentParser(description="Publica o que já está no horário e ainda não foi registrado.")
    parser.add_argument("--calendar", type=Path, default=DEFAULT_CALENDAR)
    parser.add_argument("--log", type=Path, default=DEFAULT_LOG)
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--facebook", action="store_true")
    parser.add_argument("--now", help="Horário ISO com fuso, só para teste. O padrão é agora em America/Sao_Paulo.")
    args = parser.parse_args()

    if os.environ.get("POSTING_ENABLED") != "1" and not args.dry_run:
        raise SystemExit("Postagem desligada. Defina POSTING_ENABLED=1 só depois de revisar as credenciais.")

    now = datetime.fromisoformat(args.now).astimezone(TZ) if args.now else datetime.now(TZ)
    calendar = load_calendar(args.calendar)
    log = load_log(args.log)
    due = 0
    skipped = 0

    for item in queue(calendar):
        when = scheduled_at(item)
        if when > now:
            continue
        # Reload before each decision so a second runner can see a log the other just wrote.
        log = load_log(args.log)
        if already_logged(log, item):
            continue
        late = now - when
        if late > LATE_LIMIT:
            skipped += 1
            print(f"SKIP {item['date']} {item['slot']} {item['item_type']} {item['id']} atrasado {int(late.total_seconds() // 60)} min")
            if not args.dry_run:
                log = load_log(args.log)
                if already_logged(log, item):
                    continue
                entry = log["posts"].setdefault(item["id"], {})
                entry[channel_for(item)] = {
                    "status": "skipped",
                    "reason": "late",
                    "scheduled": when.isoformat(),
                    "at": now.isoformat(),
                }
                save_log(args.log, log)
            continue
        log = load_log(args.log)
        if already_logged(log, item):
            print(f"SKIP {item['date']} {item['slot']} {item['item_type']} {item['id']} já registrado")
            continue
        due += 1
        print(f"DUE {item['date']} {item['slot']} {item['item_type']} {item['id']} {item['title']}")
        run_post(item, args.dry_run, args.facebook)
        log = load_log(args.log)

    if due == 0 and skipped == 0:
        print(f"Nada devido em {now.isoformat()}")
    else:
        print(f"{due} devido(s), {skipped} pulado(s) por atraso")


if __name__ == "__main__":
    main()
