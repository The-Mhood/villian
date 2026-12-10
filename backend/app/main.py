from __future__ import annotations

from pathlib import Path
import subprocess
from uuid import uuid4

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from openai import APIError

from app.ai_reference import analyze_photo_with_vision, analyze_video_with_vision, is_configured
from app.reference_analysis import analyze_reference
from app.schemas import AnalyzeReferenceRequest, BlueprintResponse, MediaKind

from app.projects import (
    LocalProject,
    ProjectCreate,
    ProjectUpdate,
    create_project,
    delete_project,
    get_project,
    list_projects,
    update_project,
)

app = FastAPI(title="Villian Local Media API", version="0.2.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000", "http://127.0.0.1:3000"],
    allow_credentials=False,
    allow_methods=["GET", "POST", "PUT", "DELETE"],
    allow_headers=["Content-Type"],
)

MAX_UPLOAD_BYTES = 2 * 1024 * 1024 * 1024
VIDEO_EXTENSIONS = {".mp4", ".mov", ".m4v", ".webm", ".mkv", ".avi"}
PHOTO_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp", ".tif", ".tiff", ".bmp", ".heic"}


@app.get("/api/health")
def health() -> dict[str, str]:
    return {"status": "ok", "service": "villian-local-api", "storage": "local-filesystem"}


@app.get("/api/capabilities")
def capabilities() -> dict[str, object]:
    return {
        "media_kinds": ["video", "photo"],
        "local_projects": True,
        "durable_media_import": True,
        "reference_analysis": True,
        "remote_vision_configured": is_configured(),
        "remote_vision_requires_consent": True,
        "viralize_render": False,
        "note": "Local reference measurements and optional consented OpenAI vision analysis are available; VIRALIZE rendering remains pending.",
    }


@app.get("/api/projects", response_model=list[LocalProject])
def projects_index() -> list[LocalProject]:
    return list_projects()


@app.post("/api/projects", response_model=LocalProject, status_code=201)
def projects_create(payload: ProjectCreate) -> LocalProject:
    try:
        return create_project(payload.title)
    except OSError as exc:
        raise HTTPException(status_code=500, detail="Unable to create local project") from exc


@app.get("/api/projects/{project_id}", response_model=LocalProject)
def projects_get(project_id: str) -> LocalProject:
    try:
        return get_project(project_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail="Invalid project id") from exc
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail="Project not found") from exc


@app.put("/api/projects/{project_id}", response_model=LocalProject)
def projects_update(project_id: str, payload: ProjectUpdate) -> LocalProject:
    try:
        return update_project(project_id, payload)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail="Invalid project id") from exc
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail="Project not found") from exc

@app.delete("/api/projects/{project_id}", status_code=204)
def projects_delete(project_id: str) -> None:
    try:
        delete_project(project_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail="Invalid project id") from exc
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail="Project not found") from exc


@app.post("/api/projects/{project_id}/assets", response_model=LocalProject, status_code=201)
async def projects_import_asset(
    project_id: str,
    file: UploadFile = File(...),
    media_kind: str = Form(...),
    category: str = Form("media"),
) -> LocalProject:
    try:
        project = get_project(project_id)
        # Resolve through the same validated project path used by project CRUD.
        from app.projects import project_directory
        directory = project_directory(project_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail="Invalid project id") from exc
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail="Project not found") from exc

    if media_kind not in {"video", "photo"}:
        raise HTTPException(status_code=422, detail="media_kind must be 'video' or 'photo'")
    if category not in {"media", "reference"}:
        raise HTTPException(status_code=422, detail="category must be 'media' or 'reference'")

    original_name = Path(file.filename or "untitled").name
    extension = Path(original_name).suffix.lower()
    allowed = VIDEO_EXTENSIONS if media_kind == "video" else PHOTO_EXTENSIONS
    if extension not in allowed:
        raise HTTPException(status_code=415, detail=f"Unsupported {media_kind} file extension")

    target_folder = directory / ("assets/references" if category == "reference" else "assets/originals")
    target_folder.mkdir(parents=True, exist_ok=True)
    asset_id = uuid4().hex
    destination = target_folder / f"{asset_id}{extension}"
    total = 0
    try:
        with destination.open("wb") as output:
            while chunk := await file.read(1024 * 1024):
                total += len(chunk)
                if total > MAX_UPLOAD_BYTES:
                    raise HTTPException(status_code=413, detail="File exceeds 2 GB upload limit")
                output.write(chunk)
    except Exception:
        destination.unlink(missing_ok=True)
        raise
    finally:
        await file.close()

    if total == 0:
        destination.unlink(missing_ok=True)
        raise HTTPException(status_code=422, detail="Uploaded file is empty")

    asset = {
        "id": asset_id,
        "original_name": original_name,
        "media_kind": media_kind,
        "category": category,
        "storage_path": destination.relative_to(directory).as_posix(),
        "size_bytes": total,
    }
    try:
        return update_project(project_id, ProjectUpdate(assets=[*project.assets, asset]))
    except Exception:
        destination.unlink(missing_ok=True)
        raise


