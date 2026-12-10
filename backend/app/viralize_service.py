from __future__ import annotations

import json
import os
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

from app.photo_editing import apply_photo_plan, build_local_photo_plan, validate_operation
from app.quality_evaluator import review_photo_quality
from app.schemas import PhotoBlueprint, PhotoEditPlan, PhotoQualityReview, ViralizePhotoResponse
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


def _quality_checks_from_review(review: PhotoQualityReview, revision_attempts: int) -> dict[str, bool | float | str]:
    checks: dict[str, bool | float | str] = {
        "ai_review_passed": review.passed,
        "ai_realism_score": review.realism_score,
        "ai_plan_adherence_score": review.plan_adherence_score,
        "ai_review_summary": review.summary,
        "ai_revision_attempts": revision_attempts,
    }
    if review.identity_preserved is not None:
        checks["ai_identity_preserved"] = review.identity_preserved
    if review.artifact_flags:
        checks["ai_artifact_flags"] = json.dumps(review.artifact_flags)
    return checks


def run_photo_viralize(
    project_id: str,
    project_directory: Path,
    source_asset_id: str,
    reference_asset_id: str,
    source_path: Path,
    reference_blueprint: PhotoBlueprint,
    previous_edit_state: dict[str, object],
    remote_ai_consent: bool,
) -> ViralizePhotoResponse:
    run_id = uuid4().hex
    snapshot_id = uuid4().hex
    plan = plan_photo_edit(source_path, reference_blueprint, remote_ai_consent)
    if len(plan.operations) > 12:
        raise ValueError("Creative plan exceeded the maximum operation count")
    for operation in plan.operations:
        validate_operation(operation)

    snapshot = {
        "snapshot_id": snapshot_id,
        "created_at": datetime.now(timezone.utc).isoformat(),
        "reason": "before-viralize",
        "project_id": project_id,
        "source_asset_id": source_asset_id,
        "edit_state": previous_edit_state,
    }
    _atomic_json(project_directory / "snapshots" / f"{snapshot_id}.json", snapshot)

    suffix = source_path.suffix.lower()
    if suffix in {".heic", ".tif", ".tiff"}:
        suffix = ".jpg"
    if suffix not in {".jpg", ".jpeg", ".png", ".webp"}:
        suffix = ".jpg"
    renders = project_directory / "renders"
    renders.mkdir(parents=True, exist_ok=True)
    output_relative = Path("renders") / f"{run_id}{suffix}"
    output_path = project_directory / output_relative
    temporary_output = renders / f".{run_id}.tmp{suffix}"

    quality_review: PhotoQualityReview | None = None
    revision_attempts = 0
    used_local_fallback = False
    try:
        while True:
            temporary_output.unlink(missing_ok=True)
            quality_checks = apply_photo_plan(source_path, temporary_output, plan)
            if not quality_checks.get("output_decodes") or not quality_checks.get("source_original_preserved"):
                raise RuntimeError("Photo render failed a required quality check")

            if plan.provider != "openai-agent" or not remote_ai_consent:
                break

            quality_review = review_photo_quality(source_path, temporary_output, reference_blueprint, plan)
            if quality_review.passed:
                quality_checks.update(_quality_checks_from_review(quality_review, revision_attempts))
                break

            if revision_attempts == 0 and quality_review.revision_instructions:
                previous_plan = plan
                plan = plan_photo_edit(
                    source_path,
                    reference_blueprint,
                    remote_ai_consent=True,
                    revision_feedback=quality_review.revision_instructions,
                    previous_plan=previous_plan,
                )
                revision_attempts += 1
                for operation in plan.operations:
                    validate_operation(operation)
                continue

            # If the bounded AI revision fails QC, choose the conservative local plan rather than shipping the rejected result.
            plan = build_local_photo_plan(source_path, reference_blueprint)
            plan.summary = "AI-directed plan did not pass quality review; using conservative local measured adjustments."
            plan.limitations.append("The AI reviewer rejected its candidate after one targeted revision; final output uses the local deterministic plan.")
            quality_checks = apply_photo_plan(source_path, temporary_output, plan)
            quality_checks["ai_review_rejected_plan"] = True
            quality_checks["ai_revision_attempts"] = revision_attempts
            used_local_fallback = True
            break

        if not quality_checks.get("output_decodes") or not quality_checks.get("source_original_preserved"):
            raise RuntimeError("Final photo render failed a required quality check")
        os.replace(temporary_output, output_path)
    except Exception:
        temporary_output.unlink(missing_ok=True)
        raise

    next_edit_state: dict[str, object] = {
        "mode": "viralize",
        "run_id": run_id,
        "source_asset_id": source_asset_id,
        "reference_asset_id": reference_asset_id,
        "snapshot_id": snapshot_id,
        "output_path": output_relative.as_posix(),
        "plan": plan.model_dump(mode="json"),
        "quality_review": quality_review.model_dump(mode="json") if quality_review else None,
        "quality_checks": quality_checks,
        "created_at": datetime.now(timezone.utc).isoformat(),
    }
    message = (
        "AI quality review rejected the agent plan; Villian used a conservative local fallback and preserved the source."
        if used_local_fallback
        else "VIRALIZE created a new photo edit from the original source and saved a recovery snapshot."
    )
    return ViralizePhotoResponse(
        status="ready",
        run_id=run_id,
        source_asset_id=source_asset_id,
        reference_asset_id=reference_asset_id,
        snapshot_id=snapshot_id,
        output_url=f"/api/projects/{project_id}/renders/{run_id}",
        plan=plan,
        edit_state=next_edit_state,
        quality_review=quality_review,
        quality_checks=quality_checks,
        message=message,
    )
