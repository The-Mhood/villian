from __future__ import annotations

import os
from pathlib import Path

from openai import OpenAI

from app.ai_reference import _image_data_url
from app.schemas import PhotoBlueprint, PhotoEditPlan, PhotoQualityReview


def review_photo_quality(
    source_path: Path,
    rendered_path: Path,
    reference: PhotoBlueprint,
    plan: PhotoEditPlan,
) -> PhotoQualityReview:
    instructions = (
        "You are Villian's independent photo quality-control reviewer. Compare the untouched source photo and "
        "the candidate edited photo. Judge realism, source-subject/identity preservation when discernible, visible "
        "artifacts, unwanted changes, and adherence to the reference blueprint and plan. Avoid subjective taste "
        "judgments unrelated to the stated goal. Fail if the edit looks synthetic, introduces visible artifacts, "
        "unintentionally alters a clear subject identity, or deviates materially from the requested plan. "
        "Use scores from 0 to 1. A pass requires realism and plan adherence at least 0.75 and no known identity "
        "loss. Keep artifact flags concrete. If it fails, write brief targeted revision instructions that correct "
        "only the identified problem; do not request a whole-image restyle. If identity cannot be assessed from the "
        "content, identity_preserved may be null. Return a concise summary, not hidden reasoning."
    )
    response = OpenAI(api_key=os.environ["OPENAI_API_KEY"]).responses.parse(
        model=os.getenv("VILLIAN_QC_MODEL", os.getenv("VILLIAN_AGENT_MODEL", "gpt-6.2-astra")),
        input=[{"role": "user", "content": [
            {"type": "input_text", "text": instructions},
            {"type": "input_text", "text": "REFERENCE BLUEPRINT: " + reference.model_dump_json()},
            {"type": "input_text", "text": "APPLIED PLAN: " + plan.model_dump_json()},
            {"type": "input_image", "image_url": _image_data_url(source_path), "detail": "high"},
            {"type": "input_image", "image_url": _image_data_url(rendered_path), "detail": "high"},
        ]}],
        text_format=PhotoQualityReview,
    )
    review = response.output_parsed
    if not isinstance(review, PhotoQualityReview):
        raise ValueError("Quality evaluator did not return a valid review")
    return review
