#!/usr/bin/env python3
"""Render a video essay from an edit list.

Each segment is normalised to a common format first, then the segments are
concatenated and the narration/music bed is mixed on top. Normalising up front
keeps the concat step reliable when the source clips disagree about resolution,
frame rate or pixel format — which they usually do.

    python3 scripts/build.py project.json -o out/essay.mp4
"""

from __future__ import annotations

import argparse
import shutil
import sys
import tempfile
from pathlib import Path

from edl import Project, Segment, probe, run

FONT_CANDIDATES = [
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
    "/System/Library/Fonts/Supplemental/Arial Bold.ttf",
    "C:/Windows/Fonts/arialbd.ttf",
]


def find_font(explicit: str | None) -> str | None:
    if explicit and Path(explicit).exists():
        return explicit
    return next((f for f in FONT_CANDIDATES if Path(f).exists()), None)


def escape_drawtext(text: str) -> str:
    for old, new in [("\\", "\\\\"), (":", "\\:"), ("'", "\u2019"), ("%", "\\%")]:
        text = text.replace(old, new)
    return text


def title_filter(seg: Segment, project: Project, font: str | None) -> str | None:
    if not seg.title or not font:
        return None
    t = seg.title
    y = {
        "bottom": f"h-text_h-{int(project.height * 0.09)}",
        "top": str(int(project.height * 0.08)),
        "center": "(h-text_h)/2",
    }.get(t.position, f"h-text_h-{int(project.height * 0.09)}")
    end = t.start + t.duration
    return (
        f"drawtext=fontfile='{font}':text='{escape_drawtext(t.text)}'"
        f":fontcolor=white:fontsize={t.size}:borderw=3:bordercolor=black@0.85"
        f":x=(w-text_w)/2:y={y}"
        f":enable='between(t,{t.start},{end})'"
    )


def build_segment(seg: Segment, project: Project, workdir: Path, font: str | None) -> Path:
    """Normalise one segment to a standalone intermediate file."""
    dur = seg.timeline_duration()
    out = workdir / f"{seg.id}.mp4"
    chain = []

    if seg.kind == "color":
        source_args = [
            "-f", "lavfi", "-t", f"{dur:.3f}",
            "-i", f"color=c={seg.color}:s={project.width}x{project.height}:r={project.fps}",
        ]
    else:
        src = project.resolve(seg.source)
        if not src.exists():
            raise FileNotFoundError(f"segment {seg.id}: missing source {src}")
        # -ss before -i seeks fast; -t after gives an accurate length.
        source_args = ["-ss", f"{seg.start:.3f}", "-i", str(src),
                       "-t", f"{(seg.end - seg.start):.3f}"]
        if seg.speed != 1.0:
            chain.append(f"setpts=PTS/{seg.speed}")

    chain += [
        f"scale={project.width}:{project.height}:force_original_aspect_ratio=decrease",
        f"pad={project.width}:{project.height}:(ow-iw)/2:(oh-ih)/2:color=black",
        "setsar=1",
        f"fps={project.fps}",
    ]
    if seg.fade_in > 0:
        chain.append(f"fade=t=in:st=0:d={seg.fade_in}")
    if seg.fade_out > 0:
        chain.append(f"fade=t=out:st={max(dur - seg.fade_out, 0):.3f}:d={seg.fade_out}")
    title = title_filter(seg, project, font)
    if title:
        chain.append(title)

    cmd = ["ffmpeg", "-y", "-v", "error", *source_args,
           "-vf", ",".join(chain), "-an",
           "-c:v", "libx264", "-preset", "medium", "-crf", "18",
           "-pix_fmt", "yuv420p", str(out)]
    run(cmd, quiet=True)
    return out


def concat(parts: list[Path], workdir: Path) -> Path:
    listing = workdir / "concat.txt"
    listing.write_text("".join(f"file '{p.resolve()}'\n" for p in parts), encoding="utf-8")
    out = workdir / "video.mp4"
    run(["ffmpeg", "-y", "-v", "error", "-f", "concat", "-safe", "0",
         "-i", str(listing), "-c", "copy", str(out)], quiet=True)
    return out


