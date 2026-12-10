from __future__ import annotations

import os
from pathlib import Path

from openai import OpenAI

from app.ai_reference import _sample_video_frames
from app.schemas import VideoBlueprint, VideoEditPlan, VideoQualityReview
from app.video_editing import probe_video


def review_video_quality(
    source_path: Path,
    rendered_path: Path,
    reference: VideoBlueprint,
    plan: VideoEditPlan,
) -> VideoQualityReview:
    source_profile = probe_video(source_path)
    rendered_profile = probe_video(rendered_path)
    audio_stream_retained = source_profile["audio_present"] == rendered_profile["audio_present"]
    instructions = (
        "You are Villian's independent video quality-control reviewer. Compare the source and candidate using the "
        "ordered sampled frames, the reference blueprint, and the applied edit plan. Evaluate visual consistency "
        "across frames, natural motion, visible artifacts, subject identity preservation, and plan adherence. Fail "
        "if the candidate introduces visible synthetic artifacts, unnatural temporal inconsistency, materially "
        "changes subject identity, or deviates from the plan. Scores are 0..1; a pass requires visual consistency "
        "and plan adherence >=0.75 and motion_consistency not false. Do not claim to hear audio; audio preservation "
        "is measured from stream metadata and will be supplied separately. If it fails, provide concise targeted "
        "revision instructions, not a full restyle. Return a short summary without hidden reasoning."
    )
    content: list[dict[str, object]] = [
        {"type": "input_text", "text": instructions},
        {"type": "input_text", "text": "REFERENCE VIDEO BLUEPRINT: " + reference.model_dump_json()},
        {"type": "input_text", "text": "APPLIED VIDEO PLAN: " + plan.model_dump_json()},
        {"type": "input_text", "text": f"SOURCE STREAM PROFILE: {source_profile}"},
        {"type": "input_text", "text": f"OUTPUT STREAM PROFILE: {rendered_profile}"},
        {"type": "input_text", "text": f"Audio stream retained: {audio_stream_retained}"},
    ]
    content.extend({"type": "input_image", "image_url": frame, "detail": "high"} for frame in _sample_video_frames(source_path, limit=4))
    content.extend({"type": "input_image", "image_url": frame, "detail": "high"} for frame in _sample_video_frames(rendered_path, limit=4))
    response = OpenAI(api_key=os.environ["OPENAI_API_KEY"]).responses.parse(
        model=os.getenv("VILLIAN_QC_MODEL", os.getenv("VILLIAN_AGENT_MODEL", "gpt-6.2-astra")),
        input=[{"role": "user", "content": content}],
        text_format=VideoQualityReview,
    )
    review = response.output_parsed
    if not isinstance(review, VideoQualityReview):
        raise ValueError("Video quality evaluator did not return a valid review")
    review.audio_stream_retained = audio_stream_retained
    if not audio_stream_retained:
        review.passed = False
    return review
