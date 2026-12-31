#!/usr/bin/env python3
"""Build one contact sheet from rendered PNG slides."""

from __future__ import annotations

import argparse
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[1]


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--date", required=True)
    parser.add_argument("--out", type=Path, default=ROOT / "out")
    parser.add_argument("--dest", type=Path, required=True)
    parser.add_argument("--cols", type=int, default=4)
    args = parser.parse_args()

    slides = sorted((args.out / args.date).glob("*/slide_*.png"))
    if not slides:
        raise SystemExit("Nenhum slide para a folha de contato.")

    thumb_w, thumb_h = 270, 338
    cols = args.cols
    rows = (len(slides) + cols - 1) // cols
    pad = 16
    label_h = 28
    sheet = Image.new(
        "RGB",
        (cols * thumb_w + (cols + 1) * pad, rows * (thumb_h + label_h) + (rows + 1) * pad),
        "#F4F3F1",
    )
    draw = ImageDraw.Draw(sheet)
    font = ImageFont.truetype(str(ROOT / "assets" / "fonts" / "Inter-Medium.ttf"), 16)

    for index, path in enumerate(slides):
        row, col = divmod(index, cols)
        x = pad + col * (thumb_w + pad)
        y = pad + row * (thumb_h + label_h + pad)
        with Image.open(path) as image:
            thumb = image.convert("RGB").resize((thumb_w, thumb_h), Image.Resampling.LANCZOS)
        sheet.paste(thumb, (x, y))
        label = f"{path.parent.name} {path.stem}"
        draw.text((x, y + thumb_h + 6), label, fill="#37383C", font=font)

    args.dest.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(args.dest, format="PNG")
    print(args.dest)


if __name__ == "__main__":
    main()
