from __future__ import annotations

import json
import re
import shutil
import subprocess
from fractions import Fraction
from math import gcd
from pathlib import Path
from typing import Any

from PIL import Image, ImageFilter, ImageStat, UnidentifiedImageError

from app.media_utils import find_media_executable
from app.schemas import Confidence, PhotoBlueprint, VideoBlueprint


def analyze_photo(path: Path) -> PhotoBlueprint:
    """Measure objective photo properties without claiming visual scene understanding."""
    with Image.open(path) as image:
        image.load()
        width, height = image.size
        rgb = image.convert("RGB")
        stats = ImageStat.Stat(rgb)
        contrast = sum(stats.stddev) / (3 * 255)
        exif = image.getexif()
        focal = exif.get(37386)  # EXIF focal length in mm
        exposure_time = exif.get(33434)  # EXIF shutter duration in seconds
        focal_mm = float(focal) if focal is not None else None
        exposure_seconds = float(exposure_time) if exposure_time is not None else None
        ratio = width / height if height else 0
        orientation = "landscape" if ratio > 1.05 else "portrait" if ratio < 0.95 else "square"
        saturation = ImageStat.Stat(rgb.convert("HSV")).mean[1] / 255
        sharpness = ImageStat.Stat(rgb.convert("L").filter(ImageFilter.FIND_EDGES)).mean[0] / 255
        mean_luminance = ImageStat.Stat(rgb.convert("L")).mean[0] / 255
        limitations = [
            "Subject, composition intent, lighting setup, focus point, and depth of field require AI visual interpretation; this local pass does not infer them.",
            "Focal length and shutter duration are reported only when present in EXIF metadata. Actual focal length is not equivalent focal length.",
        ]
        return PhotoBlueprint(
            composition=f"{orientation} orientation ({width}×{height})",
            crop=f"source aspect ratio {width}:{height}",
            focal_length_mm=focal_mm,
            exposure_time_seconds=exposure_seconds,
            measured_contrast=round(contrast, 4),
            measured_saturation=round(saturation, 4),
            measured_sharpness=round(sharpness, 4),
            mean_luminance=round(mean_luminance, 4),
            confidence=Confidence.LOW,
            limitations=limitations,
        )


def analyze_video(path: Path) -> VideoBlueprint:
    """Extract objective container/stream data when ffprobe is installed."""
    executable = find_media_executable("ffprobe")
    limitations = [
        "This local pass measures stream metadata and, when FFmpeg is available, estimates scene-cut timestamps. Scene understanding, camera/lens look, lighting, and grade interpretation require a vision agent.",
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
    frame_rate = None
    if video:
        width, height = int(video["width"]), int(video["height"])
        divisor = gcd(width, height)
        aspect = f"{width // divisor}:{height // divisor}"
        try:
            frame_rate = float(Fraction(str(video.get("avg_frame_rate") or video.get("r_frame_rate"))))
            if frame_rate <= 0:
                frame_rate = None
        except (ValueError, ZeroDivisionError):
            frame_rate = None
    cut_timestamps: list[float] = []
    cut_density = None
    ffmpeg = find_media_executable("ffmpeg")
    if ffmpeg and video and duration and duration > 0:
        scene_command = [
            ffmpeg, "-hide_banner", "-i", str(path), "-vf",
            "select='gt(scene,0.35)',showinfo", "-an", "-f", "null", "-",
        ]
        try:
            scene_result = subprocess.run(
                scene_command, capture_output=True, text=True, timeout=120, check=False,
            )
            if scene_result.returncode == 0:
                timestamps = re.findall(r"pts_time:\s*(-?\d+(?:\.\d+)?)", scene_result.stderr or "")
                cut_timestamps = sorted({
                    round(float(value), 3) for value in timestamps
                    if 0 < float(value) < duration
                })
                # Cut rate is normalized to cuts per second and bounded to the schema range.
                cut_density = min(1.0, len(cut_timestamps) / duration)
            else:
                limitations.append("FFmpeg scene-cut detection failed; cut timing is unavailable.")
        except (subprocess.SubprocessError, OSError):
            limitations.append("FFmpeg scene-cut detection failed; cut timing is unavailable.")

    return VideoBlueprint(
        aspect_ratio=aspect,
        source_frame_rate_fps=frame_rate,
        target_duration_seconds=duration,
        cut_density=cut_density,
        cut_timestamps_seconds=cut_timestamps,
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
