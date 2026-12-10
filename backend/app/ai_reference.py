from __future__ import annotations

import base64
import os
import shutil
import subprocess
from pathlib import Path

from openai import OpenAI
from pydantic import ValidationError

from app.schemas import PhotoBlueprint, VideoBlueprint


def is_configured() -> bool:
    return bool(os.environ.get("OPENAI_API_KEY", "").strip())


def _client() -> OpenAI:
    return OpenAI(api_key=os.environ["OPENAI_API_KEY"])


def _image_data_url(path: Path) -> str:
    suffix = path.suffix.lower()
    mime = "image/png" if suffix == ".png" else "image/webp" if suffix == ".webp" else "image/jpeg"
    encoded = base64.b64encode(path.read_bytes()).decode("ascii")
    return f"data:{mime};base64,{encoded}"


def analyze_photo_with_vision(path: Path) -> PhotoBlueprint:
    prompt = (
        "Act as a careful professional photography reference analyst. Describe only visual properties "
        "supported by this image. Build a practical creative blueprint, not a flattering generic prompt. "
        "Assess composition, crop/framing, perspective, apparent lens look (clearly an estimate), focus, "
        "depth of field, blur, subject separation, lighting direction/quality, exposure, white balance, "
        "grade, contrast, saturation, sharpness, and texture. Do not invent EXIF facts or exact focal length. "
        "Set numeric fields only when meaningfully estimable; otherwise null. Confidence reflects visual "
        "certainty. Mention uncertain/inaccessible attributes in limitations. Avoid recommendations for "
        "beautification or artificial cinematic effects."
    )
    response = _client().responses.parse(
        model=os.getenv("VILLIAN_VISION_MODEL", "gpt-6-astra"),
        input=[{"role": "user", "content": [
            {"type": "input_text", "text": prompt},
            {"type": "input_image", "image_url": _image_data_url(path), "detail": "high"},
        ]}],
        text_format=PhotoBlueprint,
    )
    parsed = response.output_parsed
    if not isinstance(parsed, PhotoBlueprint):
        raise ValueError("Vision model did not return a valid photo blueprint")
    return parsed


def _sample_video_frames(path: Path, limit: int = 6) -> list[Path]:
    executable = shutil.which("ffmpeg")
    if not executable:
        raise RuntimeError("ffmpeg is required for AI video reference interpretation")
    # Sample a small evenly spaced set; ffprobe supplies duration without loading full footage.
    probe = shutil.which("ffprobe")
    duration = 0.0
    if probe:
        result = subprocess.run(
            [probe, "-v", "error", "-show_entries", "format=duration", "-of", "default=noprint_wrappers=1:nokey=1", str(path)],
            capture_output=True, text=True, timeout=30, check=True,
        )
        try:
            duration = max(0.0, float(result.stdout.strip()))
        except ValueError:
            duration = 0.0
    times = [duration * (index + 1) / (limit + 1) for index in range(limit)] if duration else [0.5]
    frames: list[Path] = []
    # Temporary files remain inside the user's local project cache only for the call lifecycle.
    import tempfile
    with tempfile.TemporaryDirectory(prefix="villian-reference-frames-") as temp:
        folder = Path(temp)
        for index, timestamp in enumerate(times):
            target = folder / f"frame-{index}.jpg"
            command = [executable, "-v", "error", "-ss", str(timestamp), "-i", str(path), "-frames:v", "1", "-vf", "scale=1280:-2", "-q:v", "3", str(target)]
            subprocess.run(command, capture_output=True, timeout=45, check=True)
            if target.is_file() and target.stat().st_size:
                frames.append(target)
        # Convert to bytes-backed images before the temporary folder closes.
        copied: list[Path] = []
        for index, frame in enumerate(frames):
            output = Path(tempfile.gettempdir()) / f"villian-ai-ref-{os.getpid()}-{index}.jpg"
            output.write_bytes(frame.read_bytes())
            copied.append(output)
        return copied


def analyze_video_with_vision(path: Path) -> VideoBlueprint:
    prompt = (
        "Act as a professional short-form video reference analyst. Inspect the provided ordered sampled frames "
        "from one video. Infer a useful creative blueprint: framing, apparent lens look (estimate only), zoom, "
        "focus/depth of field, lighting, exposure, color grade, sharpness, caption style, transitions, pacing, "
        "cut density, and audio profile only when evidence supports it. Do not claim exact camera/lens specs or "
        "audio characteristics from silent frames. Keep unsupported values null and explain limitations. "
        "Do not recommend generic flashy effects or fabricate motion/audio that frames cannot show. "
        "Use duration only when independently known; frame sequence can support broad editorial observations."
    )
    frame_paths = _sample_video_frames(path)
    try:
        content: list[dict[str, object]] = [{"type": "input_text", "text": prompt}]
        content.extend({"type": "input_image", "image_url": _image_data_url(frame), "detail": "high"} for frame in frame_paths)
        response = _client().responses.parse(
            model=os.getenv("VILLIAN_VISION_MODEL", "gpt-6-astra"),
            input=[{"role": "user", "content": content}],
            text_format=VideoBlueprint,
        )
        parsed = response.output_parsed
        if not isinstance(parsed, VideoBlueprint):
            raise ValueError("Vision model did not return a valid video blueprint")
        return parsed
    finally:
        for frame in frame_paths:
            frame.unlink(missing_ok=True)