@app.get("/api/projects/{project_id}/assets/{asset_id}")
def projects_get_asset(project_id: str, asset_id: str) -> FileResponse:
    try:
        project = get_project(project_id)
        from app.projects import project_directory
        directory = project_directory(project_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail="Invalid project id") from exc
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail="Project not found") from exc

    asset = next((item for item in project.assets if item.get("id") == asset_id), None)
    if asset is None:
        raise HTTPException(status_code=404, detail="Asset not found")
    relative = Path(str(asset.get("storage_path", "")))
    if relative.is_absolute() or ".." in relative.parts:
        raise HTTPException(status_code=400, detail="Invalid asset path")
    path = (directory / relative).resolve()
    if directory not in path.parents or not path.is_file():
        raise HTTPException(status_code=404, detail="Asset file not found")
    return FileResponse(path, filename=str(asset.get("original_name", path.name)))


@app.post("/api/projects/{project_id}/references/{asset_id}/analyze", response_model=BlueprintResponse)
def projects_analyze_reference(project_id: str, asset_id: str, payload: AnalyzeReferenceRequest = AnalyzeReferenceRequest()) -> BlueprintResponse:
    try:
        project = get_project(project_id)
        from app.projects import project_directory
        directory = project_directory(project_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail="Invalid project id") from exc
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail="Project not found") from exc

    asset = next((item for item in project.assets if item.get("id") == asset_id), None)
    if asset is None or asset.get("category") != "reference":
        raise HTTPException(status_code=404, detail="Reference asset not found")
    media_kind = str(asset.get("media_kind", ""))
    relative = Path(str(asset.get("storage_path", "")))
    if relative.is_absolute() or ".." in relative.parts:
        raise HTTPException(status_code=400, detail="Invalid reference path")
    path = (directory / relative).resolve()
    if directory not in path.parents or not path.is_file():
        raise HTTPException(status_code=404, detail="Reference file not found")

    provider = "local-measurements"
    try:
        local_blueprint = analyze_reference(path, media_kind)
        blueprint = local_blueprint
        if is_configured() and payload.remote_ai_consent:
            blueprint = analyze_photo_with_vision(path) if media_kind == "photo" else analyze_video_with_vision(path)
            if media_kind == "photo":
                blueprint.focal_length_mm = local_blueprint.focal_length_mm
                blueprint.exposure_time_seconds = local_blueprint.exposure_time_seconds
                blueprint.measured_contrast = local_blueprint.measured_contrast
                blueprint.measured_saturation = local_blueprint.measured_saturation
                blueprint.measured_sharpness = local_blueprint.measured_sharpness
                blueprint.mean_luminance = local_blueprint.mean_luminance
                blueprint.limitations.extend(item for item in local_blueprint.limitations if item not in blueprint.limitations)
            else:
                blueprint.aspect_ratio = local_blueprint.aspect_ratio
                blueprint.source_frame_rate_fps = local_blueprint.source_frame_rate_fps
                blueprint.target_duration_seconds = local_blueprint.target_duration_seconds
                blueprint.limitations.extend(item for item in local_blueprint.limitations if item not in blueprint.limitations)
            provider = "openai-vision"
    except (ValueError, RuntimeError, subprocess.SubprocessError, OSError) as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    saved = {
        "asset_id": asset_id,
        "original_name": asset.get("original_name"),
        "media_kind": media_kind,
        "status": "ready",
        "provider": provider,
        "blueprint": blueprint.model_dump(mode="json"),
    }
    references = [item for item in project.references if item.get("asset_id") != asset_id]
    references.append(saved)
    try:
        update_project(project_id, ProjectUpdate(references=references))
    except OSError as exc:
        raise HTTPException(status_code=500, detail="Unable to persist reference blueprint") from exc

    return BlueprintResponse(
        status="ready",
        media_kind=MediaKind(media_kind),
        blueprint=blueprint,
        provider=provider,
        message=("OpenAI vision interpretation completed; reference media was sent to the configured provider." if provider == "openai-vision" else "Local reference measurements completed. Remote vision was not used."),
    )
