#!/usr/bin/env python3
"""Copy rendered JPEGs into the static host folder."""

from __future__ import annotations

import argparse
import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def copy_tree(source_glob: str, out_root: Path, host_root: Path) -> int:
    count = 0
    for jpg in sorted(out_root.glob(source_glob)):
        relative = jpg.relative_to(out_root)
        dest = host_root / relative
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(jpg, dest)
        count += 1
    return count


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, default=ROOT / "out")
    parser.add_argument("--host", type=Path, default=ROOT / "host" / "media")
    args = parser.parse_args()
    if not args.out.exists():
        raise SystemExit("Nada renderizado em out/")
    count = copy_tree("*/*/slide_*.jpg", args.out, args.host)
    count += copy_tree("*/stories/*/story.jpg", args.out, args.host)
    print(f"{count} imagens em {args.host}")


if __name__ == "__main__":
    main()
