#!/usr/bin/env python3
"""Copy rendered images, keeping the same relative paths as out/."""

from __future__ import annotations

import argparse
import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def copy_listed(calendar_path: Path, out_root: Path, host_root: Path) -> int:
    import json

    calendar = json.loads(calendar_path.read_text(encoding="utf-8"))
    relatives = []
    for post in calendar["posts"]:
        relatives.extend(post.get("images") or [])
        relatives.extend(post.get("publish_images") or [])
    for story in calendar.get("stories") or []:
        relatives.extend(story.get("images") or [])
        relatives.extend(story.get("publish_images") or [])
    count = 0
    for relative in relatives:
        source = out_root / relative
        if not source.is_file():
            raise SystemExit(f"Imagem ausente: {source}")
        dest = host_root / relative
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, dest)
        count += 1
    return count


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, default=ROOT / "out")
    parser.add_argument("--host", type=Path, default=ROOT / "host" / "media")
    parser.add_argument("--calendar", type=Path, default=ROOT / "content" / "calendar.json")
    args = parser.parse_args()
    if not args.out.exists():
        raise SystemExit("Nada renderizado em out/")
    count = copy_listed(args.calendar, args.out, args.host)
    print(f"{count} imagens em {args.host}")


if __name__ == "__main__":
    main()
