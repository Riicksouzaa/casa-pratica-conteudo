"""Content rules for the frozen calendar. No network and no model calls."""

from __future__ import annotations

import re
from collections import Counter

from casa_pipeline.calendar import (
    PILLAR_LABELS,
    PROMO_SLOTS,
    REEL_SLOT,
    STORY_SLOTS,
    TIP_SLOTS,
    carousel_image_paths,
    reel_cover_path,
    reel_video_path,
    story_image_path,
)

SLOTS = ("07:30", "12:30", "19:30")
FORMATS = {"07:30": "quick_win", "12:30": "guia", "19:30": "rotina"}

BANNED = [
    r"\bo melhor\b",
    r"\ba melhor\b",
    r"\bos melhores\b",
    r"\bas melhores\b",
    r"o mais fácil do mundo",
    r"a mais fácil do mundo",
    r"no mundo de hoje",
    r"você não vai acreditar",
    r"descubra o segredo",
    r"não é .{0,40}, é ",
    r"!",
]

BRANDS = [
    "ypê", "ype", "omo", "brilhante", "cif", "ajax", "pinho sol",
    "bombril", "assolan", "vanish", "downy", "comfort", "ariel", "ace",
    "lysoform", "candida", "qboa", "santa clara", "ype ",
]

PRODUCT_WORDS = [
    "água sanitária", "alcool", "álcool", "detergente", "desinfetante",
    "vinagre", "bicarbonato", "sabão", "amaciante", "cloro", "multiuso",
    "saponáceo", "removedor", "água oxigenada",
]

MIX_PAIRS = [
    ("água sanitária", "vinagre"),
    ("água sanitária", "amônia"),
    ("água sanitária", "amoníaco"),
    ("água sanitária", "álcool"),
    ("água sanitária", "alcool"),
    ("água sanitária", "limão"),
    ("água sanitária", "ácido"),
    ("cloro", "vinagre"),
    ("cloro", "amônia"),
    ("água oxigenada", "vinagre"),
]


def words(text: str) -> int:
    return len(re.findall(r"\S+", text or ""))


def _blob(post: dict) -> str:
    parts = [post.get("title", ""), post.get("caption", ""), post.get("alt_text", "")]
    cta = post.get("cta") or {}
    parts.extend([cta.get("heading", ""), cta.get("body", "")])
    for slide in post.get("slides") or []:
        parts.extend([slide.get("heading", ""), slide.get("body", ""), slide.get("safety") or ""])
    return "\n".join(parts)


