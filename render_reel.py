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
MUSIC_DIR = ROOT / "assets" / "music"
TRACKS_PATH = MUSIC_DIR / "tracks.json"
FPS = 30
TRANSITION = 0.30
HOOK_SECONDS = 3.30
STEP_SECONDS = 3.10
END_SECONDS = 3.30
FADE_IN = 0.5
FADE_OUT = 1.0
TARGET_LUFS = -16.0
AUDIO_RATE = 44100
AUDIO_BITRATE = "160k"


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


def load_tracks() -> list[dict]:
    data = json.loads(TRACKS_PATH.read_text(encoding="utf-8"))
    tracks = data.get("tracks") or []
    if not 4 <= len(tracks) <= 6:
        raise SystemExit("assets/music/tracks.json precisa ter de 4 a 6 faixas")
    for track in tracks:
        path = MUSIC_DIR / track["file"]
        if not path.is_file():
            raise SystemExit(f"Faixa ausente: {path}")
    return tracks


def track_for_day(day_index: int, tracks: list[dict] | None = None) -> dict:
    chosen = tracks if tracks is not None else load_tracks()
    return chosen[day_index % len(chosen)]


def run_ffmpeg(command: list[str]) -> str:
    result = subprocess.run(command, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True)
    if result.returncode != 0:
        raise SystemExit(result.stderr[-2000:] or "ffmpeg falhou")
    return result.stderr


def loudnorm_stats(path: Path) -> dict:
    stderr = run_ffmpeg(
        [
            "ffmpeg", "-hide_banner", "-i", str(path),
            "-af", f"loudnorm=I={TARGET_LUFS}:TP=-1.5:LRA=11:print_format=json",
            "-f", "null", "-",
        ]
    )
    start = stderr.rfind("{")
    end = stderr.rfind("}")
    if start < 0 or end < 0:
        raise SystemExit(f"loudnorm não mediu {path}")
    return json.loads(stderr[start : end + 1])


def build_music_bed(track: dict, duration: float, dest: Path) -> None:
    source = MUSIC_DIR / track["file"]
    faded = dest.with_suffix(".fade.wav")
    fade_out_start = max(duration - FADE_OUT, 0)
    # Loop only if the fixed start plus the reel length would pass the end of the file.
    run_ffmpeg(
        [
            "ffmpeg", "-y", "-hide_banner",
            "-stream_loop", "-1", "-i", str(source),
            "-af",
            (
                f"atrim=start={float(track['start']):.3f}:duration={duration:.3f},"
                "asetpts=PTS-STARTPTS,"
                f"aformat=sample_fmts=fltp:sample_rates={AUDIO_RATE}:channel_layouts=stereo,"
                f"afade=t=in:st=0:d={FADE_IN:.2f},"
                f"afade=t=out:st={fade_out_start:.3f}:d={FADE_OUT:.2f}"
            ),
            "-ac", "2", "-ar", str(AUDIO_RATE), "-c:a", "pcm_s16le",
            "-threads", "1",
            str(faded),
        ]
    )
    stats = loudnorm_stats(faded)
    measured = (
        f"loudnorm=I={TARGET_LUFS}:TP=-1.5:LRA=11:"
        f"measured_I={stats['input_i']}:measured_TP={stats['input_tp']}:"
        f"measured_LRA={stats['input_lra']}:measured_thresh={stats['input_thresh']}:"
        f"offset={stats['target_offset']}:linear=true"
    )
    run_ffmpeg(
        [
            "ffmpeg", "-y", "-hide_banner", "-i", str(faded),
            "-af", measured,
            "-ac", "2", "-ar", str(AUDIO_RATE), "-c:a", "pcm_s16le",
            "-threads", "1",
            str(dest),
        ]
    )
    faded.unlink(missing_ok=True)


def encode(card_paths: list[Path], dest: Path, track: dict) -> None:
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
    silent_video = dest.with_suffix(".video.mp4")
    command = [
        "ffmpeg", "-y",
        *inputs,
        "-filter_complex", ";".join(filters),
        "-map", "[vout]",
        "-c:v", "libx264", "-preset", "medium", "-crf", "20",
        "-pix_fmt", "yuv420p", "-r", str(FPS),
        "-an",
        "-movflags", "+faststart",
        "-fflags", "+bitexact",
        "-flags:v", "+bitexact",
        "-map_metadata", "-1",
        "-threads", "1",
        str(silent_video),
    ]
    run_ffmpeg(command)
    duration = float(probe(silent_video)["format"]["duration"])
    bed = dest.with_suffix(".bed.wav")
    build_music_bed(track, duration, bed)
    run_ffmpeg(
        [
            "ffmpeg", "-y",
            "-i", str(silent_video),
            "-i", str(bed),
            "-map", "0:v", "-map", "1:a",
            "-c:v", "copy",
            "-c:a", "aac", "-b:a", AUDIO_BITRATE, "-ac", "2", "-ar", str(AUDIO_RATE),
            "-shortest",
            "-movflags", "+faststart",
            "-fflags", "+bitexact",
            "-flags:v", "+bitexact",
            "-flags:a", "+bitexact",
            "-map_metadata", "-1",
            "-threads", "1",
            str(dest),
        ]
    )
    silent_video.unlink(missing_ok=True)
    bed.unlink(missing_ok=True)


def probe(path: Path) -> dict:
    raw = subprocess.check_output(
        [
            "ffprobe", "-v", "error", "-show_entries",
            "stream=codec_name,codec_type,width,height,pix_fmt,avg_frame_rate,sample_rate,channels,bit_rate:format=duration",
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
    if int(audio.get("sample_rate") or 0) != AUDIO_RATE or int(audio.get("channels") or 0) != 2:
        raise SystemExit(f"{path}: áudio precisa ser estéreo {AUDIO_RATE} Hz")
    bit_rate = int(audio.get("bit_rate") or 0)
    if bit_rate and not 128000 <= bit_rate <= 192000:
        raise SystemExit(f"{path}: bitrate de áudio {bit_rate} fora de 128–192 kbps")
    loudness = float(loudnorm_stats(path)["input_i"])
    if not -17.5 <= loudness <= -14.5:
        raise SystemExit(f"{path}: loudness {loudness:.2f} LUFS fora de cerca de -16")
    if not 15 <= duration <= 25:
        raise SystemExit(f"{path}: duração {duration:.2f}s fora de 15–25s")
    data = path.read_bytes()
    moov = data.find(b"moov")
    mdat = data.find(b"mdat")
    if moov < 0 or mdat < 0 or moov > mdat:
        raise SystemExit(f"{path}: MP4 sem faststart")


def render_reel(page, calendar: dict, reel: dict, out_root: Path, day_index: int) -> Path:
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
    track = track_for_day(day_index)
    encode(card_paths, video, track)
    verify(video)
    manifest = {
        "id": reel["id"],
        "video": reel["video"],
        "cover": reel["cover"],
        "music": track["id"],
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
            order = {item["id"]: index for index, item in enumerate(calendar.get("reels") or [])}
            for reel in reels:
                dest = render_reel(page, calendar, reel, args.out, order[reel["id"]])
                print(f"{reel['id']} -> {dest}")
        finally:
            browser.close()


if __name__ == "__main__":
    main()
