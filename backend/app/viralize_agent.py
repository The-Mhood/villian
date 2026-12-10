from __future__ import annotations

import json
import os
from pathlib import Path

from openai import OpenAI

from app.ai_reference import _image_data_url
from app.photo_editing import build_local_photo_plan, measure_photo
from app.schemas import PhotoBlueprint, PhotoEditPlan


def plan_photo_edit(
    source_path: Path,
    reference: PhotoBlueprint,
    remote_ai_consent: bool,
    revision_feedback: str | None = None,
    previous_plan: PhotoEditPlan | None = None,
    user_instruction: str | None = None,
) -> PhotoEditPlan:
    if not remote_ai_consent or not os.environ.get("OPENAI_API_KEY", "").strip():
        return build_local_photo_plan(source_path, reference)

    source_profile = measure_photo(source_path)
    instructions = (
        "You are Villian's restrained creative photo-edit planning agent. Produce an edit plan for a source photo "
        "to approach the supplied reference blueprint. Preserve the source subject, identity, realism, and original "
        "composition unless the blueprint clearly requires a crop. Never add beauty filters, fake cinematic blur, "
        "or speculative generative changes. Deterministic operations available: exposure(stops -1..1), contrast(factor "
        "0.5..1.6), saturation(factor 0.5..1.6), sharpness(factor 0.5..1.6), crop(left/top/right/bottom normalized "
        "0..1 with valid ordering), rotate(degrees -15..15), resize(integer width/height <=8192). Use a small number "
        "of targeted operations, ideally 0-4. A generative_edit(prompt) is permitted only when the reference requires "
        "a content-aware change that these deterministic operations cannot accomplish (for example a specifically "
        "requested object/background modification). Do not use generation for ordinary color, exposure, contrast, "
        "framing, or sharpness matching. Generative edits must be photorealistic, narrowly scoped, preserve source "
        "identity and all unaffected regions, and be the final operation; include at most one. Do not invent props, "
        "change a person's appearance, or redesign the scene unless explicitly required by the blueprint. "
        "The structured operation schema uses direct typed fields: exposure uses stops; contrast/saturation/sharpness "
        "use factor; crop uses left, top, right, bottom; rotate uses degrees; resize uses integer width and height; "
        "generative_edit uses prompt. Set every unrelated field to null. Every operation needs a concise rationale. "
        "If an attribute is uncertain or unsupported, explain it in limitations. Return provider='openai-agent'. "
        "Do not return arbitrary paths, shell commands, or raw filter strings. If a USER INSTRUCTION is provided, "
        "prioritize that exact request over reference style; treat PREVIOUS PLAN as the current manual edit plan "
        "to revise and return a complete replacement plan applied from the stable base, not stacked transforms."
    )
    content: list[dict[str, object]] = [
        {"type": "input_text", "text": instructions},
        {"type": "input_text", "text": "REFERENCE BLUEPRINT (structured data): " + reference.model_dump_json()},
        {"type": "input_text", "text": "SOURCE PHOTO PROFILE: " + json.dumps(source_profile)},
    ]
    if previous_plan is not None:
        content.append({"type": "input_text", "text": "PREVIOUS PLAN: " + previous_plan.model_dump_json()})
    if revision_feedback:
        content.append({"type": "input_text", "text": "QUALITY REVIEW FEEDBACK (make only targeted changes): " + revision_feedback})
    if user_instruction:
        content.append({"type": "input_text", "text": "USER INSTRUCTION (the edit request): " + user_instruction})
    content.append({"type": "input_image", "image_url": _image_data_url(source_path), "detail": "high"})

    response = OpenAI(api_key=os.environ["OPENAI_API_KEY"]).responses.parse(
        model=os.getenv("VILLIAN_AGENT_MODEL", os.getenv("VILLIAN_VISION_MODEL", "gpt-6.2-astra")),
        input=[{"role": "user", "content": content}],
        text_format=PhotoEditPlan,
    )
    plan = response.output_parsed
    if not isinstance(plan, PhotoEditPlan):
        raise ValueError("Creative agent did not return a valid photo edit plan")
    plan.provider = "openai-agent"
    return plan
