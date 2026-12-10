from __future__ import annotations

import json
import os
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

from app.media_utils import file_sha256
from app.photo_editing import apply_photo_plan, validate_operation
from app.schemas import Confidence, ManualEditResponse, PhotoEditPlan, PlannedPhotoOperation, PlannedVideoOperation, VideoEditPlan
from app.video_editing import apply_video_plan, probe_video, validate_video_operation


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


def _safe_relative_path(project_directory: Path, value: object) -> Path:
    relative = Path(str(value))
    if relative.is_absolute() or ".." in relative.parts:
        raise ValueError("Edit state contains an unsafe media path")
    resolved = (project_directory / relative).resolve()
    if project_directory.resolve() not in resolved.parents or not resolved.is_file():
        raise FileNotFoundError("Edit base media file is missing")
    return resolved


def _resolve_base(
    project_directory: Path,
    source_asset_id: str,
    source_relative_path: str,
    current_edit_state: dict[str, object],
    mode: str,
) -> tuple[Path, str]:
    state_mode = current_edit_state.get("mode")
    state_source_id = current_edit_state.get("source_asset_id")
    if state_source_id == source_asset_id and state_mode == f"manual-{mode}":
        base_relative = current_edit_state.get("base_output_path")
        if not base_relative:
            raise ValueError("Manual edit state is missing its stable base output")
        return _safe_relative_path(project_directory, base_relative), str(base_relative)
    if state_source_id == source_asset_id and state_mode == "viralize":
        viralize_output = current_edit_state.get("output_path")
        if viralize_output:
            return _safe_relative_path(project_directory, viralize_output), str(viralize_output)
    return _safe_relative_path(project_directory, source_relative_path), source_relative_path


def apply_manual_photo_edit(
    project_id: str,
    project_directory: Path,
    source_asset_id: str,
    source_relative_path: str,
    source_original_path: Path,
    current_edit_state: dict[str, object],
    operations: list[PlannedPhotoOperation],
) -> ManualEditResponse:
    if any(operation.operation == "generative_edit" for operation in operations):
        raise ValueError("Manual photo controls cannot invoke generative editing")
    for operation in operations:
        validate_operation(operation)
    base_path, base_relative = _resolve_base(project_directory, source_asset_id, source_relative_path, current_edit_state, "photo")
    plan = PhotoEditPlan(summary="User-applied manual photo adjustments.", operations=operations, confidence=Confidence.HIGH, provider="local-planner")
    run_id, snapshot_id = uuid4().hex, uuid4().hex
    snapshot = {
        "snapshot_id": snapshot_id,
        "created_at": datetime.now(timezone.utc).isoformat(),
        "reason": "before-manual-photo-edit",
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
    original_hash = file_sha256(source_original_path)
    try:
        quality_checks = apply_photo_plan(base_path, temporary_output, plan)
        quality_checks["source_asset_preserved"] = file_sha256(source_original_path) == original_hash
        if not quality_checks.get("output_decodes") or not quality_checks.get("source_asset_preserved"):
            raise RuntimeError("Manual photo edit failed required output/source-integrity checks")
        os.replace(temporary_output, output_path)
    except Exception:
        temporary_output.unlink(missing_ok=True)
        raise

    next_edit_state: dict[str, object] = {
        "mode": "manual-photo",
        "source_asset_id": source_asset_id,
        "base_output_path": base_relative,
        "output_path": output_relative.as_posix(),
        "manual_plan": plan.model_dump(mode="json"),
        "snapshot_id": snapshot_id,
        "quality_checks": quality_checks,
        "created_at": datetime.now(timezone.utc).isoformat(),
    }
    return ManualEditResponse(
        status="ready",
        run_id=run_id,
        snapshot_id=snapshot_id,
        output_url=f"/api/projects/{project_id}/renders/{run_id}",
        edit_state=next_edit_state,
        quality_checks=quality_checks,
        message="Manual photo adjustments applied from a stable base; the previous edit state is recoverable.",
    )


def apply_manual_video_edit(
    project_id: str,
    project_directory: Path,
    source_asset_id: str,
    source_relative_path: str,
    source_original_path: Path,
    current_edit_state: dict[str, object],
    operations: list[PlannedVideoOperation],
) -> ManualEditResponse:
    base_path, base_relative = _resolve_base(project_directory, source_asset_id, source_relative_path, current_edit_state, "video")
    profile = probe_video(base_path)
    for operation in operations:
        validate_video_operation(operation, profile)
    plan = VideoEditPlan(summary="User-applied manual video adjustments.", operations=operations, confidence=Confidence.HIGH, provider="local-planner")
    run_id, snapshot_id = uuid4().hex, uuid4().hex
    snapshot = {
        "snapshot_id": snapshot_id,
        "created_at": datetime.now(timezone.utc).isoformat(),
        "reason": "before-manual-video-edit",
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
    try:
        quality_checks = apply_video_plan(base_path, temporary_output, plan)
        quality_checks["source_asset_preserved"] = file_sha256(source_original_path) == original_hash
        if not quality_checks.get("output_decodes") or not quality_checks.get("source_asset_preserved"):
            raise RuntimeError("Manual video edit failed required output/source-integrity checks")
        os.replace(temporary_output, output_path)
    except Exception:
        temporary_output.unlink(missing_ok=True)
        raise

    next_edit_state: dict[str, object] = {
        "mode": "manual-video",
        "source_asset_id": source_asset_id,
        "base_output_path": base_relative,
        "output_path": output_relative.as_posix(),
        "manual_plan": plan.model_dump(mode="json"),
        "snapshot_id": snapshot_id,
        "quality_checks": quality_checks,
        "created_at": datetime.now(timezone.utc).isoformat(),
    }
    return ManualEditResponse(
        status="ready",
        run_id=run_id,
        snapshot_id=snapshot_id,
        output_url=f"/api/projects/{project_id}/renders/{run_id}",
        edit_state=next_edit_state,
        quality_checks=quality_checks,
        message="Manual video adjustments applied from a stable base; the previous edit state is recoverable.",
    )
