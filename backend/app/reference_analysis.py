from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path
from typing import Any

from PIL import Image, ImageStat, UnidentifiedImageError

from app.schemas import Confidence, PhotoBlueprint, VideoBlueprint


def analyze_photo(path: Path) -> PhotoBlueprint:
    """Measure observable photo properties; do not hallucinate scene/lens attributes."""
    with Image.open(path) as image:
        image.load()
        width, height = image.size
        rgb = image.convert("RGB")
        stats = ImageStat.Stat(rgb)
        means = stats.mean
        luminance = (0.2126 * means[0] + 0.7152 * means[1] + 0.0722 * means[2]) / 255
        contrast = sum(stats.stddev) / (3 * 255)
        exif = image.getexif()
        focal = exif.get(37386)  # EXIF focal length in mm
        focal_mm = float(focal) if isinstance(focal, (int, float)) else None
        exposure = exif.get(33434)
        exposure_value = float(exposure) if isinstance(exposure, (int, float)) else None
        ratio = width / height if height else 0
        orientation = "landscape" if ratio > 1.05 else "portrait" if ratio < 0.95 else "square"
        limitations = [
            "Subject, composition intent, lighting setup, focus point, and depth of field require visual AI interpretation; this local pass does not claim to infer them.",
            "Focal length and exposure are reported only when present in EXIF metadata.",
        ]
        return PhotoBlueprint(
            composition=f"{orientation} orientation ({width}×{height})",
            crop=f"source aspect ratio {width}:{height}",
            focal_length_equivalent_mm=focal_mm,
            exposure=exposure_value,
            contrast=round(contrast, 4),
            saturation=round((max(means) - min(means)) / 255, 4),
            confidence=Confidence.MEDIUM,
            limitations=limitations,
        )


def analyze_video(path: Path) -> VideoBlueprint:
    """Extract objective container/stream data when ffprobe is installed."""
    executable = shutil.which("ffprobe")
    limitations = [
        "This local pass measures stream metadata only; scene understanding, cut detection, camera/lens look, lighting, and color-grade interpretation require a later vision agent.",
    ]
    if not executable:
        return VideoBlueprint(confidence=Confidence.LOW, limitations=limitations + ["ffprobe is not installed; video metadata analysis is unavailable."])
    command = [
        executable, "-v", "error", "-show_entries",
        "format=duration:stream=width,height,avg_frame_rate,r_frame_rate",
        "-of", "json", str(path),
    ]
    try:
        result = subprocess.run(command, capture_output=True, text=True, timeout=30, check=True)
        payload: dict[str, Any] = json.loads(result.stdout)
    except (subprocess.SubprocessError, json.JSONDecodeError, OSError):
        return VideoBlueprint(confidence=Confidence.LOW, limitations=limitations + ["ffprobe could not read this file."])
    streams = payload.get("streams", [])
    video = next((stream for stream in streams if stream.get("width") and stream.get("height")), None)
    duration_raw = payload.get("format", {}).get("duration")
    duration = float(duration_raw) if duration_raw else None
    aspect = None
    if video:
        width, height = int(video["width"]), int(video["height"])
        aspect = f"{width}:{height}"
    return VideoBlueprint(
        aspect_ratio=aspect,
        target_duration_seconds=duration,
        confidence=Confidence.MEDIUM if video and duration else Confidence.LOW,
        limitations=limitations,
    )


def analyze_reference(path: Path, media_kind: str) -> PhotoBlueprint | VideoBlueprint:
    if not path.is_file():
        raise FileNotFoundError("Reference asset is missing")
    if media_kind == "photo":
        try:
            return analyze_photo(path)
        except (UnidentifiedImageError, OSError) as exc:
            raise ValueError("The reference photo could not be decoded") from exc
    if media_kind == "video":
        return analyze_video(path)
    raise ValueError("Unsupported reference media kind")
