from __future__ import annotations

import json
import os
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

from app.schemas import PlannedReferenceShotCoverage, VideoBlueprint, VideoEditPlan, VideoQualityReview, ViralizeVideoResponse
from app.video_agent import plan_video_edit
from app.video_editing import apply_video_plan, probe_video, validate_video_operation
from app.video_quality_evaluator import review_video_quality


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


def _quality_checks_from_review(review: VideoQualityReview, revision_attempts: int) -> dict[str, bool | float | str]:
    checks: dict[str, bool | float | str] = {
        "ai_review_passed": review.passed,
        "ai_visual_consistency_score": review.visual_consistency_score,
        "ai_plan_adherence_score": review.plan_adherence_score,
        "ai_review_summary": review.summary,
        "ai_revision_attempts": revision_attempts,
    }
    if review.motion_consistency is not None:
        checks["ai_motion_consistency"] = review.motion_consistency
    if review.audio_stream_retained is not None:
        checks["ai_audio_stream_retained"] = review.audio_stream_retained
    if review.artifact_flags:
        checks["ai_artifact_flags"] = json.dumps(review.artifact_flags)
    return checks


def reconcile_shot_coverage(plan: VideoEditPlan, reference_blueprint: VideoBlueprint, source_duration_seconds: float | None) -> VideoEditPlan:
    """Align planner coverage to reference shots, replacing missing/invalid matches with uncertainty."""
    if not reference_blueprint.shot_sequence:
        plan.shot_coverage = []
        return plan

    by_index = {shot.reference_shot_index: shot for shot in plan.shot_coverage}
    trim = next((operation for operation in plan.operations if operation.operation == "trim"), None)
    selected_source_start = trim.start_seconds if trim is not None else 0.0
    selected_source_end = trim.end_seconds if trim is not None else source_duration_seconds
    reconciled = []
    for reference_shot in reference_blueprint.shot_sequence:
        candidate = by_index.get(reference_shot.shot_index)
        if candidate is None or abs(candidate.reference_time_seconds - reference_shot.sample_time_seconds) > 0.02:
            reconciled.append(PlannedReferenceShotCoverage(
                reference_shot_index=reference_shot.shot_index,
                reference_time_seconds=reference_shot.sample_time_seconds,
                coverage="uncertain",
                suggested_source_time_seconds=None,
                rationale="Planner coverage was missing or its timestamp did not align with the reference; source matching remains unverified.",
            ))
            continue
        suggested_time = candidate.suggested_source_time_seconds
        outside_source = suggested_time is not None and source_duration_seconds is not None and suggested_time > source_duration_seconds
        outside_selected_trim = suggested_time is not None and (
            suggested_time < selected_source_start
            or (selected_source_end is not None and suggested_time >= selected_source_end)
        )
        if outside_source or outside_selected_trim:
            candidate.coverage = "uncertain"
            candidate.suggested_source_time_seconds = None
            candidate.rationale = (
                "Suggested source timestamp falls outside the selected trim window; matching remains unverified."
                if outside_selected_trim
                else "Suggested source timestamp falls outside the source duration; matching remains unverified."
            )
        candidate.reference_time_seconds = reference_shot.sample_time_seconds
        reconciled.append(candidate)
    plan.shot_coverage = reconciled
    return plan


def run_video_viralize(
    project_id: str,
    project_directory: Path,
    source_asset_id: str,
    reference_asset_id: str,
    source_path: Path,
    reference_blueprint: VideoBlueprint,
    previous_edit_state: dict[str, object],
    remote_ai_consent: bool,
) -> ViralizeVideoResponse:
    run_id = uuid4().hex
    snapshot_id = uuid4().hex
    source_profile = probe_video(source_path)
    plan = plan_video_edit(source_path, reference_blueprint, remote_ai_consent)
    plan = reconcile_shot_coverage(plan, reference_blueprint, source_profile.get('duration_seconds'))
    if len(plan.operations) > 12:
        raise ValueError("Creative video plan exceeded the maximum operation count")
    for operation in plan.operations:
        validate_video_operation(operation, source_profile)

    snapshot = {
        "snapshot_id": snapshot_id,
        "created_at": datetime.now(timezone.utc).isoformat(),
        "reason": "before-viralize",
        "project_id": project_id,
        "source_asset_id": source_asset_id,
        "edit_state": previous_edit_state,
    }
    _atomic_json(project_directory / "snapshots" / f"{snapshot_id}.json", snapshot)

    renders = project_directory / "renders"
    renders.mkdir(parents=True, exist_ok=True)
    output_relative = Path("renders") / f"{run_id}.mp4"
    output_path = project_directory / output_relative
    temporary_output = renders / f".{run_id}.tmp.mp4"

    quality_review: VideoQualityReview | None = None
    revision_attempts = 0
    used_local_fallback = False
    try:
        while True:
            temporary_output.unlink(missing_ok=True)
            quality_checks = apply_video_plan(source_path, temporary_output, plan)
            if not quality_checks.get("output_decodes") or not quality_checks.get("source_original_preserved"):
                raise RuntimeError("Video render failed a required decode or source-preservation check")

            if plan.provider != "openai-agent" or not remote_ai_consent:
                break

            quality_review = review_video_quality(source_path, temporary_output, reference_blueprint, plan)
            if quality_review.passed:
                quality_checks.update(_quality_checks_from_review(quality_review, revision_attempts))
                break

            if revision_attempts == 0 and quality_review.revision_instructions:
                previous_plan = plan
                plan = plan_video_edit(
                    source_path,
                    reference_blueprint,
                    remote_ai_consent=True,
                    revision_feedback=quality_review.revision_instructions,
                    previous_plan=previous_plan,
                )
                plan = reconcile_shot_coverage(plan, reference_blueprint, source_profile.get("duration_seconds"))
                revision_attempts += 1
                if len(plan.operations) > 12:
                    raise ValueError("Revised creative video plan exceeded the maximum operation count")
                for operation in plan.operations:
                    validate_video_operation(operation, source_profile)
                continue

            plan = build_local_video_plan(source_path, reference_blueprint)
            plan = reconcile_shot_coverage(plan, reference_blueprint, source_profile.get("duration_seconds"))
            plan.summary = "AI-directed video plan did not pass quality review; using conservative local metadata edits."
            plan.limitations.append("The AI reviewer rejected its candidate after one targeted revision; final output uses the local metadata-driven plan.")
            temporary_output.unlink(missing_ok=True)
            quality_checks = apply_video_plan(source_path, temporary_output, plan)
            quality_checks["ai_review_rejected_plan"] = True
            quality_checks["ai_revision_attempts"] = revision_attempts
            used_local_fallback = True
            break

        if not quality_checks.get("output_decodes") or not quality_checks.get("source_original_preserved"):
            raise RuntimeError("Final video render failed a required quality check")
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
        "AI video quality review rejected the agent plan; Villian used a conservative local fallback and preserved the source."
        if used_local_fallback
        else "VIRALIZE created a new video edit from the original source and saved a recovery snapshot."
    )
    return ViralizeVideoResponse(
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
