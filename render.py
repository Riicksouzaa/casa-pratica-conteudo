#!/usr/bin/env python3
"""Render calendar posts and stories. Same input, same pixels."""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

from PIL import Image
from playwright.sync_api import sync_playwright

from casa_pipeline.calendar import (
    DEFAULT_CALENDAR,
    PILLAR_LABELS,
    ROOT,
    SLOT_LABELS,
    find_post,
    find_story,
    load_calendar,
    slot_dir,
)
from casa_pipeline.validate import validate_calendar

CAROUSEL_TEMPLATE = ROOT / "templates" / "carousel.html"
STORY_TEMPLATE = ROOT / "templates" / "story.html"


def slide_payloads(post: dict) -> list[dict]:
    slides = post["slides"]
    total = 1 + len(slides) + 1
    payloads = [
        {
            "kind": "cover",
            "title": post["title"],
            "pillar": PILLAR_LABELS[post["pillar"]],
            "slotLabel": SLOT_LABELS[post["slot"]],
        }
    ]
    for step, slide in enumerate(slides, start=1):
        payloads.append(
            {
                "kind": "content",
                "heading": slide["heading"],
                "body": slide["body"],
                "safety": slide.get("safety") or "",
                "step": step,
                "index": step + 1,
                "total": total,
            }
        )
    payloads.append(
        {
            "kind": "cta",
            "heading": post["cta"]["heading"],
            "body": post["cta"]["body"],
        }
    )
    return payloads


def story_payload(story: dict) -> dict:
    if story["kind"] == "promo":
        return {"kind": "promo", "title": story["title"]}
    return {
        "kind": "tip",
        "pillar": PILLAR_LABELS[story["pillar"]],
        "title": story["title"],
        "body": story["body"],
        "safety": story.get("safety") or "",
    }


def write_jpeg(png_path: Path) -> None:
    with Image.open(png_path) as image:
        image.convert("RGB").save(
            png_path.with_suffix(".jpg"),
            format="JPEG",
            quality=92,
            optimize=False,
            progressive=False,
            subsampling=0,
        )


def screenshot(page, payload: dict, template: Path, dest: Path, size: tuple[int, int], label: str) -> None:
    page.set_viewport_size({"width": size[0], "height": size[1]})
    page.goto(template.as_uri(), wait_until="load")
    page.evaluate("payload => { window.SLIDE = payload; }", payload)
    problems = page.evaluate("() => window.renderSlide()")
    if problems:
        raise SystemExit(f"Texto estourou em {label}: {problems}")
    page.screenshot(path=str(dest), type="png", animations="disabled")
    with Image.open(dest) as image:
        if image.size != size:
            raise SystemExit(f"{dest} saiu com tamanho {image.size}")
    write_jpeg(dest)


