#!/usr/bin/env python3
"""Render deterministic vertical reels from the 12:30 carousel of each day."""

from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import sys
from pathlib import Path

from PIL import Image
from playwright.sync_api import sync_playwright

from casa_pipeline.calendar import DEFAULT_CALENDAR, PILLAR_LABELS, ROOT, find_reel, load_calendar
from casa_pipeline.validate import validate_calendar

TEMPLATE = ROOT / "templates" / "reel.html"
FPS = 30
TRANSITION = 0.30
HOOK_SECONDS = 3.30
STEP_SECONDS = 3.10
END_SECONDS = 3.30


def cards_for(calendar: dict, reel: dict) -> list[dict]:
    post = next(item for item in calendar["posts"] if item["id"] == reel["carousel_id"])
    cards = [
        {
            "kind": "hook",
            "title": post["title"],
            "pillar": PILLAR_LABELS[post["pillar"]],
        }
    ]
    for step, slide in enumerate(post["slides"], start=1):
        cards.append(
            {
                "kind": "step",
                "step": step,
                "heading": slide["heading"],
                "body": slide["body"],
                "safety": slide.get("safety") or "",
            }
        )
    cards.append({"kind": "end"})
    return cards


def screenshot_card(page, payload: dict, dest: Path, label: str) -> None:
    page.set_viewport_size({"width": 1080, "height": 1920})
    page.goto(TEMPLATE.as_uri(), wait_until="load")
    page.evaluate("payload => { window.SLIDE = payload; }", payload)
    problems = page.evaluate("() => window.renderSlide()")
    if problems:
        raise SystemExit(f"Texto estourou em {label}: {problems}")
    page.screenshot(path=str(dest), type="png", animations="disabled")
    with Image.open(dest) as image:
        if image.size != (1080, 1920):
            raise SystemExit(f"{dest} saiu com tamanho {image.size}")


def card_seconds(count: int) -> list[float]:
    # count includes hook and end card.
    steps = count - 2
    return [HOOK_SECONDS] + [STEP_SECONDS] * steps + [END_SECONDS]


def encode(card_paths: list[Path], dest: Path) -> None:
    durations = card_seconds(len(card_paths))
    inputs: list[str] = []
    for path, duration in zip(card_paths, durations):
        inputs.extend(["-loop", "1", "-t", f"{duration:.2f}", "-i", str(path)])
    filters = [f"[{index}:v]fps={FPS},format=yuv420p,setsar=1[c{index}]" for index in range(len(card_paths))]
    current = "[c0]"
    elapsed = durations[0]
    for index in range(1, len(card_paths)):
        offset = elapsed - TRANSITION
        out = f"[v{index}]"
        filters.append(
            f"{current}[c{index}]xfade=transition=slideleft:duration={TRANSITION:.2f}:offset={offset:.2f}{out}"
        )
        current = out
        elapsed = offset + durations[index]
    filters.append(f"{current}fps={FPS},format=yuv420p[vout]")
    command = [
        "ffmpeg", "-y",
        *inputs,
        "-f", "lavfi", "-i", "anullsrc=channel_layout=stereo:sample_rate=44100",
        "-filter_complex", ";".join(filters),
        "-map", "[vout]", "-map", f"{len(card_paths)}:a",
        "-c:v", "libx264", "-preset", "medium", "-crf", "20",
        "-pix_fmt", "yuv420p", "-r", str(FPS),
        "-c:a", "aac", "-b:a", "96k", "-ac", "2", "-ar", "44100",
        "-shortest",
        "-movflags", "+faststart",
        "-fflags", "+bitexact",
        "-flags:v", "+bitexact",
        "-flags:a", "+bitexact",
        "-map_metadata", "-1",
        "-threads", "1",
        str(dest),
    ]
    result = subprocess.run(command, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True)
    if result.returncode != 0:
        raise SystemExit(result.stderr[-2000:] or "ffmpeg falhou")


