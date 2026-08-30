#!/usr/bin/env python3
"""Inventory a folder of source clips and optionally stub out an edit list.

    python3 scripts/scan.py clips/
    python3 scripts/scan.py clips/ --stub project.json --take 4
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from edl import probe

EXTENSIONS = {".mp4", ".mov", ".mkv", ".webm", ".m4v", ".avi"}


def collect(folder: Path) -> list[tuple[Path, dict]]:
    found = sorted(p for p in folder.rglob("*") if p.suffix.lower() in EXTENSIONS)
    out = []
    for path in found:
        try:
            out.append((path, probe(path)))
        except Exception as exc:  # a broken file shouldn't abort the whole scan
            print(f"  ! {path.name}: {exc}", file=sys.stderr)
    return out


def stub(clips: list[tuple[Path, dict]], root: Path, take: float) -> dict:
    segments = []
    for path, info in clips:
        length = min(take, max(info["duration"], 0.5))
        # Start a little way in — the first frames of a cut are often the worst.
        start = min(1.0, max(info["duration"] - length, 0.0))
        segments.append({
            "id": path.stem[:24],
            "source": str(path.relative_to(root)) if root in path.parents else str(path),
            "start": round(start, 2),
            "end": round(start + length, 2),
            "fade_in": 0.3,
            "fade_out": 0.3,
            "narration": "",
        })
    return {
        "output": {"preset": "youtube"},
        "audio": {"voiceover": "assets/vo.wav", "music": None,
                  "music_gain_db": -20, "duck_db": -11},
        "segments": segments,
    }


def main() -> int:
    ap = argparse.ArgumentParser(description="Inventory source clips.")
    ap.add_argument("folder")
    ap.add_argument("--stub", help="write a starter project JSON to this path")
    ap.add_argument("--take", type=float, default=4.0,
                    help="seconds to take from each clip in the stub (default 4)")
    args = ap.parse_args()

    folder = Path(args.folder)
    if not folder.is_dir():
        print(f"not a folder: {folder}", file=sys.stderr)
        return 1

    clips = collect(folder)
    if not clips:
        print("no video files found")
        return 1

    total = sum(i["duration"] for _, i in clips)
    print(f"{len(clips)} clips, {total / 60:.1f} min total\n")
    print(f"{'file':<40} {'dur':>8} {'size':>11} {'fps':>6}  audio")
    for path, info in clips:
        print(f"{path.name[:40]:<40} {info['duration']:>7.2f}s "
              f"{info['width']:>5}x{info['height']:<5} {info['fps']:>5.1f}  "
              f"{'yes' if info['has_audio'] else 'no'}")

    sizes = {(i["width"], i["height"]) for _, i in clips}
    if len(sizes) > 1:
        print(f"\nMixed resolutions ({len(sizes)}) — the build normalises them "
              f"to the project size, letterboxing where the aspect differs.")

    if args.stub:
        data = stub(clips, folder.parent if folder.parent != Path("") else Path("."), args.take)
        Path(args.stub).write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n",
                                   encoding="utf-8")
        print(f"\nWrote {args.stub} — {len(data['segments'])} segments to edit by hand.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
