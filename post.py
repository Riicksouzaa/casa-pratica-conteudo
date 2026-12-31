#!/usr/bin/env python3
"""Publish one rendered carousel, story, or reel. --dry-run never calls the Graph API."""

from __future__ import annotations

import argparse
import json
import os
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

from casa_pipeline.calendar import (
    DEFAULT_CALENDAR,
    ROOT,
    find_post,
    find_reel,
    find_story,
    load_calendar,
    out_relative,
)

GRAPH_VERSION = os.environ.get("META_GRAPH_VERSION", "v21.0")
GRAPH = f"https://graph.facebook.com/{GRAPH_VERSION}"
DEFAULT_LOG = ROOT / "data" / "posted-log.json"


def env(name: str, required: bool = True) -> str:
    value = os.environ.get(name, "").strip()
    if required and not value:
        raise SystemExit(f"Variável ausente: {name}")
    return value


def access_token(required: bool = True) -> str:
    direct = os.environ.get("META_ACCESS_TOKEN", "").strip()
    if direct:
        return direct
    token_file = os.environ.get("META_ACCESS_TOKEN_FILE", "").strip()
    if token_file:
        path = Path(token_file)
        if not path.is_file():
            raise SystemExit(f"Arquivo de token ausente: {path}")
        value = path.read_text(encoding="utf-8").strip()
        if value:
            return value
        raise SystemExit(f"Arquivo de token vazio: {path}")
    if required:
        raise SystemExit("Defina META_ACCESS_TOKEN ou META_ACCESS_TOKEN_FILE")
    return ""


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


def listed_images(item: dict, out_root: Path) -> list[Path]:
    relatives = item.get("publish_images") or []
    if not relatives:
        raise SystemExit(f"{item.get('id')}: calendário sem publish_images")
    paths = []
    for relative in relatives:
        path = out_root / relative
        if not path.is_file():
            raise SystemExit(f"Imagem ausente: {path}. Rode render.py antes.")
        paths.append(path)
    return paths


def public_url(base: str, relative: str) -> str:
    """Join a public base with a calendar path.

    PUBLIC_BASE_URL may end in /out, as with raw GitHub or GitHub Pages, or it
    may be the site root. Paths may be relative to out/ or start with out/.
    """
    base = base.rstrip("/")
    relative = out_relative(relative)
    if not base.endswith("/out"):
        relative = f"out/{relative}"
    return f"{base}/{relative}"


def graph(method: str, path: str, params: dict) -> dict:
    token = params.get("access_token", "")
    query = urllib.parse.urlencode(params)
    url = f"{GRAPH}/{path.lstrip('/')}?{query}"
    request = urllib.request.Request(url, method=method)
    try:
        with urllib.request.urlopen(request, timeout=60) as response:
            payload = json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as error:
        body = error.read().decode("utf-8", errors="replace")
        if token:
            body = body.replace(token, "[token]")
        raise SystemExit(f"Graph API {error.code} em {path}: {body}") from None
    if "error" in payload:
        message = json.dumps(payload["error"], ensure_ascii=False)
        if token:
            message = message.replace(token, "[token]")
        raise SystemExit(f"Graph API erro em {path}: {message}")
    return payload


def wait_finished(container_id: str, token: str, attempts: int = 12) -> None:
    for _ in range(attempts):
        status = graph("GET", container_id, {"fields": "status_code", "access_token": token})
        code = status.get("status_code")
        if code == "FINISHED":
            return
        if code in {"ERROR", "EXPIRED"}:
            raise SystemExit(f"Container {container_id} terminou com {code}")
        time.sleep(5)
    raise SystemExit(f"Container {container_id} não ficou pronto a tempo")


