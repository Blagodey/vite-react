"""Shared model + helpers for the video-essay pipeline."""

from __future__ import annotations

import json
import shlex
import subprocess
from dataclasses import dataclass, field
from pathlib import Path

PRESETS = {
    "youtube": {"width": 1920, "height": 1080, "fps": 30},
    "youtube4k": {"width": 3840, "height": 2160, "fps": 30},
    "vertical": {"width": 1080, "height": 1920, "fps": 30},
    "square": {"width": 1080, "height": 1080, "fps": 30},
}


def run(cmd: list[str], quiet: bool = False) -> subprocess.CompletedProcess:
    if not quiet:
        print("  $", " ".join(shlex.quote(c) for c in cmd[:6]), "..." if len(cmd) > 6 else "")
    proc = subprocess.run(cmd, capture_output=True, text=True)
    if proc.returncode != 0:
        raise RuntimeError(f"command failed: {' '.join(cmd[:3])}\n{proc.stderr[-2000:]}")
    return proc


def probe(path: str | Path) -> dict:
    """Return the first video stream's properties plus container duration."""
    proc = run(
        [
            "ffprobe", "-v", "error", "-print_format", "json",
            "-show_format", "-show_streams", str(path),
        ],
        quiet=True,
    )
    data = json.loads(proc.stdout)
    video = next((s for s in data["streams"] if s["codec_type"] == "video"), None)
    audio = next((s for s in data["streams"] if s["codec_type"] == "audio"), None)
    num, _, den = (video or {}).get("r_frame_rate", "0/1").partition("/")
    return {
        "duration": float(data["format"].get("duration", 0.0)),
        "width": int(video["width"]) if video else 0,
        "height": int(video["height"]) if video else 0,
        "fps": (float(num) / float(den)) if video and float(den or 0) else 0.0,
        "has_audio": audio is not None,
        "codec": video["codec_name"] if video else None,
    }


@dataclass
class Title:
    text: str
    start: float = 0.0
    duration: float = 3.0
    size: int = 54
    position: str = "bottom"  # bottom | top | center

    @classmethod
    def parse(cls, raw: dict | str | None) -> "Title | None":
        if raw is None:
            return None
        if isinstance(raw, str):
            return cls(text=raw)
        return cls(**raw)


@dataclass
class Segment:
    id: str
    kind: str = "clip"  # clip | color
    source: str | None = None
    start: float = 0.0  # in-point in the source
    end: float | None = None  # out-point in the source
    duration: float | None = None  # required for kind == "color"
    color: str = "black"
    speed: float = 1.0
    keep_source_audio: bool = False
    fade_in: float = 0.0
    fade_out: float = 0.0
    title: Title | None = None
    narration: str = ""  # goes into the .srt, not burned in

    @classmethod
    def parse(cls, raw: dict) -> "Segment":
        raw = dict(raw)
        raw["title"] = Title.parse(raw.get("title"))
        known = {f for f in cls.__dataclass_fields__}
        unknown = set(raw) - known
        if unknown:
            raise ValueError(f"segment {raw.get('id', '?')}: unknown keys {sorted(unknown)}")
        return cls(**raw)

    def timeline_duration(self) -> float:
        """Length this segment occupies on the finished timeline."""
        if self.kind == "color":
            if self.duration is None:
                raise ValueError(f"segment {self.id}: colour segments need a duration")
            return self.duration
        if self.end is None:
            raise ValueError(f"segment {self.id}: clip segments need an end")
        return (self.end - self.start) / self.speed


@dataclass
class Project:
    segments: list[Segment]
    width: int = 1920
    height: int = 1080
    fps: int = 30
    voiceover: str | None = None
    music: str | None = None
    music_gain_db: float = -20.0
    duck_db: float = -11.0
    loudness_lufs: float = -14.0
    font: str | None = None
    root: Path = field(default=Path("."))

    @classmethod
    def load(cls, path: str | Path) -> "Project":
        path = Path(path)
        raw = json.loads(path.read_text(encoding="utf-8"))
        out = raw.get("output", {})
        preset = PRESETS.get(out.get("preset", "youtube"), PRESETS["youtube"])
        audio = raw.get("audio", {})
        root = path.parent
        return cls(
            segments=[Segment.parse(s) for s in raw["segments"]],
            width=int(out.get("width", preset["width"])),
            height=int(out.get("height", preset["height"])),
            fps=int(out.get("fps", preset["fps"])),
            voiceover=audio.get("voiceover"),
            music=audio.get("music"),
            music_gain_db=float(audio.get("music_gain_db", -20.0)),
            duck_db=float(audio.get("duck_db", -11.0)),
            loudness_lufs=float(audio.get("loudness_lufs", -14.0)),
            font=raw.get("font"),
            root=root,
        )

    def resolve(self, rel: str) -> Path:
        candidate = Path(rel)
        return candidate if candidate.is_absolute() else (self.root / candidate)

    def total_duration(self) -> float:
        return sum(s.timeline_duration() for s in self.segments)
