from __future__ import annotations

import json
import re
import shutil
import subprocess
from fractions import Fraction
from math import gcd
from pathlib import Path
from typing import Any

from app.media_utils import file_sha256, find_media_executable
from app.schemas import Confidence, PlannedVideoOperation, VideoBlueprint, VideoEditPlan


def probe_video(path: Path) -> dict[str, Any]:
    executable = find_media_executable("ffprobe")
    if not executable:
        raise RuntimeError("ffprobe is required for video processing")
    command = [executable, "-v", "error", "-show_entries", "format=duration:stream=codec_type,codec_name,width,height,avg_frame_rate,r_frame_rate,duration", "-of", "json", str(path)]
    result = subprocess.run(command, capture_output=True, text=True, timeout=45, check=True)
    payload = json.loads(result.stdout)
    streams = payload.get("streams", [])
    video = next((item for item in streams if item.get("codec_type") == "video" and item.get("width") and item.get("height")), None)
    audio = next((item for item in streams if item.get("codec_type") == "audio"), None)
    if not video:
        raise ValueError("Input file does not contain a readable video stream")
    width, height = int(video["width"]), int(video["height"])
    divisor = gcd(width, height)
    fps = None
    try:
        fps = float(Fraction(str(video.get("avg_frame_rate") or video.get("r_frame_rate"))))
        if fps <= 0:
            fps = None
    except (ValueError, ZeroDivisionError):
        fps = None
    duration_raw = payload.get("format", {}).get("duration") or video.get("duration")
    duration = float(duration_raw) if duration_raw else None
    return {
        "width": width,
        "height": height,
        "aspect_ratio": f"{width // divisor}:{height // divisor}",
        "fps": fps,
        "duration_seconds": duration,
        "audio_present": audio is not None,
        "audio_codec": audio.get("codec_name") if audio else None,
        "video_codec": video.get("codec_name"),
    }


def _parse_aspect_ratio(value: str | None) -> float | None:
    if not value:
        return None
    match = re.fullmatch(r"(\d+(?:\.\d+)?):(\d+(?:\.\d+)?)", value.strip())
    if not match:
        return None
    width, height = float(match.group(1)), float(match.group(2))
    return width / height if width > 0 and height > 0 else None


def build_local_video_plan(source_path: Path, reference: VideoBlueprint) -> VideoEditPlan:
    profile = probe_video(source_path)
    operations: list[PlannedVideoOperation] = []
    limitations: list[str] = [
        "Local video planning uses stream metadata only. Visual style, subject framing, scene cuts, motion, and audio quality require AI interpretation.",
    ]
    target_duration = reference.target_duration_seconds
    source_duration = profile["duration_seconds"]
    if target_duration and source_duration and target_duration < source_duration - 0.5:
        if target_duration / source_duration >= 0.5:
            operations.append(PlannedVideoOperation(
                operation="trim",
                start_seconds=0.0,
                end_seconds=round(target_duration, 3),
                rationale="Trim the source duration toward the reference duration without time-stretching.",
                confidence=reference.confidence,
            ))
        else:
            limitations.append("The reference is less than half the source duration; local planner avoids an aggressive trim without scene understanding.")
    elif target_duration and source_duration and target_duration > source_duration + 0.5:
        limitations.append("The source is shorter than the reference; local planner does not synthesize or time-stretch footage.")

    target_fps = reference.source_frame_rate_fps
    source_fps = profile["fps"]
    if target_fps and source_fps and 15 <= target_fps <= 60 and abs(target_fps - source_fps) >= 2:
        operations.append(PlannedVideoOperation(
            operation="set_fps",
            fps=round(target_fps, 3),
            rationale="Match the reference's measured frame rate using standard frame conversion.",
            confidence=reference.confidence,
        ))

    target_aspect = _parse_aspect_ratio(reference.aspect_ratio)
    source_aspect = profile["width"] / profile["height"]
    if target_aspect and abs(target_aspect / source_aspect - 1) <= 0.15 and abs(target_aspect / source_aspect - 1) > 0.01:
        if source_aspect > target_aspect:
            crop_width = target_aspect / source_aspect
            left = (1 - crop_width) / 2
            operations.append(PlannedVideoOperation(
                operation="crop",
                left=round(left, 5),
                top=0.0,
                right=round(1 - left, 5),
                bottom=1.0,
                rationale="Apply a small centered crop to align aspect ratio with the reference.",
                confidence=Confidence.LOW,
            ))
        else:
            crop_height = source_aspect / target_aspect
            top = (1 - crop_height) / 2
            operations.append(PlannedVideoOperation(
                operation="crop",
                left=0.0,
                top=round(top, 5),
                right=1.0,
                bottom=round(1 - top, 5),
                rationale="Apply a small centered crop to align aspect ratio with the reference.",
                confidence=Confidence.LOW,
            ))
    elif target_aspect and abs(target_aspect / source_aspect - 1) > 0.15:
        limitations.append("Reference aspect ratio differs substantially; local planner avoids a risky center crop without subject-aware framing.")

    summary = "Apply conservative metadata-driven video adjustments." if operations else "No comparable safe metadata adjustments are justified; avoiding speculative video edits."
    return VideoEditPlan(summary=summary, operations=operations, confidence=reference.confidence, limitations=limitations, provider="local-planner")


