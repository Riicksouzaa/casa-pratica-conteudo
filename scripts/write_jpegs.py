#!/usr/bin/env python3
"""Write the JPEG next to every rendered PNG. Same settings as render.py."""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from render import write_jpeg  # noqa: E402


def main() -> None:
    pngs = sorted((ROOT / "out").rglob("*.png"))
    if not pngs:
        raise SystemExit("Nenhum PNG em out/")
    for path in pngs:
        write_jpeg(path)
    print(f"{len(pngs)} JPEG escritos")


if __name__ == "__main__":
    main()
