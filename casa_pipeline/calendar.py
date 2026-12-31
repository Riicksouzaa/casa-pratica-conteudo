"""Load and look up posts from the frozen content calendar."""

from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_CALENDAR = ROOT / "content" / "calendar.json"

PILLAR_LABELS = {
    "limpeza": "Limpeza",
    "organizacao": "Organização",
    "cozinha": "Cozinha",
    "lavanderia": "Lavanderia",
    "economia": "Economia",
    "manutencao": "Manutenção",
}

SLOT_LABELS = {
    "07:30": "Dica rápida da manhã",
    "12:30": "Guia do meio-dia",
    "19:30": "Rotina da noite",
}

STORY_SLOTS = ("07:35", "10:00", "12:35", "19:35", "21:30")
PROMO_SLOTS = {"07:30": "07:35", "12:30": "12:35", "19:30": "19:35"}
TIP_SLOTS = ("10:00", "21:30")
REEL_SLOT = "18:00"


def load_calendar(path: Path | None = None) -> dict:
    calendar_path = path or DEFAULT_CALENDAR
    with calendar_path.open(encoding="utf-8") as handle:
        data = json.load(handle)
    if not isinstance(data, dict) or "posts" not in data:
        raise SystemExit(f"Calendário inválido: {calendar_path}")
    return data


def find_item(items: list[dict], *, item_id: str | None = None, date: str | None = None, slot: str | None = None, label: str = "Item") -> dict:
    if item_id:
        matches = [item for item in items if item["id"] == item_id]
    elif date and slot:
        matches = [item for item in items if item["date"] == date and item["slot"] == slot]
    else:
        raise SystemExit("Informe --id ou --date e --slot.")
    if not matches:
        raise SystemExit(f"{label} não encontrado no calendário.")
    if len(matches) > 1:
        raise SystemExit(f"Mais de um {label.lower()} corresponde ao filtro.")
    return matches[0]


def find_post(calendar: dict, *, post_id: str | None = None, date: str | None = None, slot: str | None = None) -> dict:
    return find_item(calendar["posts"], item_id=post_id, date=date, slot=slot, label="Post")


def find_story(calendar: dict, *, story_id: str | None = None, date: str | None = None, slot: str | None = None) -> dict:
    return find_item(calendar.get("stories") or [], item_id=story_id, date=date, slot=slot, label="Story")


def find_reel(calendar: dict, *, reel_id: str | None = None, date: str | None = None, slot: str | None = None) -> dict:
    return find_item(calendar.get("reels") or [], item_id=reel_id, date=date, slot=slot or REEL_SLOT, label="Reel")


def slot_dir(slot: str) -> str:
    return slot.replace(":", "")


def carousel_image_paths(post: dict, suffix: str = "png") -> list[str]:
    """Paths relative to the rendered output folder."""
    count = 1 + len(post.get("slides") or []) + 1
    folder = f"{post['date']}/{slot_dir(post['slot'])}"
    return [f"{folder}/slide_{index:02d}.{suffix}" for index in range(1, count + 1)]


def story_image_path(story: dict, suffix: str = "png") -> str:
    return f"{story['date']}/stories/{slot_dir(story['slot'])}/story.{suffix}"


def reel_video_path(reel: dict) -> str:
    return f"out/{reel['date']}/reel/reel.mp4"


def reel_cover_path(reel: dict) -> str:
    return f"out/{reel['date']}/reel/cover.jpg"


def out_relative(path: str) -> str:
    """Path inside out/, accepting calendar paths that already start with out/."""
    relative = path.lstrip("/")
    return relative[4:] if relative.startswith("out/") else relative
