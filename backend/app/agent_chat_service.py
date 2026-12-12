from __future__ import annotations

import json
import os
import shutil
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

from app.image_generation import generate_or_edit_photo
from app.ai_provider import is_configured as provider_is_configured
from app.manual_edit_service import _resolve_base
from app.media_utils import file_sha256
from app.photo_editing import apply_photo_plan, build_local_photo_plan, evaluate_photo_output, validate_operation
from app.quality_evaluator import review_photo_quality
from app.schemas import (
    AgentChatPhotoResponse,
    AgentChatVideoResponse,
    Confidence,
    PhotoBlueprint,
    PhotoEditPlan,
    PhotoQualityReview,
    PlannedPhotoOperation,
    PlannedVideoOperation,
    VideoBlueprint,
    VideoEditPlan,
    VideoQualityReview,
)
from app.video_agent import plan_video_edit
from app.video_editing import apply_video_plan, probe_video, validate_video_operation
from app.video_quality_evaluator import review_video_quality
from app.viralize_agent import plan_photo_edit


def _atomic_json(destination: Path, payload: dict[str, object]) -> None:
    destination.parent.mkdir(parents=True, exist_ok=True)
    fd, temp_name = tempfile.mkstemp(prefix="villian-", suffix=".tmp", dir=destination.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            json.dump(payload, stream, indent=2, ensure_ascii=False)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temp_name, destination)
    finally:
        if os.path.exists(temp_name):
            os.unlink(temp_name)


def _history(current_state: dict[str, object], source_asset_id: str, mode: str, user_message: str, reply: str) -> list[dict[str, str]]:
    if current_state.get("source_asset_id") == source_asset_id and current_state.get("mode") == mode:
        prior = current_state.get("chat_history")
        history = [item for item in prior if isinstance(item, dict) and item.get("role") in {"user", "assistant"} and isinstance(item.get("content"), str)] if isinstance(prior, list) else []
    else:
        history = []
    history.extend([{"role": "user", "content": user_message}, {"role": "assistant", "content": reply}])
    return history[-40:]


def _prior_photo_plan(current_state: dict[str, object], source_asset_id: str) -> PhotoEditPlan | None:
    if current_state.get("source_asset_id") != source_asset_id or current_state.get("mode") != "manual-photo":
        return None
    value = current_state.get("manual_plan")
    if not isinstance(value, dict):
        return None
    try:
        return PhotoEditPlan.model_validate(value)
    except ValueError:
        return None


def _prior_video_plan(current_state: dict[str, object], source_asset_id: str) -> VideoEditPlan | None:
    if current_state.get("source_asset_id") != source_asset_id or current_state.get("mode") != "manual-video":
        return None
    value = current_state.get("manual_plan")
    if not isinstance(value, dict):
        return None
    try:
        return VideoEditPlan.model_validate(value)
    except ValueError:
        return None


def _current_output_path(project_directory: Path, current_state: dict[str, object], source_asset_id: str, fallback_path: Path) -> Path:
    if current_state.get("source_asset_id") == source_asset_id and current_state.get("mode") in {"manual-photo", "manual-video"}:
        output_relative = current_state.get("output_path")
        if output_relative:
            try:
                return _resolve_base(project_directory, source_asset_id, str(output_relative), {}, "photo")[0]
            except (ValueError, FileNotFoundError):
                pass
    return fallback_path


def _photo_quality_checks(review: PhotoQualityReview, attempts: int) -> dict[str, bool | float | str]:
    checks: dict[str, bool | float | str] = {
        "ai_review_passed": review.passed,
        "ai_realism_score": review.realism_score,
        "ai_plan_adherence_score": review.plan_adherence_score,
        "ai_review_summary": review.summary,
        "ai_revision_attempts": attempts,
    }
    if review.identity_preserved is not None:
        checks["ai_identity_preserved"] = review.identity_preserved
    if review.artifact_flags:
        checks["ai_artifact_flags"] = json.dumps(review.artifact_flags)
    return checks