def validate_video_operation(operation: PlannedVideoOperation, profile: dict[str, Any]) -> None:
    params = operation.parameters
    if operation.operation == "trim":
        if set(params) != {"start_seconds", "end_seconds"} or params["start_seconds"] < 0 or params["end_seconds"] <= params["start_seconds"]:
            raise ValueError("Trim requires a non-negative start and a valid start/end time range")
        duration = profile.get("duration_seconds")
        if duration is not None and params["end_seconds"] > duration + 0.05:
            raise ValueError("Trim end exceeds source duration")
    elif operation.operation == "crop":
        if set(params) != {"left", "top", "right", "bottom"}:
            raise ValueError("Crop requires normalized left, top, right and bottom")
        left, top, right, bottom = (params[key] for key in ("left", "top", "right", "bottom"))
        if not (0 <= left < right <= 1 and 0 <= top < bottom <= 1):
            raise ValueError("Crop bounds must be normalized and ordered")
        if (right - left) * (bottom - top) < 0.1:
            raise ValueError("Crop may not remove more than 90% of source area")
    elif operation.operation == "resize":
        if set(params) != {"width", "height"} or not (2 <= params["width"] <= 8192 and 2 <= params["height"] <= 8192 and int(params["width"]) == params["width"] and int(params["height"]) == params["height"] and int(params["width"]) % 2 == 0 and int(params["height"]) % 2 == 0):
            raise ValueError("Resize requires even integer width and height within 2..8192")
    elif operation.operation == "exposure":
        if set(params) != {"stops"} or not -1 <= params["stops"] <= 1:
            raise ValueError("Exposure requires stops between -1 and 1")
    elif operation.operation in {"contrast", "saturation", "sharpness"}:
        if set(params) != {"factor"} or not 0.5 <= params["factor"] <= 1.6:
            raise ValueError(f"{operation.operation} requires factor between 0.5 and 1.6")
    elif operation.operation == "set_fps":
        if set(params) != {"fps"} or not 15 <= params["fps"] <= 60:
            raise ValueError("Frame rate must be between 15 and 60 fps")
    elif operation.operation == "audio_volume":
        if set(params) != {"volume_factor"} or not 0 <= params["volume_factor"] <= 2:
            raise ValueError("Audio volume factor must be between 0 and 2")
        if not profile.get("audio_present"):
            raise ValueError("Cannot apply audio volume to a video without an audio stream")
    elif operation.operation == "audio_fade":
        if not params or not (params.get("fade_in_seconds", 0) > 0 or params.get("fade_out_seconds", 0) > 0):
            raise ValueError("Audio fade requires a positive fade-in or fade-out duration")
        if not profile.get("audio_present"):
            raise ValueError("Cannot apply audio fade to a video without an audio stream")
        duration = profile.get("duration_seconds")
        if duration and any(value is not None and value > duration for value in (operation.fade_in_seconds, operation.fade_out_seconds)):
            raise ValueError("Audio fade duration cannot exceed the source video duration")


def _even(value: float) -> int:
    rounded = int(round(value))
    return rounded if rounded % 2 == 0 else rounded - 1


