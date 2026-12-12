from __future__ import annotations

import json
import os
from pathlib import Path

from app.ai_provider import client as provider_client, is_configured as provider_is_configured, model_for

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
    if not remote_ai_consent or not provider_is_configured():
        return build_local_video_plan(source_path, reference)

    source_profile = probe_video(source_path)
    sampled_frames = _sample_video_frames(source_path, limit=4)
    instructions = (
        "You are Villian's restrained creative video-edit planner. Match the supplied reference blueprint using "
        "the source video's timestamped sampled frames and stream profile. The reference blueprint may contain "
        "shot_sequence: ordered reference observations with approximate sample timestamps, shot scale, camera angle, "
        "camera movement, subject action, setting, lighting, composition, and continuity notes. Treat these as a "
        "coverage/editing target and observations, not exact cut boundaries. Return a structured shot_coverage entry for every reference shot: reference_shot_index and reference_time_seconds copied from the blueprint; coverage as source_match_possible, adaptation_needed, generation_needed, or uncertain; optional suggested_source_time_seconds only when a sampled source frame provides a defensible approximate match; and a concise rationale. For coverage=generation_needed, also return generation_prompt as a self-contained, detailed video-generation prompt (40-4000 characters) specifying the exact visual beat, subject action, scene, framing, camera angle/movement, lighting, look, realism, and continuity constraints needed to fill that reference gap. It must be directly usable by a text/image-to-video model without needing access to the reference video frames; include practical artifact-avoidance guidance. Set generation_prompt to null for all other coverage values. Use generation_needed only when a needed visual cannot be produced from the available source and would require new footage; do not imply generation is available now. Use uncertain rather than inventing a match. Map source moments to reference beats "
        "where supported; favor preserving source moments that already fit, and do not claim missing angles are "
        "created by these deterministic operations. Identify limitations when the current source cannot provide "
        "the reference's coverage; generated coverage belongs to a separate generation-provider layer and is not "
        "available in this planner. Preserve subject identity, natural motion, source scene integrity and audio "
        "unless the blueprint clearly justifies a specific change. Do not generate new footage or add captions/props. "
        "Choose only typed operations: trim(start_seconds,end_seconds), crop(left,top,right,bottom normalized 0..1), "
        "resize(integer width,height <=8192), exposure(stops -1..1), contrast/saturation/sharpness(factor 0.5..1.6), "
        "set_fps(fps 15..60), audio_volume(volume_factor 0..2), audio_fade(fade_in_seconds and/or fade_out_seconds 0..5). "
        "Do not use audio operations if source has no audio. Set unrelated operation fields to null. Use at most 0-5 "
        "targeted operations. Avoid aggressive trims or crops when scene/subject framing is uncertain. Never return "
        "raw FFmpeg filter strings, shell commands, arbitrary paths, or untyped parameters. Include concise rationale "
        "and limitations. Return provider='openai-agent'. If a USER INSTRUCTION is present, prioritize the exact "
        "requested adjustment; treat PREVIOUS PLAN as the current manual plan to revise, returning a complete "
        "replacement plan applied from the stable base rather than stacking transforms."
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
    for index, (timestamp, frame_data_url) in enumerate(sampled_frames, start=1):
        content.append({
            "type": "input_text",
            "text": f"Ordered source sample {index}; timestamp {timestamp:.3f} seconds.",
        })
        content.append({"type": "input_image", "image_url": frame_data_url, "detail": "high"})

    response = provider_client().responses.parse(
        model=model_for("AGENT", "gpt-6.2-astra"),
        input=[{"role": "user", "content": content}],
        text_format=VideoEditPlan,
    )
    plan = response.output_parsed
    if not isinstance(plan, VideoEditPlan):
        raise ValueError("Creative agent did not return a valid video edit plan")
    plan.provider = "openai-agent"
    return plan