def mix_audio(project: Project, video: Path, out_path: Path, total: float) -> None:
    """Attach the audio bed: narration at full level, music ducked underneath."""
    vo = project.resolve(project.voiceover) if project.voiceover else None
    music = project.resolve(project.music) if project.music else None
    for label, path in (("voiceover", vo), ("music", music)):
        if path and not path.exists():
            raise FileNotFoundError(f"{label} not found: {path}")

    inputs = ["-i", str(video)]
    filters = []
    mix_labels = []

    if vo:
        inputs += ["-i", str(vo)]
        filters.append("[1:a]aformat=sample_rates=48000:"
                       "channel_layouts=stereo,highpass=f=80,afftdn=nf=-25,"
                       "acompressor=ratio=3:threshold=-18dB,alimiter=limit=0.95[vo]")
        mix_labels.append("[vomix]")
        if music:
            # The narration feeds both the mix and the ducking sidechain, and a
            # filter output can only be consumed once — so split it.
            filters.append("[vo]asplit=2[vomix][vokey]")
        else:
            filters.append("[vo]anull[vomix]")

    if music:
        idx = 2 if vo else 1
        # -stream_loop applies to the input that follows it, so it goes first.
        inputs += ["-stream_loop", "-1", "-i", str(music)]
        filters.append(
            f"[{idx}:a]aformat=sample_rates=48000:channel_layouts=stereo,"
            f"atrim=0:{total:.3f},asetpts=N/SR/TB,"
            f"volume={project.music_gain_db}dB[bed]"
        )
        if vo:
            # Duck the bed against the narration so speech always sits on top.
            # A deeper duck_db means a harder compression ratio.
            ratio = min(max(1.0 + abs(project.duck_db) / 2.0, 2.0), 20.0)
            filters.append(
                f"[bed][vokey]sidechaincompress=threshold=0.03:ratio={ratio:.1f}"
                f":attack=20:release=350:makeup=1[bedout]"
            )
            mix_labels.append("[bedout]")
        else:
            mix_labels.append("[bed]")

    if not mix_labels:
        shutil.copy(video, out_path)
        print("  (no audio tracks declared — copied the silent cut)")
        return

    if len(mix_labels) > 1:
        filters.append(f"{''.join(mix_labels)}amix=inputs={len(mix_labels)}:"
                       f"duration=longest:dropout_transition=0[mixed]")
        final = "[mixed]"
    else:
        final = mix_labels[0]

    filters.append(f"{final}loudnorm=I={project.loudness_lufs}:TP=-1.5:LRA=11[aout]")

    run(["ffmpeg", "-y", "-v", "error", *inputs,
         "-filter_complex", ";".join(filters),
         "-map", "0:v", "-map", "[aout]",
         "-c:v", "copy", "-c:a", "aac", "-b:a", "256k", "-ar", "48000",
         "-shortest", "-movflags", "+faststart", str(out_path)], quiet=True)


def write_srt(project: Project, path: Path) -> int:
    def stamp(t: float) -> str:
        ms = int(round(t * 1000))
        h, ms = divmod(ms, 3_600_000)
        m, ms = divmod(ms, 60_000)
        s, ms = divmod(ms, 1000)
        return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"

    lines, cursor, n = [], 0.0, 0
    for seg in project.segments:
        dur = seg.timeline_duration()
        if seg.narration.strip():
            n += 1
            lines.append(f"{n}\n{stamp(cursor)} --> {stamp(cursor + dur)}\n"
                         f"{seg.narration.strip()}\n")
        cursor += dur
    path.write_text("\n".join(lines), encoding="utf-8")
    return n


def main() -> int:
    ap = argparse.ArgumentParser(description="Render a video essay from an edit list.")
    ap.add_argument("project", help="path to the project JSON")
    ap.add_argument("-o", "--output", default="out/essay.mp4")
    ap.add_argument("--keep-temp", action="store_true", help="keep the intermediate segments")
    args = ap.parse_args()

    project = Project.load(args.project)
    out_path = Path(args.output)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    font = find_font(project.font)
    total = project.total_duration()

    print(f"Segments: {len(project.segments)}   timeline: {total:.2f}s "
          f"({project.width}x{project.height} @ {project.fps}fps)")
    if not font:
        print("  ! no font found — titles will be skipped (set \"font\" in the project)")

    workdir = Path(tempfile.mkdtemp(prefix="essay-"))
    try:
        parts = []
        for i, seg in enumerate(project.segments, 1):
            print(f"  [{i}/{len(project.segments)}] {seg.id} "
                  f"({seg.timeline_duration():.2f}s)")
            parts.append(build_segment(seg, project, workdir, font))
        print("  joining segments")
        silent = concat(parts, workdir)
        print("  mixing audio")
        mix_audio(project, silent, out_path, total)
    finally:
        if args.keep_temp:
            print(f"  intermediates kept in {workdir}")
        else:
            shutil.rmtree(workdir, ignore_errors=True)

    srt_path = out_path.with_suffix(".srt")
    cues = write_srt(project, srt_path)

    info = probe(out_path)
    print(f"\nDone: {out_path}  ({info['duration']:.2f}s, "
          f"{info['width']}x{info['height']}, {info['fps']:.2f}fps)")
    print(f"      {srt_path}  ({cues} cues — upload as a subtitle track)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