def _video_filters(operations: list[PlannedVideoOperation], profile: dict[str, Any]) -> tuple[list[str], list[str], float | None]:
    video_filters: list[str] = []
    audio_filters: list[str] = []
    target_duration = profile.get("duration_seconds")
    for operation in operations:
        params = operation.parameters
        name = operation.operation
        if name == "trim":
            start, end = params["start_seconds"], params["end_seconds"]
            video_filters.extend([f"trim=start={start:.3f}:end={end:.3f}", "setpts=PTS-STARTPTS"])
            if profile.get("audio_present"):
                audio_filters.extend([f"atrim=start={start:.3f}:end={end:.3f}", "asetpts=PTS-STARTPTS"])
            target_duration = end - start
        elif name == "crop":
            width, height = profile["width"], profile["height"]
            x = _even(params["left"] * width)
            y = _even(params["top"] * height)
            crop_width = _even((params["right"] - params["left"]) * width)
            crop_height = _even((params["bottom"] - params["top"]) * height)
            crop_width = max(2, _even(min(crop_width, width - x)))
            crop_height = max(2, _even(min(crop_height, height - y)))
            video_filters.append(f"crop={crop_width}:{crop_height}:{x}:{y}")
            source_ratio = width / height
            crop_ratio = crop_width / crop_height
            if abs(crop_ratio / source_ratio - 1) <= 0.005:
                # Aspect-preserving zoom crops are scaled back to the source canvas resolution.
                video_filters.append(f"scale={width}:{height}")
            else:
                profile["width"], profile["height"] = crop_width, crop_height
        elif name == "resize":
            width, height = int(params["width"]), int(params["height"])
            video_filters.append(f"scale={width}:{height}:force_original_aspect_ratio=decrease")
            video_filters.append(f"pad={width}:{height}:(ow-iw)/2:(oh-ih)/2")
            profile["width"], profile["height"] = width, height
        elif name == "exposure":
            video_filters.append(f"exposure=exposure={params['stops']:.3f}:gamma=1.0")
        elif name == "contrast":
            video_filters.append(f"eq=contrast={params['factor']:.3f}")
        elif name == "saturation":
            video_filters.append(f"eq=saturation={params['factor']:.3f}")
        elif name == "sharpness":
            amount = params["factor"] - 1.0
            video_filters.append(f"unsharp=5:5:{amount:.3f}:5:5:0.0")
        elif name == "set_fps":
            video_filters.append(f"fps={params['fps']:.3f}")
        elif name == "audio_volume":
            audio_filters.append(f"volume={params['volume_factor']:.3f}")
        elif name == "audio_fade":
            fade_in = params.get("fade_in_seconds", 0)
            fade_out = params.get("fade_out_seconds", 0)
            if fade_in > 0:
                audio_filters.append(f"afade=t=in:st=0:d={fade_in:.3f}")
            if fade_out > 0 and target_duration:
                audio_filters.append(f"afade=t=out:st={max(0, target_duration - fade_out):.3f}:d={fade_out:.3f}")
    return video_filters, audio_filters, target_duration


def apply_video_plan(source_path: Path, output_path: Path, plan: VideoEditPlan) -> dict[str, bool | float | str]:
    profile = probe_video(source_path)
    for operation in plan.operations:
        validate_video_operation(operation, profile)
    # Avoid mutating the probed source profile while calculating filters.
    working_profile = dict(profile)
    video_filters, audio_filters, target_duration = _video_filters(plan.operations, working_profile)
    if int(working_profile["width"]) % 2 or int(working_profile["height"]) % 2:
        video_filters.append("scale=trunc(iw/2)*2:trunc(ih/2)*2")

    executable = find_media_executable("ffmpeg")
    if not executable:
        raise RuntimeError("ffmpeg is required for video rendering")
    command = [executable, "-y", "-v", "error", "-i", str(source_path), "-map", "0:v:0", "-map", "0:a?"]
    if video_filters:
        command.extend(["-vf", ",".join(video_filters)])
    if audio_filters:
        command.extend(["-af", ",".join(audio_filters)])
    if target_duration and not any(operation.operation == "trim" for operation in plan.operations):
        command.extend(["-t", f"{target_duration:.3f}"])
    command.extend(["-c:v", "libx264", "-preset", "medium", "-crf", "18", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", str(output_path)])
    output_path.parent.mkdir(parents=True, exist_ok=True)
    original_hash = file_sha256(source_path)
    subprocess.run(command, capture_output=True, timeout=600, check=True)

    rendered_profile = probe_video(output_path)
    # Decode the complete rendered stream, not just container metadata.
    ffmpeg = find_media_executable("ffmpeg")
    subprocess.run([ffmpeg, "-v", "error", "-i", str(output_path), "-f", "null", "-"], capture_output=True, timeout=600, check=True)
    original_preserved = file_sha256(source_path) == original_hash
    return {
        "output_decodes": True,
        "source_original_preserved": original_preserved,
        "output_resolution": f"{rendered_profile['width']}x{rendered_profile['height']}",
        "output_duration_seconds": round(rendered_profile["duration_seconds"] or 0, 3),
        "output_frame_rate_fps": round(rendered_profile["fps"] or 0, 3),
        "output_audio_present": rendered_profile["audio_present"],
        "output_file_bytes": output_path.stat().st_size,
    }