def publish_instagram(post: dict, urls: list[str], dry_run: bool) -> str | None:
    ig_user = env("IG_USER_ID", required=not dry_run)
    token = access_token(required=not dry_run)
    print(f"Instagram carrossel: {len(urls)} itens para {post['id']}")
    if dry_run:
        for url in urls:
            print(f"  item {url}")
        print("  criaria o container CAROUSEL e chamaria media_publish")
        return None

    children = []
    for url in urls:
        created = graph(
            "POST",
            f"{ig_user}/media",
            {
                "image_url": url,
                "is_carousel_item": "true",
                "alt_text": post["alt_text"][:1000],
                "access_token": token,
            },
        )
        wait_finished(created["id"], token)
        children.append(created["id"])
        print(f"  item pronto {created['id']}")

    carousel = graph(
        "POST",
        f"{ig_user}/media",
        {
            "media_type": "CAROUSEL",
            "children": ",".join(children),
            "caption": post["caption"],
            "access_token": token,
        },
    )
    wait_finished(carousel["id"], token)
    published = graph(
        "POST",
        f"{ig_user}/media_publish",
        {"creation_id": carousel["id"], "access_token": token},
    )
    print(f"Instagram publicado: {published['id']}")
    return published["id"]


def publish_story(story: dict, url: str, dry_run: bool) -> str | None:
    ig_user = env("IG_USER_ID", required=not dry_run)
    token = access_token(required=not dry_run)
    print(f"Instagram story {story['id']}: {url}")
    print("  A API não adiciona enquete, pergunta, link ou outro sticker interativo.")
    if dry_run:
        print("  criaria um container STORIES e chamaria media_publish")
        return None

    created = graph(
        "POST",
        f"{ig_user}/media",
        {
            "image_url": url,
            "media_type": "STORIES",
            "access_token": token,
        },
    )
    wait_finished(created["id"], token)
    published = graph(
        "POST",
        f"{ig_user}/media_publish",
        {"creation_id": created["id"], "access_token": token},
    )
    print(f"Story publicado: {published['id']}")
    return published["id"]


def reel_files(reel: dict, out_root: Path) -> tuple[Path, Path]:
    video = out_root / out_relative(reel["video"])
    cover = out_root / out_relative(reel["cover"])
    if not video.is_file():
        raise SystemExit(f"Vídeo ausente: {video}. Rode render_reel.py antes.")
    if not cover.is_file():
        raise SystemExit(f"Capa ausente: {cover}. Rode render_reel.py antes.")
    return video, cover


def reel_container_params(reel: dict, video_url: str, cover_url: str, token: str = "") -> dict:
    return {
        "media_type": "REELS",
        "video_url": video_url,
        "caption": reel["caption"],
        "cover_url": cover_url,
        "share_to_feed": "true",
        "access_token": token,
    }


def publish_reel(reel: dict, video_url: str, cover_url: str, dry_run: bool) -> str | None:
    ig_user = env("IG_USER_ID", required=not dry_run)
    token = access_token(required=not dry_run)
    print(f"Instagram reel {reel['id']}")
    print(f"  video {video_url}")
    print(f"  cover {cover_url}")
    if dry_run:
        print("  criaria um container REELS, esperaria FINISHED e chamaria media_publish")
        return None

    created = graph("POST", f"{ig_user}/media", reel_container_params(reel, video_url, cover_url, token))
    wait_finished(created["id"], token, attempts=60)
    published = graph(
        "POST",
        f"{ig_user}/media_publish",
        {"creation_id": created["id"], "access_token": token},
    )
    print(f"Reel publicado: {published['id']}")
    return published["id"]


def publish_facebook(post: dict, urls: list[str], dry_run: bool) -> str | None:
    page_id = env("FB_PAGE_ID", required=not dry_run)
    token = access_token(required=not dry_run)
    print(f"Facebook: post com {len(urls)} fotos para {post['id']}")
    if dry_run:
        print("  enviaria fotos não publicadas e criaria o post da Página")
        return None

    media_ids = []
    for url in urls:
        photo = graph(
            "POST",
            f"{page_id}/photos",
            {"url": url, "published": "false", "access_token": token},
        )
        media_ids.append(photo["id"])

    params = {"message": post["caption"], "access_token": token}
    for index, media_id in enumerate(media_ids):
        params[f"attached_media[{index}]"] = json.dumps({"media_fbid": media_id})
    created = graph("POST", f"{page_id}/feed", params)
    print(f"Facebook publicado: {created['id']}")
    return created["id"]


def already(entry: dict, channel: str) -> bool:
    return entry.get(channel, {}).get("status") == "published"