def validate_calendar(calendar: dict) -> list[str]:
    errors: list[str] = []
    posts = calendar.get("posts")
    if not isinstance(posts, list):
        return ["posts precisa ser uma lista"]
    if len(posts) != 90:
        errors.append(f"esperado 90 posts, veio {len(posts)}")

    if posts and (posts[0].get("date"), posts[0].get("slot")) != ("2026-12-31", "12:30"):
        errors.append("o primeiro carrossel precisa ser 2026-12-31 12:30")
    if any(post.get("date") == "2026-12-31" and post.get("slot") == "07:30" for post in posts):
        errors.append("2026-12-31 não pode ter carrossel às 07:30")

    topics = []
    ids = []
    pillars = Counter()
    by_date: dict[str, list] = {}

    for post in posts:
        pid = post.get("id", "?")
        ids.append(pid)
        topics.append(post.get("topic"))
        pillars[post.get("pillar")] += 1
        by_date.setdefault(post.get("date"), []).append(post)

        for field in ("id", "date", "slot", "pillar", "topic", "title", "format", "caption", "alt_text"):
            if not post.get(field):
                errors.append(f"{pid}: campo ausente {field}")

        if post.get("slot") not in SLOTS:
            errors.append(f"{pid}: slot inválido")
        elif post.get("format") not in FORMATS.values():
            errors.append(f"{pid}: formato inválido {post.get('format')}")

        expected_png = carousel_image_paths(post, "png") if post.get("date") and post.get("slot") else []
        expected_jpg = carousel_image_paths(post, "jpg") if post.get("date") and post.get("slot") else []
        if post.get("images") != expected_png:
            errors.append(f"{pid}: caminhos PNG fora do padrão")
        if post.get("publish_images") != expected_jpg:
            errors.append(f"{pid}: caminhos JPEG fora do padrão")

        if post.get("pillar") not in PILLAR_LABELS:
            errors.append(f"{pid}: pilar inválido {post.get('pillar')}")

        slides = post.get("slides") or []
        if not 5 <= len(slides) <= 8:
            errors.append(f"{pid}: precisa de 5 a 8 slides de conteúdo, veio {len(slides)}")

        for index, slide in enumerate(slides, start=1):
            heading = slide.get("heading") or ""
            body = slide.get("body") or ""
            if not heading or not body:
                errors.append(f"{pid}: slide {index} sem título ou texto")
            if words(body) > 35:
                errors.append(f"{pid}: slide {index} com {words(body)} palavras")
            if words(heading) > 8:
                errors.append(f"{pid}: título do slide {index} longo demais")
            safety = slide.get("safety")
            if safety and words(safety) > 32:
                errors.append(f"{pid}: nota de segurança do slide {index} longa demais")

        cta = post.get("cta") or {}
        cta_text = f"{cta.get('heading', '')} {cta.get('body', '')}"
        if "Salve pra usar depois" not in cta_text and "Salve pra usar depois" not in (post.get("caption") or ""):
            errors.append(f"{pid}: CTA sem 'Salve pra usar depois'")
        if "@casapraticautilidade" not in cta_text:
            errors.append(f"{pid}: CTA sem o perfil")

        caption = post.get("caption") or ""
        if len(caption) > 1500:
            errors.append(f"{pid}: legenda com {len(caption)} caracteres")
        tags = re.findall(r"#[\wÀ-ÿ]+", caption)
        if not 3 <= len(tags) <= 5:
            errors.append(f"{pid}: legenda com {len(tags)} hashtags")

        alt = post.get("alt_text") or ""
        if len(alt) > 1000:
            errors.append(f"{pid}: alt text longo demais")

        blob = _blob(post)
        low = blob.lower()
        for pattern in BANNED:
            if re.search(pattern, low, flags=re.IGNORECASE):
                errors.append(f"{pid}: expressão bloqueada /{pattern}/")
        for brand in BRANDS:
            if re.search(rf"\b{re.escape(brand)}\b", low):
                errors.append(f"{pid}: marca citada ({brand})")

        mentions_product = any(word in low for word in PRODUCT_WORDS)
        if mentions_product:
            safety_blob = " ".join((slide.get("safety") or "") for slide in slides).lower()
            if "nunca misture" not in safety_blob and "rótulo" not in safety_blob:
                errors.append(f"{pid}: produto citado sem nota de segurança")
            if "água sanitária" in low or "cloro" in low:
                if "nunca misture" not in low:
                    errors.append(f"{pid}: água sanitária sem aviso para não misturar")

        for left, right in MIX_PAIRS:
            if left in low and right in low:
                # Allowed only as a prohibition.
                if "nunca misture" not in low and "não misture" not in low:
                    errors.append(f"{pid}: cita {left} e {right} sem proibir a mistura")

    if len(set(ids)) != len(ids):
        errors.append("ids repetidos")
    if len(set(topics)) != len(topics):
        errors.append("temas repetidos")

    if pillars and (max(pillars.values()) - min(pillars.values()) > 0 or set(pillars) != set(PILLAR_LABELS)):
        errors.append(f"pilares desbalanceados: {dict(pillars)}")

    ordered = [(post.get("date"), post.get("slot")) for post in posts]
    if ordered != sorted(ordered):
        errors.append("carrosséis fora de ordem")
    if len(set(ordered)) != len(ordered):
        errors.append("dois carrosséis no mesmo horário")

    errors.extend(validate_stories(calendar, posts))
    errors.extend(validate_reels(calendar, posts))
    return errors


