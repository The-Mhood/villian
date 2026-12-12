from __future__ import annotations

import base64
import os
import shutil
import subprocess
from pathlib import Path
from io import BytesIO

from PIL import Image
from pillow_heif import register_heif_opener
from app.ai_provider import client as provider_client, is_configured as provider_is_configured, model_for

register_heif_opener()

from app.schemas import PhotoBlueprint, VideoBlueprint, SourceReferenceCompatibility


def is_configured() -> bool:
    return provider_is_configured()


def _client():
    return provider_client()


def _image_data_url(path: Path) -> str:
    # Normalize formats (including HEIC) and bound remote payload dimensions.
    with Image.open(path) as image:
        image = image.convert("RGB")
        image.thumbnail((2048, 2048))
        buffer = BytesIO()
        image.save(buffer, format="JPEG", quality=88, optimize=True)
    encoded = base64.b64encode(buffer.getvalue()).decode("ascii")
    return f"data:image/jpeg;base64,{encoded}"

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
        model=model_for("VISION", "gpt-6.2-astra"),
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


def _sample_video_frames(path: Path, limit: int = 6) -> list[tuple[float, str]]:
    executable = shutil.which("ffmpeg")
    if not executable:
        raise RuntimeError("ffmpeg is required for AI video reference interpretation")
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
    import tempfile
    data_urls: list[tuple[float, str]] = []
    with tempfile.TemporaryDirectory(prefix="villian-reference-frames-") as temp:
        folder = Path(temp)
        for index, timestamp in enumerate(times):
            target = folder / f"frame-{index}.jpg"
            command = [executable, "-v", "error", "-ss", str(timestamp), "-i", str(path), "-frames:v", "1", "-vf", "scale=1280:-2", "-q:v", "3", str(target)]
            subprocess.run(command, capture_output=True, timeout=45, check=True)
            if target.is_file() and target.stat().st_size:
                encoded = base64.b64encode(target.read_bytes()).decode("ascii")
                data_urls.append((timestamp, f"data:image/jpeg;base64,{encoded}"))
    return data_urls

def analyze_video_with_vision(path: Path) -> VideoBlueprint:
    prompt = (
        "Act as a professional short-form video reference analyst. Inspect the ordered sampled frames from one video. "
        "Infer a detailed but evidence-bound creative blueprint. In addition to framing, apparent lens look (estimate only), "
        "zoom, focus/depth of field, lighting, exposure, color grade, sharpness, caption style, transitions, pacing, and cut density, "
        "describe: creative_objective (the apparent purpose/format such as product showcase, tutorial, talking-head, podcast, "
        "music performance, or action sequence); scene_setting (indoor/outdoor and visible environment); content_beats (ordered "
        "distinct moments that appear in the sequence); subject_actions (visible subject actions); camera_angles (observable "
        "shot angles/scales such as eye-level, low/high angle, wide, medium, close-up, over-the-shoulder); camera_movements "
        "(only if discernible, e.g. static, pan, tilt, tracking, handheld); visual_realism_notes (observable continuity, "
        "lighting/shadow, perspective, texture, and motion characteristics); shot_sequence (one structured observation per "
        "sampled frame, with shot_index, sample_time_seconds copied from the timestamp label, shot_scale, camera_angle, "
        "camera_movement, subject_action, scene_setting, lighting_character, composition_notes, continuity_notes, and "
        "confidence). These timestamps mark sample observations, not exact cut boundaries. "
        "Use null for unsupported scalar values and empty lists for unsupported list fields. Do not invent events between "
        "sampled frames, claim exact camera/lens specs, or infer audio characteristics from silent frames. Explain uncertainty "
        "and sampling limitations. Do not recommend generic flashy effects. Use duration only when independently known."
    )
    frame_data_urls = _sample_video_frames(path)
    if not frame_data_urls:
        raise RuntimeError("Could not extract sample frames from the video")
    content: list[dict[str, object]] = [{"type": "input_text", "text": prompt}]
    for index, (timestamp, frame) in enumerate(frame_data_urls, start=1):
        content.append({"type": "input_text", "text": f"Ordered sampled frame {index}; sample timestamp {timestamp:.3f} seconds."})
        content.append({"type": "input_image", "image_url": frame, "detail": "high"})
    response = _client().responses.parse(
        model=os.getenv("VILLIAN_VISION_MODEL", "gpt-6.2-astra"),
        input=[{"role": "user", "content": content}],
        text_format=VideoBlueprint,
    )
    parsed = response.output_parsed
    if not isinstance(parsed, VideoBlueprint):
        raise ValueError("Vision model did not return a valid video blueprint")
    return parsed



def compare_video_blueprints_with_vision(
    reference: VideoBlueprint,
    source: VideoBlueprint,
) -> SourceReferenceCompatibility:
    """Compare source and reference semantics using consented structured AI review."""
    prompt = (
        "You are a careful video compatibility reviewer. Compare the analyzed reference blueprint "
        "with the analyzed user's source-footage blueprint. Assess whether their creative objectives "
        "are meaningfully comparable; whether scene setting is integral to the reference objective "
        "(do not treat indoor/outdoor difference as automatically fatal); approximate coverage of "
        "ordered content beats and essential actions; observed shot scales, angles, and movement in timestamped shot_sequence (sample timestamps are not exact cut boundaries); and whether missing requirements can be adapted. "
        "Only label fundamental_mismatch when the creative objective is genuinely unrelated or an "
        "essential action/scene cannot reasonably be supplied, adapted, or generated with adequate "
        "confidence. Do not soft-stop for capture quality, resolution, imperfect lighting, framing, "
        "camera skill, ordinary duration mismatch, or an indoor/outdoor difference that is not integral. "
        "Prefer adapt or uncertain when evidence is sparse. Use high confidence only when blueprints "
        "provide clear evidence. Never promise exact identity continuity. Explain your reasoning and "
        "give concrete remedies. Return the requested structured review."
    )
    response = _client().responses.parse(
        model=os.getenv("VILLIAN_VISION_MODEL", "gpt-6.2-astra"),
        input=[{"role": "user", "content": [
            {"type": "input_text", "text": prompt},
            {"type": "input_text", "text": "REFERENCE BLUEPRINT:\\n" + reference.model_dump_json()},
            {"type": "input_text", "text": "USER SOURCE BLUEPRINT:\\n" + source.model_dump_json()},
        ]}],
        text_format=SourceReferenceCompatibility,
    )
    parsed = response.output_parsed
    if not isinstance(parsed, SourceReferenceCompatibility):
        raise ValueError("Vision model did not return a valid source-reference compatibility review")
    return parsed