def mark(log: dict, path: Path, item_id: str, channel: str, payload: dict) -> None:
    entry = log["posts"].setdefault(item_id, {})
    entry[channel] = payload
    save_log(path, log)


def main() -> None:
    parser = argparse.ArgumentParser(description="Publica um carrossel, um story ou um reel já renderizado.")
    parser.add_argument("--date")
    parser.add_argument("--slot")
    parser.add_argument("--id", dest="id")
    parser.add_argument("--stories", action="store_true")
    parser.add_argument("--reels", action="store_true")
    parser.add_argument("--calendar", type=Path, default=DEFAULT_CALENDAR)
    parser.add_argument("--out", type=Path, default=ROOT / "out")
    parser.add_argument("--log", type=Path, default=DEFAULT_LOG)
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--facebook", action="store_true", help="Também publica o carrossel na Página. Stories ficam só no Instagram.")
    parser.add_argument("--force", action="store_true", help="Ignora o log. Não use no agendador.")
    args = parser.parse_args()

    calendar = load_calendar(args.calendar)
    log = load_log(args.log)
    base = env("PUBLIC_BASE_URL", required=not args.dry_run) or "https://PUBLIC_BASE_URL.example"
    now = datetime.now(timezone.utc).isoformat()

    if args.reels:
        if args.id:
            reel = find_reel(calendar, reel_id=args.id)
        elif args.date:
            reel = find_reel(calendar, date=args.date, slot=args.slot or "18:00")
        else:
            raise SystemExit("Use --id ou --date.")
        entry = log["posts"].get(reel["id"], {})
        if not args.force and already(entry, "instagram_reel"):
            print(f"{reel['id']} já está no log. Nada foi publicado de novo.")
            return
        reel_files(reel, args.out)
        media_id = publish_reel(
            reel,
            public_url(base, reel["video"]),
            public_url(base, reel["cover"]),
            args.dry_run,
        )
        if not args.dry_run:
            mark(log, args.log, reel["id"], "instagram_reel", {"status": "published", "media_id": media_id, "at": now})
        else:
            print("Dry-run: nenhuma chamada de publicação foi feita e o log não mudou.")
        return

    if args.stories:
        if args.id:
            story = find_story(calendar, story_id=args.id)
        elif args.date and args.slot:
            story = find_story(calendar, date=args.date, slot=args.slot)
        else:
            raise SystemExit("Use --id ou --date e --slot.")
        entry = log["posts"].get(story["id"], {})
        if not args.force and already(entry, "instagram_story"):
            print(f"{story['id']} já está no log. Nada foi publicado de novo.")
            return
        listed_images(story, args.out)
        media_id = publish_story(story, public_url(base, story["publish_images"][0]), args.dry_run)
        if not args.dry_run:
            mark(log, args.log, story["id"], "instagram_story", {"status": "published", "media_id": media_id, "at": now})
        else:
            print("Dry-run: nenhuma chamada de publicação foi feita e o log não mudou.")
        return

    if args.id:
        post = find_post(calendar, post_id=args.id)
    elif args.date and args.slot:
        post = find_post(calendar, date=args.date, slot=args.slot)
    else:
        raise SystemExit("Use --id ou --date e --slot.")

    entry = log["posts"].get(post["id"], {})
    listed_images(post, args.out)
    urls = [public_url(base, relative) for relative in post["publish_images"]]

    want_ig = args.force or not already(entry, "instagram")
    want_fb = args.facebook and (args.force or not already(entry, "facebook"))
    if not want_ig and not want_fb:
        print(f"{post['id']} já está no log. Nada foi publicado de novo.")
        return

    if want_ig:
        media_id = publish_instagram(post, urls, args.dry_run)
        if not args.dry_run:
            mark(log, args.log, post["id"], "instagram", {"status": "published", "media_id": media_id, "at": now})
    else:
        print(f"Instagram de {post['id']} já publicado. Pulando.")

    if want_fb:
        fb_id = publish_facebook(post, urls, args.dry_run)
        if not args.dry_run:
            mark(log, args.log, post["id"], "facebook", {"status": "published", "post_id": fb_id, "at": now})

    if args.dry_run:
        print("Dry-run: nenhuma chamada de publicação foi feita e o log não mudou.")


if __name__ == "__main__":
    main()