def render_post(page, post: dict, out_root: Path) -> Path:
    dest = out_root / post["date"] / slot_dir(post["slot"])
    dest.mkdir(parents=True, exist_ok=True)
    for old in list(dest.glob("slide_*.png")) + list(dest.glob("slide_*.jpg")):
        old.unlink()

    payloads = slide_payloads(post)
    for index, payload in enumerate(payloads, start=1):
        screenshot(
            page,
            payload,
            CAROUSEL_TEMPLATE,
            dest / f"slide_{index:02d}.png",
            (1080, 1350),
            f"{post['id']} slide {index}",
        )

    (dest / "caption.txt").write_text(post["caption"].strip() + "\n", encoding="utf-8")
    (dest / "alt.txt").write_text(post["alt_text"].strip() + "\n", encoding="utf-8")
    manifest = {
        "id": post["id"],
        "date": post["date"],
        "slot": post["slot"],
        "slides": len(payloads),
        "images": post.get("images") or [],
        "publish_images": post.get("publish_images") or [],
        "sha256": {
            path.name: hashlib.sha256(path.read_bytes()).hexdigest()
            for path in sorted(dest.glob("slide_*.png"))
        },
    }
    (dest / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return dest


def render_story(page, story: dict, out_root: Path) -> Path:
    dest = out_root / story["date"] / "stories" / slot_dir(story["slot"])
    dest.mkdir(parents=True, exist_ok=True)
    for old in list(dest.glob("story.*")):
        old.unlink()
    screenshot(
        page,
        story_payload(story),
        STORY_TEMPLATE,
        dest / "story.png",
        (1080, 1920),
        story["id"],
    )
    (dest / "alt.txt").write_text(story["alt_text"].strip() + "\n", encoding="utf-8")
    manifest = {
        "id": story["id"],
        "kind": story["kind"],
        "images": story.get("images") or [],
        "publish_images": story.get("publish_images") or [],
        "sha256": hashlib.sha256((dest / "story.png").read_bytes()).hexdigest(),
    }
    (dest / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return dest


def launch(playwright):
    browser = playwright.chromium.launch(
        headless=True,
        args=[
            "--disable-lcd-text",
            "--font-render-hinting=none",
            "--force-color-profile=srgb",
            "--hide-scrollbars",
        ],
    )
    context = browser.new_context(
        viewport={"width": 1080, "height": 1350},
        device_scale_factor=1,
        locale="pt-BR",
        timezone_id="America/Sao_Paulo",
        color_scheme="light",
        reduced_motion="reduce",
    )
    return browser, context.new_page()


def select_posts(calendar: dict, args: argparse.Namespace) -> list[dict]:
    if args.all:
        return list(calendar["posts"])
    if args.id:
        return [find_post(calendar, post_id=args.id)]
    if args.date and args.slot:
        return [find_post(calendar, date=args.date, slot=args.slot)]
    if args.date:
        posts = [post for post in calendar["posts"] if post["date"] == args.date]
        if not posts:
            raise SystemExit(f"Nenhum post em {args.date}")
        return posts
    raise SystemExit("Use --id, --date, --date com --slot, ou --all.")


def select_stories(calendar: dict, args: argparse.Namespace) -> list[dict]:
    stories = calendar.get("stories") or []
    if args.all:
        return list(stories)
    if args.id:
        return [find_story(calendar, story_id=args.id)]
    if args.date and args.slot:
        return [find_story(calendar, date=args.date, slot=args.slot)]
    if args.date:
        chosen = [story for story in stories if story["date"] == args.date]
        if not chosen:
            raise SystemExit(f"Nenhum story em {args.date}")
        return chosen
    raise SystemExit("Use --id, --date, --date com --slot, ou --all.")


def main() -> None:
    parser = argparse.ArgumentParser(description="Renderiza carrosséis e stories da Casa Prática.")
    parser.add_argument("--date", help="Data AAAA-MM-DD")
    parser.add_argument("--slot")
    parser.add_argument("--id", dest="id")
    parser.add_argument("--all", action="store_true")
    parser.add_argument("--stories", action="store_true", help="Renderiza stories em vez de carrosséis")
    parser.add_argument("--calendar", type=Path, default=DEFAULT_CALENDAR)
    parser.add_argument("--out", type=Path, default=ROOT / "out")
    parser.add_argument("--skip-validate", action="store_true")
    args = parser.parse_args()

    calendar = load_calendar(args.calendar)
    if not args.skip_validate:
        errors = validate_calendar(calendar)
        if errors:
            print("Calendário inválido:", file=sys.stderr)
            for error in errors[:80]:
                print(f"- {error}", file=sys.stderr)
            if len(errors) > 80:
                print(f"- ... e mais {len(errors) - 80}", file=sys.stderr)
            raise SystemExit(1)

    with sync_playwright() as playwright:
        browser, page = launch(playwright)
        try:
            if args.stories:
                for story in select_stories(calendar, args):
                    dest = render_story(page, story, args.out)
                    print(f"{story['id']} -> {dest}")
            else:
                for post in select_posts(calendar, args):
                    dest = render_post(page, post, args.out)
                    print(f"{post['id']} -> {dest}")
        finally:
            browser.close()


if __name__ == "__main__":
    main()