def _video_quality_checks(review: VideoQualityReview, attempts: int) -> dict[str, bool | float | str]:
    checks: dict[str, bool | float | str] = {
        "ai_review_passed": review.passed,
        "ai_visual_consistency_score": review.visual_consistency_score,
        "ai_plan_adherence_score": review.plan_adherence_score,
        "ai_review_summary": review.summary,
        "ai_revision_attempts": attempts,
    }
    if review.motion_consistency is not None:
        checks["ai_motion_consistency"] = review.motion_consistency
    if review.audio_stream_retained is not None:
        checks["ai_audio_stream_retained"] = review.audio_stream_retained
    if review.artifact_flags:
        checks["ai_artifact_flags"] = json.dumps(review.artifact_flags)
    return checks


def run_photo_agent_chat(
    project_id: str,
    project_directory: Path,
    source_asset_id: str,
    source_relative_path: str,
    source_original_path: Path,
    current_edit_state: dict[str, object],
    reference_blueprint: PhotoBlueprint,
    user_message: str,
    remote_ai_consent: bool,
) -> AgentChatPhotoResponse:
    if not remote_ai_consent:
        raise ValueError("Agent chat requires explicit consent to send the source photo and candidate frames to the selected remote AI provider")
    if not provider_is_configured():
        raise RuntimeError("Agent chat requires the selected AI provider API key configured locally")

    base_path, base_relative = _resolve_base(project_directory, source_asset_id, source_relative_path, current_edit_state, "photo")
    previous_plan = _prior_photo_plan(current_edit_state, source_asset_id)
    plan = plan_photo_edit(base_path, reference_blueprint, True, previous_plan=previous_plan, user_instruction=user_message)
    if len(plan.operations) > 12:
        raise ValueError("Agent chat photo plan exceeded the maximum operation count")
    if any(operation.operation == "generative_edit" for operation in plan.operations) and not remote_ai_consent:
        raise ValueError("Generative photo edits require explicit remote consent")
    for operation in plan.operations:
        validate_operation(operation)

    run_id, snapshot_id = uuid4().hex, uuid4().hex
    snapshot = {
        "snapshot_id": snapshot_id,
        "created_at": datetime.now(timezone.utc).isoformat(),
        "reason": "before-agent-chat-photo",
        "project_id": project_id,
        "source_asset_id": source_asset_id,
        "edit_state": current_edit_state,
    }
    _atomic_json(project_directory / "snapshots" / f"{snapshot_id}.json", snapshot)

    suffix = base_path.suffix.lower()
    if suffix in {".heic", ".tif", ".tiff"}:
        suffix = ".jpg"
    if suffix not in {".jpg", ".jpeg", ".png", ".webp"}:
        suffix = ".jpg"
    renders = project_directory / "renders"
    renders.mkdir(parents=True, exist_ok=True)
    output_relative = Path("renders") / f"{run_id}{suffix}"
    output_path = project_directory / output_relative
    temporary_output = renders / f".{run_id}.tmp{suffix}"
    temporary_intermediate = renders / f".{run_id}.ai-input{suffix}"
    original_hash = file_sha256(source_original_path)

    quality_review: PhotoQualityReview | None = None
    attempts = 0
    used_fallback = False
    try:
        while True:
            temporary_output.unlink(missing_ok=True)
            temporary_intermediate.unlink(missing_ok=True)
            generation = plan.operations[-1] if plan.operations and plan.operations[-1].operation == "generative_edit" else None
            deterministic_ops = plan.operations[:-1] if generation else plan.operations
            deterministic_plan = PhotoEditPlan(summary=plan.summary, operations=deterministic_ops, confidence=plan.confidence, limitations=plan.limitations, provider=plan.provider)
            if generation:
                if not generation.prompt:
                    raise ValueError("Agent chat generative operation is missing a scoped prompt")
                apply_photo_plan(base_path, temporary_intermediate, deterministic_plan)
                image_model = generate_or_edit_photo(temporary_intermediate, generation.prompt, temporary_output)
                quality_checks = evaluate_photo_output(base_path, temporary_output)
                quality_checks["generative_edit_used"] = True
                quality_checks["image_edit_model"] = image_model
            else:
                quality_checks = apply_photo_plan(base_path, temporary_output, plan)
                quality_checks["generative_edit_used"] = False
            quality_checks["source_asset_preserved"] = file_sha256(source_original_path) == original_hash
            if not quality_checks.get("output_decodes") or not quality_checks.get("source_asset_preserved"):
                raise RuntimeError("Agent chat photo candidate failed output/source integrity checks")

            quality_review = review_photo_quality(base_path, temporary_output, reference_blueprint, plan)
            if quality_review.passed:
                quality_checks.update(_photo_quality_checks(quality_review, attempts))
                break

            if attempts == 0 and quality_review.revision_instructions:
                previous = plan
                plan = plan_photo_edit(base_path, reference_blueprint, True, revision_feedback=quality_review.revision_instructions, previous_plan=previous, user_instruction=user_message)
                attempts += 1
                if len(plan.operations) > 12:
                    raise ValueError("Revised agent chat photo plan exceeded the maximum operation count")
                for operation in plan.operations:
                    validate_operation(operation)
                continue

            # Preserve the user's existing edit when the requested candidate fails QC.
            previous_output = _current_output_path(project_directory, current_edit_state, source_asset_id, base_path)
            shutil.copyfile(previous_output, temporary_output)
            quality_checks = evaluate_photo_output(base_path, temporary_output)
            quality_checks["source_asset_preserved"] = file_sha256(source_original_path) == original_hash
            quality_checks["generative_edit_used"] = False
            quality_checks["ai_review_rejected_plan"] = True
            quality_checks["ai_revision_attempts"] = attempts
            used_fallback = True
            break
        os.replace(temporary_output, output_path)
    except Exception:
        temporary_output.unlink(missing_ok=True)
        temporary_intermediate.unlink(missing_ok=True)
        raise

    reply = (
        "The requested edit did not pass quality review after one targeted revision. I preserved the previous result instead of shipping the rejected candidate."
        if used_fallback
        else plan.summary
    )
    history = _history(current_edit_state, source_asset_id, "manual-photo", user_message, reply)
    next_edit_state: dict[str, object] = {
        "mode": "manual-photo",
        "source_asset_id": source_asset_id,
        "base_output_path": base_relative,
        "output_path": output_relative.as_posix(),
        "manual_plan": plan.model_dump(mode="json"),
        "agent_chat_history": history,
        "chat_history": history,
        "last_agent_instruction": user_message,
        "snapshot_id": snapshot_id,
        "quality_review": quality_review.model_dump(mode="json") if quality_review else None,
        "quality_checks": quality_checks,
        "created_at": datetime.now(timezone.utc).isoformat(),
    }
    return AgentChatPhotoResponse(
        status="ready",
        run_id=run_id,
        snapshot_id=snapshot_id,
        output_url=f"/api/projects/{project_id}/renders/{run_id}",
        edit_state=next_edit_state,
        plan=plan,
        quality_review=quality_review,
        quality_checks=quality_checks,
        agent_reply=reply,
        message="The photo agent updated the manual edit state from a stable base and saved a recovery snapshot.",
    )