def validate_stories(calendar: dict, posts: list[dict]) -> list[str]:
    errors: list[str] = []
    stories = calendar.get("stories")
    if not isinstance(stories, list):
        return ["stories precisa ser uma lista"]
    if len(stories) != 150:
        errors.append(f"esperado 150 stories, veio {len(stories)}")

    posts_by_id = {post.get("id"): post for post in posts}
    ids = []
    tip_topics = []
    by_date: dict[str, list] = {}

    for story in stories:
        sid = story.get("id", "?")
        ids.append(sid)
        by_date.setdefault(story.get("date"), []).append(story)
        kind = story.get("kind")
        if kind not in {"promo", "tip"}:
            errors.append(f"{sid}: kind inválido")
        if story.get("slot") not in STORY_SLOTS:
            errors.append(f"{sid}: horário de story inválido")
        if story.get("date") and story.get("slot") in STORY_SLOTS:
            if story.get("images") != [story_image_path(story, "png")]:
                errors.append(f"{sid}: caminho PNG fora do padrão")
            if story.get("publish_images") != [story_image_path(story, "jpg")]:
                errors.append(f"{sid}: caminho JPEG fora do padrão")

        blob_parts = [story.get("title", ""), story.get("body", ""), story.get("safety") or "", story.get("alt_text", "")]
        low = "\n".join(blob_parts).lower()
        for pattern in BANNED:
            if re.search(pattern, low, flags=re.IGNORECASE):
                errors.append(f"{sid}: expressão bloqueada /{pattern}/")
        for brand in BRANDS:
            if re.search(rf"\b{re.escape(brand)}\b", low):
                errors.append(f"{sid}: marca citada ({brand})")

        if kind == "promo":
            carousel = posts_by_id.get(story.get("carousel_id"))
            if not carousel:
                errors.append(f"{sid}: carrossel ausente")
            else:
                expected_slot = PROMO_SLOTS.get(carousel.get("slot"))
                if story.get("slot") != expected_slot:
                    errors.append(f"{sid}: promo fora do horário logo após o feed")
                if story.get("title") != carousel.get("title"):
                    errors.append(f"{sid}: título da promo diferente da capa")
            if story.get("label") != "Post novo no feed":
                errors.append(f"{sid}: promo sem o texto 'Post novo no feed'")
        elif kind == "tip":
            tip_topics.append(story.get("topic"))
            if story.get("slot") not in TIP_SLOTS:
                errors.append(f"{sid}: dica fora de 10:00 ou 21:30")
            body = story.get("body") or ""
            if not story.get("title") or not body:
                errors.append(f"{sid}: dica sem título ou texto")
            if words(body) > 30:
                errors.append(f"{sid}: dica com {words(body)} palavras")
            if story.get("pillar") not in PILLAR_LABELS:
                errors.append(f"{sid}: pilar inválido")
            mentions_product = any(word in low for word in PRODUCT_WORDS)
            if mentions_product:
                safety = (story.get("safety") or "").lower()
                if "nunca misture" not in safety and "rótulo" not in safety:
                    errors.append(f"{sid}: produto citado sem nota de segurança")
            for left, right in MIX_PAIRS:
                if left in low and right in low and "nunca misture" not in low and "não misture" not in low:
                    errors.append(f"{sid}: cita mistura sem proibir")

        alt = story.get("alt_text") or ""
        if not alt or len(alt) > 1000:
            errors.append(f"{sid}: alt text ausente ou longo")

    if len(set(ids)) != len(ids):
        errors.append("ids de story repetidos")
    if len(set(tip_topics)) != len(tip_topics):
        errors.append("temas de dica repetidos")

    if stories and (stories[0].get("date"), stories[0].get("slot")) != ("2026-12-31", "12:35"):
        errors.append("o primeiro story precisa ser 2026-12-31 12:35")
    skipped = {("2026-12-31", "07:35"), ("2026-12-31", "10:00")}
    if any((story.get("date"), story.get("slot")) in skipped for story in stories):
        errors.append("2026-12-31 não pode ter story às 07:35 ou 10:00")
    ordered = [(story.get("date"), story.get("slot")) for story in stories]
    if ordered != sorted(ordered):
        errors.append("stories fora de ordem")
    if len(set(ordered)) != len(ordered):
        errors.append("dois stories no mesmo horário")

    return errors