def probe(path: Path) -> dict:
    raw = subprocess.check_output(
        [
            "ffprobe", "-v", "error", "-show_entries",
            "stream=codec_name,codec_type,width,height,pix_fmt,avg_frame_rate:format=duration",
            "-of", "json", str(path),
        ],
        text=True,
    )
    return json.loads(raw)


def verify(path: Path) -> None:
    info = probe(path)
    video = next(stream for stream in info["streams"] if stream["codec_type"] == "video")
    audio = next(stream for stream in info["streams"] if stream["codec_type"] == "audio")
    duration = float(info["format"]["duration"])
    if video["codec_name"] != "h264" or video["width"] != 1080 or video["height"] != 1920:
        raise SystemExit(f"{path}: vídeo fora do formato")
    if video.get("pix_fmt") != "yuv420p":
        raise SystemExit(f"{path}: pix_fmt {video.get('pix_fmt')}")
    if audio["codec_name"] != "aac":
        raise SystemExit(f"{path}: áudio não é AAC")
    if not 15 <= duration <= 25:
        raise SystemExit(f"{path}: duração {duration:.2f}s fora de 15–25s")
    data = path.read_bytes()
    moov = data.find(b"moov")
    mdat = data.find(b"mdat")
    if moov < 0 or mdat < 0 or moov > mdat:
        raise SystemExit(f"{path}: MP4 sem faststart")


def render_reel(page, calendar: dict, reel: dict, out_root: Path) -> Path:
    dest_dir = out_root / reel["date"] / "reel"
    dest_dir.mkdir(parents=True, exist_ok=True)
    cards = cards_for(calendar, reel)
    card_paths = []
    for index, payload in enumerate(cards, start=1):
        path = dest_dir / f"card_{index:02d}.png"
        screenshot_card(page, payload, path, f"{reel['id']} card {index}")
        card_paths.append(path)
    cover = dest_dir / "cover.jpg"
    with Image.open(card_paths[0]) as image:
        image.convert("RGB").save(cover, format="JPEG", quality=92, optimize=True, progressive=False, subsampling=0)
    video = dest_dir / "reel.mp4"
    encode(card_paths, video)
    verify(video)
    manifest = {
        "id": reel["id"],
        "video": reel["video"],
        "cover": reel["cover"],
        "sha256": hashlib.sha256(video.read_bytes()).hexdigest(),
        "duration": float(probe(video)["format"]["duration"]),
    }
    (dest_dir / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return video


def launch(playwright):
    browser = playwright.chromium.launch(
        headless=True,
        args=["--disable-lcd-text", "--font-render-hinting=none", "--force-color-profile=srgb", "--hide-scrollbars"],
    )
    context = browser.new_context(
        viewport={"width": 1080, "height": 1920},
        device_scale_factor=1,
        locale="pt-BR",
        timezone_id="America/Sao_Paulo",
        color_scheme="light",
        reduced_motion="reduce",
    )
    return browser, context.new_page()


def main() -> None:
    parser = argparse.ArgumentParser(description="Renderiza os reels diários.")
    parser.add_argument("--date")
    parser.add_argument("--id", dest="id")
    parser.add_argument("--all", action="store_true")
    parser.add_argument("--calendar", type=Path, default=DEFAULT_CALENDAR)
    parser.add_argument("--out", type=Path, default=ROOT / "out")
    args = parser.parse_args()

    calendar = load_calendar(args.calendar)
    errors = validate_calendar(calendar)
    if errors:
        print("Calendário inválido:", file=sys.stderr)
        for error in errors[:40]:
            print(f"- {error}", file=sys.stderr)
        raise SystemExit(1)

    if args.all:
        reels = list(calendar.get("reels") or [])
    elif args.id or args.date:
        reels = [find_reel(calendar, reel_id=args.id, date=args.date, slot="18:00" if args.date and not args.id else None)]
    else:
        raise SystemExit("Use --id, --date ou --all.")

    with sync_playwright() as playwright:
        browser, page = launch(playwright)
        try:
            for reel in reels:
                dest = render_reel(page, calendar, reel, args.out)
                print(f"{reel['id']} -> {dest}")
        finally:
            browser.close()


if __name__ == "__main__":
    main()