def run_video_agent_chat(
    project_id: str,
    project_directory: Path,
    source_asset_id: str,
    source_relative_path: str,
    source_original_path: Path,
    current_edit_state: dict[str, object],
    reference_blueprint: VideoBlueprint,
    user_message: str,
    remote_ai_consent: bool,
) -> AgentChatVideoResponse:
    if not remote_ai_consent:
        raise ValueError("Agent chat requires explicit consent to send sampled source/output frames to the selected remote AI provider")
    if not provider_is_configured():
        raise RuntimeError("Agent chat requires the selected AI provider API key configured locally")

    base_path, base_relative = _resolve_base(project_directory, source_asset_id, source_relative_path, current_edit_state, "video")
    previous_plan = _prior_video_plan(current_edit_state, source_asset_id)
    source_profile = probe_video(base_path)
    plan = plan_video_edit(base_path, reference_blueprint, True, previous_plan=previous_plan, user_instruction=user_message)
    if len(plan.operations) > 12:
        raise ValueError("Agent chat video plan exceeded the maximum operation count")
    for operation in plan.operations:
        validate_video_operation(operation, source_profile)

    run_id, snapshot_id = uuid4().hex, uuid4().hex
    snapshot = {
        "snapshot_id": snapshot_id,
        "created_at": datetime.now(timezone.utc).isoformat(),
        "reason": "before-agent-chat-video",
        "project_id": project_id,
        "source_asset_id": source_asset_id,
        "edit_state": current_edit_state,
    }
    _atomic_json(project_directory / "snapshots" / f"{snapshot_id}.json", snapshot)

    renders = project_directory / "renders"
    renders.mkdir(parents=True, exist_ok=True)
    output_relative = Path("renders") / f"{run_id}.mp4"
    output_path = project_directory / output_relative
    temporary_output = renders / f".{run_id}.tmp.mp4"
    original_hash = file_sha256(source_original_path)

    quality_review: VideoQualityReview | None = None
    attempts = 0
    used_fallback = False
    try:
        while True:
            temporary_output.unlink(missing_ok=True)
            quality_checks = apply_video_plan(base_path, temporary_output, plan)
            quality_checks["source_asset_preserved"] = file_sha256(source_original_path) == original_hash
            if not quality_checks.get("output_decodes") or not quality_checks.get("source_asset_preserved"):
                raise RuntimeError("Agent chat video candidate failed output/source integrity checks")

            quality_review = review_video_quality(base_path, temporary_output, reference_blueprint, plan)
            if quality_review.passed:
                quality_checks.update(_video_quality_checks(quality_review, attempts))
                break

            if attempts == 0 and quality_review.revision_instructions:
                previous = plan
                plan = plan_video_edit(base_path, reference_blueprint, True, revision_feedback=quality_review.revision_instructions, previous_plan=previous, user_instruction=user_message)
                attempts += 1
                if len(plan.operations) > 12:
                    raise ValueError("Revised agent chat video plan exceeded the maximum operation count")
                for operation in plan.operations:
                    validate_video_operation(operation, source_profile)
                continue

            previous_output = _current_output_path(project_directory, current_edit_state, source_asset_id, base_path)
            shutil.copyfile(previous_output, temporary_output)
            quality_checks = {
                "output_decodes": True,
                "source_original_preserved": True,
                "source_asset_preserved": file_sha256(source_original_path) == original_hash,
                "output_resolution": str(source_profile.get("width")) + "x" + str(source_profile.get("height")),
                "output_duration_seconds": source_profile.get("duration_seconds") or 0,
                "output_frame_rate_fps": source_profile.get("fps") or 0,
                "output_audio_present": bool(source_profile.get("audio_present")),
                "output_file_bytes": temporary_output.stat().st_size,
                "ai_review_rejected_plan": True,
                "ai_revision_attempts": attempts,
            }
            used_fallback = True
            break
        os.replace(temporary_output, output_path)
    except Exception:
        temporary_output.unlink(missing_ok=True)
        raise

    reply = (
        "The requested edit did not pass quality review after one targeted revision. I preserved the previous result instead of shipping the rejected candidate."
        if used_fallback
        else plan.summary
    )
    history = _history(current_edit_state, source_asset_id, "manual-video", user_message, reply)
    next_edit_state: dict[str, object] = {
        "mode": "manual-video",
        "source_asset_id": source_asset_id,
        "base_output_path": base_relative,
        "output_path": output_relative.as_posix(),
        "manual_plan": plan.model_dump(mode="json"),
        "agent_chat_history": history,
        "chat_history": history,
        "last_agent_instruction": user_message,
        "snapshot_id": snapshot_id,
        "quality_review": quality_review.model_dump(mode="json") if quality_review else None,
        "quality_checks": quality_checks,
        "created_at": datetime.now(timezone.utc).isoformat(),
    }
    return AgentChatVideoResponse(
        status="ready",
        run_id=run_id,
        snapshot_id=snapshot_id,
        output_url=f"/api/projects/{project_id}/renders/{run_id}",
        edit_state=next_edit_state,
        plan=plan,
        quality_review=quality_review,
        quality_checks=quality_checks,
        agent_reply=reply,
        message="The video agent updated the manual edit state from a stable base and saved a recovery snapshot.",
    )
