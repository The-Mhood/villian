from __future__ import annotations

import json
import os
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

from app.photo_editing import apply_photo_plan, validate_operation
from app.schemas import PhotoBlueprint, ViralizePhotoResponse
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

    try:
        quality_checks = apply_photo_plan(source_path, temporary_output, plan)
        if not quality_checks.get("output_decodes") or not quality_checks.get("source_original_preserved"):
            raise RuntimeError("Photo render failed a required quality check")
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
        "quality_checks": quality_checks,
        "created_at": datetime.now(timezone.utc).isoformat(),
    }
    return ViralizePhotoResponse(
        status="ready",
        run_id=run_id,
        source_asset_id=source_asset_id,
        reference_asset_id=reference_asset_id,
        snapshot_id=snapshot_id,
        output_url=f"/api/projects/{project_id}/renders/{run_id}",
        plan=plan,
        edit_state=next_edit_state,
        quality_checks=quality_checks,
        message="VIRALIZE created a new photo edit from the original source and saved a recovery snapshot.",
    )