PRICE_OR_CLAIM = [
    r"r\$",
    r"\bpreço",
    r"\bpreco",
    r"\breais\b",
    r"\bdesconto\b",
    r"\bpromoção\b",
    r"\bpromocao\b",
    r"\bcompre\b",
    r"\bgarante\b",
    r"\bcura\b",
]


def validate_reels(calendar: dict, posts: list[dict]) -> list[str]:
    errors: list[str] = []
    reels = calendar.get("reels")
    if not isinstance(reels, list):
        return ["reels precisa ser uma lista"]

    lunch = [post for post in posts if post.get("slot") == "12:30"]
    if len(reels) != len(lunch):
        errors.append(f"esperado {len(lunch)} reels, veio {len(reels)}")

    posts_by_id = {post.get("id"): post for post in posts}
    ids = []
    for reel, post in zip(reels, lunch):
        rid = reel.get("id", "?")
        ids.append(rid)
        for field in ("id", "date", "slot", "title", "caption", "video", "cover", "carousel_id"):
            if not reel.get(field):
                errors.append(f"{rid}: campo ausente {field}")
        if reel.get("slot") != REEL_SLOT:
            errors.append(f"{rid}: reel precisa ser às {REEL_SLOT}")
        if reel.get("date") != post.get("date") or reel.get("carousel_id") != post.get("id"):
            errors.append(f"{rid}: reel fora do carrossel das 12:30 do mesmo dia")
        if reel.get("title") != post.get("title"):
            errors.append(f"{rid}: título diferente do carrossel das 12:30")
        if reel.get("id") != f"{reel.get('date')}-reel-1800":
            errors.append(f"{rid}: id fora do padrão")
        if reel.get("video") != reel_video_path(reel) or reel.get("cover") != reel_cover_path(reel):
            errors.append(f"{rid}: caminho de vídeo ou capa fora do padrão")

        caption = reel.get("caption") or ""
        if not caption.endswith("Salve pra usar depois."):
            errors.append(f"{rid}: legenda precisa terminar com o pedido para salvar")
        tags = re.findall(r"#[\wÀ-ÿ]+", caption)
        if not 3 <= len(tags) <= 5:
            errors.append(f"{rid}: legenda com {len(tags)} hashtags")
        if len(caption) > 1500:
            errors.append(f"{rid}: legenda com {len(caption)} caracteres")

        blob = f"{reel.get('title', '')}\n{caption}".lower()
        for pattern in BANNED:
            if re.search(pattern, blob, flags=re.IGNORECASE):
                errors.append(f"{rid}: expressão bloqueada /{pattern}/")
        for pattern in PRICE_OR_CLAIM:
            if re.search(pattern, blob, flags=re.IGNORECASE):
                errors.append(f"{rid}: preço ou promessa bloqueada /{pattern}/")
        for brand in BRANDS:
            if re.search(rf"\b{re.escape(brand)}\b", blob):
                errors.append(f"{rid}: marca citada ({brand})")
        source = posts_by_id.get(reel.get("carousel_id"))
        if source and source.get("slot") != "12:30":
            errors.append(f"{rid}: fonte não é o carrossel das 12:30")

    if reels and (reels[0].get("date"), reels[0].get("slot")) != ("2026-12-31", "18:00"):
        errors.append("o primeiro reel precisa ser 2026-12-31 18:00")
    if len(set(ids)) != len(ids):
        errors.append("ids de reel repetidos")
    ordered = [(reel.get("date"), reel.get("slot")) for reel in reels]
    if ordered != sorted(ordered):
        errors.append("reels fora de ordem")
    if len(set(ordered)) != len(ordered):
        errors.append("dois reels no mesmo horário")
    return errors
