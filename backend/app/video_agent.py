from __future__ import annotations

import json
import os
from pathlib import Path

from openai import OpenAI

from app.ai_reference import _sample_video_frames
from app.schemas import VideoBlueprint, VideoEditPlan
from app.video_editing import build_local_video_plan, probe_video


def plan_video_edit(
    source_path: Path,
    reference: VideoBlueprint,
    remote_ai_consent: bool,
    revision_feedback: str | None = None,
    previous_plan: VideoEditPlan | None = None,
    user_instruction: str | None = None,
) -> VideoEditPlan:
    if not remote_ai_consent or not os.environ.get("OPENAI_API_KEY", "").strip():
        return build_local_video_plan(source_path, reference)

    source_profile = probe_video(source_path)
    frames = _sample_video_frames(source_path, limit=4)
    instructions = (
        "You are Villian's restrained creative video-edit planner. Match the supplied reference blueprint using "
        "the source video's sampled frames and stream profile. Preserve subject identity, natural motion, source "
        "scene integrity and audio unless the blueprint clearly justifies a specific change. Do not generate new "
        "footage or add captions/props. Choose only typed operations: trim(start_seconds,end_seconds), "
        "crop(left,top,right,bottom normalized 0..1), resize(integer width,height <=8192), exposure(stops -1..1), "
        "contrast/saturation/sharpness(factor 0.5..1.6), set_fps(fps 15..60), audio_volume(volume_factor 0..2), "
        "audio_fade(fade_in_seconds and/or fade_out_seconds 0..5). Do not use audio operations if source has no audio. "
        "Set unrelated operation fields to null. Use at most 0-5 targeted operations. Avoid aggressive trims or crops "
        "when scene/subject framing is uncertain. Never return raw FFmpeg filter strings, shell commands, arbitrary "
        "paths, or untyped parameters. Include concise rationale and limitations. Return provider='openai-agent'. "
        "If a USER INSTRUCTION is present, prioritize the exact requested adjustment; treat PREVIOUS PLAN as the "
        "current manual plan to revise, returning a complete replacement plan applied from the stable base rather "
        "than stacking transforms."
    )
    content: list[dict[str, object]] = [
        {"type": "input_text", "text": instructions},
        {"type": "input_text", "text": "REFERENCE VIDEO BLUEPRINT: " + reference.model_dump_json()},
        {"type": "input_text", "text": "SOURCE VIDEO PROFILE: " + json.dumps(source_profile)},
    ]
    if previous_plan is not None:
        content.append({"type": "input_text", "text": "PREVIOUS PLAN: " + previous_plan.model_dump_json()})
    if revision_feedback:
        content.append({"type": "input_text", "text": "QUALITY REVIEW FEEDBACK (target only the identified issue): " + revision_feedback})
    if user_instruction:
        content.append({"type": "input_text", "text": "USER INSTRUCTION (the edit request): " + user_instruction})
    content.extend({"type": "input_image", "image_url": frame, "detail": "high"} for frame in frames)

    response = OpenAI(api_key=os.environ["OPENAI_API_KEY"]).responses.parse(
        model=os.getenv("VILLIAN_AGENT_MODEL", "gpt-6.2-astra"),
        input=[{"role": "user", "content": content}],
        text_format=VideoEditPlan,
    )
    plan = response.output_parsed
    if not isinstance(plan, VideoEditPlan):
        raise ValueError("Creative agent did not return a valid video edit plan")
    plan.provider = "openai-agent"
    return plan
