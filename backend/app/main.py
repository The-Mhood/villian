from __future__ import annotations

from pathlib import Path
import base64
from io import BytesIO
import httpx
import hashlib
import os
import json
import time
import re
import subprocess
from threading import Event, Lock, Thread
from uuid import uuid4

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from openai import APIError
from dotenv import load_dotenv

from app.ai_reference import analyze_photo_with_vision, analyze_video_with_vision, compare_video_blueprints_with_vision, is_configured
from app.ai_provider import selected_provider, configuration_summary
from app.reference_analysis import analyze_reference
from app.schemas import AnalyzeReferenceRequest, BlueprintResponse, MediaKind, PhotoBlueprint, ViralizePhotoRequest, ViralizePhotoResponse, VideoBlueprint, ViralizeVideoRequest, ViralizeVideoResponse, SourceReferenceCompatibility, ManualPhotoEditRequest, ManualVideoEditRequest, TimelineRenderRequest, TimelineClip, TimelineRenderJobResponse, ManualEditResponse, AssetProfileResponse, AgentChatRequest, AgentChatPhotoResponse, AgentChatVideoResponse, GenerateImageRequest
from app.viralize_service import run_photo_viralize
from app.video_viralize_service import run_video_viralize
from app.video_generation import get_video_generation_provider, VideoGenerationRequest, VideoGenerationJob, GenerationJobStatus
from app.manual_edit_service import apply_manual_photo_edit, apply_manual_video_edit, render_multi_clip_timeline, TimelineRenderCancelled, _resolve_base
from app.agent_chat_service import run_photo_agent_chat, run_video_agent_chat, _atomic_json
from app.photo_editing import measure_photo
from app.video_editing import probe_video
from app.reference_requirements import build_video_requirements
from app.video_compatibility import evaluate_video_compatibility
from app.schemas import ReferenceRequirementsResponse
from PIL import Image

from app.projects import (
    LocalProject,
    ProjectCreate,
    ProjectDuplicate,
    ProjectSummary,
    ProjectUpdate,
    create_project,
    delete_project,
    duplicate_project,
    get_project,
    list_projects,
    list_project_summaries,
    project_directory,
    update_project,
)

load_dotenv()


_TIMELINE_JOBS: dict[str, dict[str, object]] = {}
_TIMELINE_CANCEL_EVENTS: dict[str, Event] = {}
_TIMELINE_JOB_LOCK = Lock()


def _update_timeline_job(job_id: str, **changes: object) -> None:
    with _TIMELINE_JOB_LOCK:
        job = _TIMELINE_JOBS.get(job_id)
        if job is not None:
            job.update(changes)


def _video_blueprint_fingerprint(blueprint: VideoBlueprint) -> str:
    return hashlib.sha256(blueprint.model_dump_json().encode("utf-8")).hexdigest()


def _store_semantic_preflight(
    project_id: str,
    project: LocalProject,
    reference_asset_id: str,
    source_asset_id: str,
    blueprint: VideoBlueprint,
    review: object,
) -> None:
    review_payload = review.model_dump(mode="json")
    fingerprint = _video_blueprint_fingerprint(blueprint)
    updated_references = [
        {
            **item,
            "semantic_preflight": {
                "source_asset_id": source_asset_id,
                "reference_blueprint_sha256": fingerprint,
                "review": review_payload,
            },
        }
        if item.get("asset_id") == reference_asset_id else item
        for item in project.references
    ]
    update_project(project_id, ProjectUpdate(references=updated_references))

app = FastAPI(title="Villian Local Media API", version="0.2.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:3000",
        "http://127.0.0.1:3000",
        "http://localhost:3010",
        "http://127.0.0.1:3010",
        "tauri://localhost",
        "http://tauri.localhost",
    ],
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
        "remote_ai_provider": selected_provider(),
        "remote_ai_configuration": configuration_summary(),
        "image_edit_provider": os.getenv("VILLIAN_IMAGE_EDIT_PROVIDER", os.getenv("VILLIAN_AI_PROVIDER", "openai")).strip().lower(),
        "xai_image_generation_configured": bool(os.getenv("XAI_API_KEY", "").strip()),
        "remote_vision_requires_consent": True,
        "viralize_render": True,
        "photo_viralize_render": True,
        "video_viralize_render": True,
        "note": "Photo and video VIRALIZE render endpoints are available. Video processing requires FFmpeg/ffprobe; optional AI planning/review and image/video generation require explicit consent and provider credentials configured locally.",
    }


@app.get("/api/video-generation/capabilities")
def video_generation_capabilities() -> dict[str, object]:
    """Expose the active adapter's actual capabilities; placeholder means no generated video."""
    provider = get_video_generation_provider()
    return provider.capabilities.model_dump(mode="json")



_VIDEO_GENERATION_JOB_LOCK = Lock()
_VIDEO_GENERATION_JOB_LOCKS: dict[tuple[str, str], Lock] = {}
_MAX_GENERATED_VIDEO_BYTES = 1024 * 1024 * 1024


def _video_generation_job_lock(project_id: str, job_id: str) -> Lock:
    key = (project_id, job_id)
    with _VIDEO_GENERATION_JOB_LOCK:
        lock = _VIDEO_GENERATION_JOB_LOCKS.get(key)
        if lock is None:
            lock = Lock()
            _VIDEO_GENERATION_JOB_LOCKS[key] = lock
        return lock


def _generation_job_file(directory: Path) -> Path:
    return directory / "generation_jobs.json"


def _load_generation_jobs(directory: Path) -> dict[str, dict[str, object]]:
    path = _generation_job_file(directory)
    if not path.is_file():
        return {}
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise HTTPException(status_code=500, detail="Local generation job history is unreadable") from exc
    if not isinstance(payload, dict):
        raise HTTPException(status_code=500, detail="Local generation job history has an invalid shape")
    return {key: value for key, value in payload.items() if isinstance(key, str) and isinstance(value, dict)}


def _safe_generation_job(job: VideoGenerationJob, project_id: str) -> dict[str, object]:
    return {
        "project_id": project_id,
        "provider_id": job.provider_id,
        "status": job.status.value,
        "job_id": job.job_id,
        "output_asset_id": job.output_asset_id,
        "message": job.message,
        "is_placeholder": job.is_placeholder,
    }


@app.post("/api/projects/{project_id}/video-generation/jobs")
def projects_submit_video_generation(project_id: str, payload: VideoGenerationRequest) -> dict[str, object]:
    try:
        project = get_project(project_id)
        directory = project_directory(project_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail="Invalid project id") from exc
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail="Project not found") from exc

    if not payload.remote_ai_consent:
        raise HTTPException(status_code=400, detail="Explicit remote video generation consent is required")
    provider = get_video_generation_provider()
    if not provider.capabilities.configured:
        raise HTTPException(status_code=503, detail="Video generation provider is not configured locally; check HF_API_KEY or the selected provider credentials.")
    request_payload = payload
    if payload.reference_image_ids:
        selected = next(
            (asset for asset in project.assets if asset.get("id") == payload.reference_image_ids[0] and asset.get("media_kind") == "photo"),
            None,
        )
        if selected is None:
            raise HTTPException(status_code=404, detail="The selected reference image is not part of this project")
        relative = Path(str(selected.get("storage_path", "")))
        if relative.is_absolute() or ".." in relative.parts:
            raise HTTPException(status_code=400, detail="Invalid reference image path")
        image_path = (directory / relative).resolve()
        if directory not in image_path.parents or not image_path.is_file():
            raise HTTPException(status_code=404, detail="Reference image file not found")
        try:
            with Image.open(image_path) as source:
                source = source.convert("RGB")
                source.thumbnail((1280, 1280))
                buffer = BytesIO()
                source.save(buffer, format="JPEG", quality=88, optimize=True)
            image_data_url = "data:image/jpeg;base64," + base64.b64encode(buffer.getvalue()).decode("ascii")
        except (OSError, ValueError) as exc:
            raise HTTPException(status_code=422, detail="Unable to prepare reference image for video generation") from exc
        request_payload = payload.model_copy(update={"image_data_url": image_data_url})

    try:
        submitted = provider.submit(request_payload)
    except (httpx.HTTPError, RuntimeError, ValueError) as exc:
        raise HTTPException(status_code=502, detail=f"Video generation provider submission failed: {exc}") from exc
    if not submitted.job_id:
        raise HTTPException(status_code=502, detail=submitted.message)
    record = {
        "provider_id": submitted.provider_id,
        "status": submitted.status.value,
        "job_id": submitted.job_id,
        "prompt": payload.prompt,
        "duration_seconds": payload.duration_seconds,
        "aspect_ratio": payload.aspect_ratio,
        "resolution": payload.resolution,
        "generate_audio": payload.generate_audio,
        "shot_index": payload.shot_index,
        "created_at": time.time(),
        "output_asset_id": None,
        "message": submitted.message,
    }
    with _VIDEO_GENERATION_JOB_LOCK:
        jobs = _load_generation_jobs(directory)
        jobs[submitted.job_id] = record
        _atomic_json(_generation_job_file(directory), jobs)
    return _safe_generation_job(submitted, project_id)



@app.get("/api/projects/{project_id}/video-generation/jobs")
def projects_list_video_generation_jobs(project_id: str) -> list[dict[str, object]]:
    try:
        directory = project_directory(project_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail="Invalid project id") from exc
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail="Project not found") from exc
    jobs = _load_generation_jobs(directory)
    ordered = sorted(jobs.values(), key=lambda record: float(record.get("created_at", 0) or 0), reverse=True)[:30]
    return [
        {
            "project_id": project_id,
            "provider_id": record.get("provider_id", "xai-imagine"),
            "status": record.get("status", "queued"),
            "job_id": record.get("job_id"),
            "output_asset_id": record.get("output_asset_id"),
            "message": record.get("message", ""),
            "is_placeholder": False,
            "prompt": record.get("prompt", ""),
            "duration_seconds": record.get("duration_seconds"),
            "shot_index": record.get("shot_index"),
            "created_at": record.get("created_at"),
        }
        for record in ordered
    ]


@app.get("/api/projects/{project_id}/video-generation/jobs/{job_id}")
def projects_poll_video_generation(project_id: str, job_id: str) -> dict[str, object]:
    try:
        project_directory(project_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail="Invalid project id") from exc
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail="Project not found") from exc

    # Serialize polls for the same job, but do not hold the global history lock
    # while making provider calls or downloading large output files.
    with _video_generation_job_lock(project_id, job_id):
        directory = project_directory(project_id)
        with _VIDEO_GENERATION_JOB_LOCK:
            jobs = _load_generation_jobs(directory)
            stored = jobs.get(job_id)
            if stored is None:
                raise HTTPException(status_code=404, detail="Video generation job not found in this project")
            record = dict(stored)
            if record.get("status") in {GenerationJobStatus.SUCCEEDED.value, GenerationJobStatus.FAILED.value}:
                return {
                    "project_id": project_id,
                    "provider_id": record.get("provider_id"),
                    "status": record.get("status"),
                    "job_id": job_id,
                    "output_asset_id": record.get("output_asset_id"),
                    "message": record.get("message", ""),
                    "is_placeholder": False,
                }

        provider = get_video_generation_provider()
        try:
            result = provider.poll(job_id)
        except (httpx.HTTPError, RuntimeError, ValueError) as exc:
            raise HTTPException(status_code=502, detail=f"Video generation status check failed: {exc}") from exc

        downloaded_asset: dict[str, object] | None = None
        destination: Path | None = None
        if result.status == GenerationJobStatus.SUCCEEDED and result.output_url:
            from urllib.parse import urlparse

            parsed_url = urlparse(result.output_url)
            host = (parsed_url.hostname or "").lower()
            allowed_host = (
                parsed_url.scheme == "https"
                and (
                    host in {"vidgen.x.ai", "api.x.ai", "storage.googleapis.com"}
                    or host.endswith(".higgsfield.ai")
                    or host.endswith(".cloudfront.net")
                    or host.endswith(".r2.cloudflarestorage.com")
                )
            )
            if not allowed_host:
                raise HTTPException(status_code=502, detail="Provider returned an unexpected generated-video host")

            asset_id = uuid4().hex
            destination = directory / "assets" / "originals" / f"{asset_id}.mp4"
            temporary = destination.with_name(f".{asset_id}.download.mp4")
            total = 0
            try:
                with httpx.stream("GET", result.output_url, timeout=120, follow_redirects=False) as response:
                    response.raise_for_status()
                    with temporary.open("wb") as output:
                        for chunk in response.iter_bytes(1024 * 1024):
                            total += len(chunk)
                            if total > _MAX_GENERATED_VIDEO_BYTES:
                                raise RuntimeError("Generated video exceeds the local 1 GB limit")
                            output.write(chunk)
                if total == 0:
                    raise RuntimeError("Provider returned an empty generated video")
                temporary.replace(destination)
            except (httpx.HTTPError, OSError, RuntimeError) as exc:
                temporary.unlink(missing_ok=True)
                raise HTTPException(status_code=502, detail="Unable to download the generated video into the local project") from exc

            downloaded_asset = {
                "id": asset_id,
                "original_name": f"Villian generated shot {record.get('shot_index') or ''}".strip() + ".mp4",
                "media_kind": "video",
                "category": "media",
                "storage_path": destination.relative_to(directory).as_posix(),
                "size_bytes": total,
            }
            record["status"] = GenerationJobStatus.SUCCEEDED.value
            record["output_asset_id"] = asset_id
            record["message"] = "Generated video downloaded and saved as a local project asset."
        elif result.status == GenerationJobStatus.FAILED:
            record["status"] = GenerationJobStatus.FAILED.value
            record["message"] = result.message
        else:
            record["status"] = result.status.value
            record["message"] = result.message

        try:
            # Re-read project and job history under the short global lock so
            # concurrent completions cannot overwrite another job or asset.
            with _VIDEO_GENERATION_JOB_LOCK:
                if downloaded_asset is not None:
                    latest_project = get_project(project_id)
                    update_project(project_id, ProjectUpdate(assets=[*latest_project.assets, downloaded_asset]))
                latest_jobs = _load_generation_jobs(directory)
                latest_jobs[job_id] = record
                _atomic_json(_generation_job_file(directory), latest_jobs)
        except (OSError, ValueError) as exc:
            if destination is not None:
                destination.unlink(missing_ok=True)
            if downloaded_asset is not None:
                raise HTTPException(status_code=500, detail="Generated video was downloaded but could not be added to the project") from exc
            raise HTTPException(status_code=500, detail="Unable to save video generation job status") from exc

        return {
            "project_id": project_id,
            "provider_id": record.get("provider_id"),
            "status": record.get("status"),
            "job_id": job_id,
            "output_asset_id": record.get("output_asset_id"),
            "message": record.get("message", ""),
            "is_placeholder": False,
        }


@app.post("/api/projects/{project_id}/image-generation")
def projects_generate_image(project_id: str, payload: GenerateImageRequest) -> dict[str, object]:
    try:
        project = get_project(project_id)
        directory = project_directory(project_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail="Invalid project id") from exc
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail="Project not found") from exc
    if not payload.remote_ai_consent:
        raise HTTPException(status_code=400, detail="Explicit remote image generation consent is required")
    api_key = os.getenv("XAI_API_KEY", "").strip()
    if not api_key:
        raise HTTPException(status_code=503, detail="Image generation requires a locally configured XAI_API_KEY")

    model = os.getenv("VILLIAN_XAI_IMAGE_GENERATION_MODEL", "grok-imagine-image-2.0")
    try:
        response = httpx.post(
            os.getenv("VILLIAN_XAI_BASE_URL", "https://api.x.ai/v1").rstrip("/") + "/images/generations",
            headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
            json={
                "model": model,
                "prompt": payload.prompt,
                "aspect_ratio": payload.aspect_ratio,
                "resolution": payload.resolution,
                "quality": payload.quality,
                "response_format": "b64_json",
                "n": 1,
            },
            timeout=120,
        )
        response.raise_for_status()
        results = response.json().get("data") or []
    except (httpx.HTTPError, RuntimeError, ValueError) as exc:
        raise HTTPException(status_code=502, detail=f"xAI image generation request failed: {exc}") from exc
    encoded = results[0].get("b64_json") if results and isinstance(results[0], dict) else None
    if not isinstance(encoded, str) or not encoded:
        raise HTTPException(status_code=502, detail="xAI image generation returned no base64 image data")
    try:
        image_bytes = base64.b64decode(encoded, validate=True)
        if len(image_bytes) > 50 * 1024 * 1024:
            raise ValueError("Generated image exceeds the 50 MB local limit")
        with Image.open(BytesIO(image_bytes)) as generated:
            generated.load()
            mime = str(results[0].get("mime_type", "image/jpeg")).lower()
            output_format = {"image/jpeg": ("jpg", "JPEG"), "image/png": ("png", "PNG"), "image/webp": ("webp", "WEBP")}.get(mime)
            if output_format is None:
                raise ValueError("Provider returned an unsupported image format")
            extension, image_format = output_format
            if image_format == "JPEG":
                generated = generated.convert("RGB")
            asset_id = uuid4().hex
            destination = directory / "assets" / "originals" / f"{asset_id}.{extension}"
            destination.parent.mkdir(parents=True, exist_ok=True)
            generated.save(destination, format=image_format)
    except (OSError, ValueError) as exc:
        raise HTTPException(status_code=502, detail="Unable to validate or save the generated image locally") from exc

    asset = {
        "id": asset_id,
        "original_name": f"Villian generated image {asset_id[:8]}.{extension}",
        "media_kind": "photo",
        "category": "media",
        "storage_path": destination.relative_to(directory).as_posix(),
        "size_bytes": destination.stat().st_size,
    }
    try:
        update_project(project_id, ProjectUpdate(assets=[*project.assets, asset]))
    except (OSError, ValueError) as exc:
        destination.unlink(missing_ok=True)
        raise HTTPException(status_code=500, detail="Generated image could not be added to the local project") from exc
    return {
        "status": "ready",
        "provider_id": "xai-imagine-image",
        "model": model,
        "output_asset_id": asset_id,
        "message": "Generated image saved as a local project asset.",
    }


@app.get("/api/projects", response_model=list[LocalProject])
def projects_index() -> list[LocalProject]:
    return list_projects()


@app.get("/api/projects/overview", response_model=list[ProjectSummary])
def projects_overview() -> list[ProjectSummary]:
    return list_project_summaries()


@app.post("/api/projects", response_model=LocalProject, status_code=201)
def projects_create(payload: ProjectCreate) -> LocalProject:
    try:
        return create_project(payload.title)
    except OSError as exc:
        raise HTTPException(status_code=500, detail="Unable to create local project") from exc


@app.post("/api/projects/{project_id}/duplicate", response_model=LocalProject, status_code=201)
def projects_duplicate(project_id: str, payload: ProjectDuplicate | None = None) -> LocalProject:
    try:
        return duplicate_project(project_id, payload.title if payload else None)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail="Project not found") from exc
    except OSError as exc:
        raise HTTPException(status_code=500, detail="Unable to duplicate local project") from exc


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
            provider = "xai-vision" if selected_provider() == "xai" else "openai-vision"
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



@app.get("/api/projects/{project_id}/references/{asset_id}/requirements", response_model=ReferenceRequirementsResponse)
def projects_reference_requirements(project_id: str, asset_id: str, source_asset_id: str | None = None, remote_ai_consent: bool = False) -> ReferenceRequirementsResponse:
    """Return an inspectable, advisory checklist for an analyzed video reference."""
    try:
        project = get_project(project_id)
        directory = project_directory(project_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail="Invalid project id") from exc
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail="Project not found") from exc

    saved_reference = next(
        (item for item in project.references if item.get("asset_id") == asset_id and item.get("status") == "ready"),
        None,
    )
    if saved_reference is None or not isinstance(saved_reference.get("blueprint"), dict):
        raise HTTPException(status_code=409, detail="Analyze the reference video into a blueprint first")
    if saved_reference.get("media_kind") != "video":
        raise HTTPException(status_code=422, detail="Reference requirements are currently available for video references")
    try:
        blueprint = VideoBlueprint.model_validate(saved_reference["blueprint"])
    except ValueError as exc:
        raise HTTPException(status_code=422, detail="Saved reference blueprint is not a valid video blueprint") from exc

    source_profile: dict[str, object] | None = None
    if source_asset_id:
        source = next(
            (item for item in project.assets if item.get("id") == source_asset_id and item.get("category") == "media" and item.get("media_kind") == "video"),
            None,
        )
        if source is None:
            raise HTTPException(status_code=404, detail="Source video asset not found")
        relative = Path(str(source.get("storage_path", "")))
        if relative.is_absolute() or ".." in relative.parts:
            raise HTTPException(status_code=400, detail="Invalid source asset path")
        source_path = (directory / relative).resolve()
        if directory not in source_path.parents or not source_path.is_file():
            raise HTTPException(status_code=404, detail="Source video file not found")
        try:
            source_profile = probe_video(source_path)
        except (ValueError, RuntimeError, subprocess.SubprocessError, OSError) as exc:
            raise HTTPException(status_code=422, detail="Unable to measure selected source video") from exc

    semantic_review = None
    if remote_ai_consent:
        if not is_configured():
            raise HTTPException(status_code=422, detail="Remote semantic preflight requires a configured AI provider")
        source_asset = next(
            (item for item in project.assets if item.get("id") == source_asset_id and item.get("category") == "media" and item.get("media_kind") == "video"),
            None,
        )
        reference_asset = next(
            (item for item in project.assets if item.get("id") == asset_id and item.get("category") == "reference" and item.get("media_kind") == "video"),
            None,
        )
        if source_asset is None or reference_asset is None:
            raise HTTPException(status_code=404, detail="Source or reference video asset not found for semantic preflight")
        reference_relative = Path(str(reference_asset.get("storage_path", "")))
        if reference_relative.is_absolute() or ".." in reference_relative.parts:
            raise HTTPException(status_code=400, detail="Invalid reference asset path")
        reference_path = (directory / reference_relative).resolve()
        if directory not in reference_path.parents or not reference_path.is_file():
            raise HTTPException(status_code=404, detail="Reference video file not found")
        try:
            source_blueprint = analyze_video_with_vision(source_path)
            semantic_review = compare_video_blueprints_with_vision(blueprint, source_blueprint)
        except APIError as exc:
            raise HTTPException(status_code=502, detail="Remote semantic preflight failed. Check provider access and configured model.") from exc
        except (ValueError, RuntimeError, OSError, subprocess.SubprocessError) as exc:
            raise HTTPException(status_code=422, detail="Unable to complete semantic source-reference preflight") from exc

    if semantic_review is not None and source_asset_id:
        _store_semantic_preflight(project_id, project, asset_id, source_asset_id, blueprint, semantic_review)

    requirements = build_video_requirements(blueprint, source_profile)
    requirements["preflight"] = evaluate_video_compatibility(blueprint, source_profile, semantic_review)
    return ReferenceRequirementsResponse.model_validate(requirements)


@app.post("/api/projects/{project_id}/viralize/photo", response_model=ViralizePhotoResponse)
def projects_viralize_photo(project_id: str, payload: ViralizePhotoRequest) -> ViralizePhotoResponse:
    try:
        project = get_project(project_id)
        from app.projects import project_directory
        directory = project_directory(project_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail="Invalid project id") from exc
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail="Project not found") from exc

    source_asset = next(
        (item for item in project.assets if item.get("id") == payload.source_asset_id and item.get("category") == "media" and item.get("media_kind") == "photo"),
        None,
    )
    reference_asset = next(
        (item for item in project.assets if item.get("id") == payload.reference_asset_id and item.get("category") == "reference" and item.get("media_kind") == "photo"),
        None,
    )
    if source_asset is None:
        raise HTTPException(status_code=404, detail="Source photo asset not found")
    if reference_asset is None:
        raise HTTPException(status_code=404, detail="Reference photo asset not found")

    saved_reference = next(
        (item for item in project.references if item.get("asset_id") == payload.reference_asset_id and item.get("status") == "ready"),
        None,
    )
    if saved_reference is None or not isinstance(saved_reference.get("blueprint"), dict):
        raise HTTPException(status_code=409, detail="Analyze the reference photo into a blueprint first")
    try:
        blueprint = PhotoBlueprint.model_validate(saved_reference["blueprint"])
    except ValueError as exc:
        raise HTTPException(status_code=422, detail="Saved reference blueprint is not a valid photo blueprint") from exc

    relative = Path(str(source_asset.get("storage_path", "")))
    if relative.is_absolute() or ".." in relative.parts:
        raise HTTPException(status_code=400, detail="Invalid source asset path")
    source_path = (directory / relative).resolve()
    if directory not in source_path.parents or not source_path.is_file():
        raise HTTPException(status_code=404, detail="Source photo file not found")

    result: ViralizePhotoResponse | None = None
    try:
        result = run_photo_viralize(
            project_id=project_id,
            project_directory=directory,
            source_asset_id=payload.source_asset_id,
            reference_asset_id=payload.reference_asset_id,
            source_path=source_path,
            reference_blueprint=blueprint,
            previous_edit_state=project.edit_state,
            remote_ai_consent=payload.remote_ai_consent,
        )
        update_project(project_id, ProjectUpdate(edit_state=result.edit_state))
        return result
    except APIError as exc:
        if result is not None:
            relative_output = Path(str(result.edit_state.get("output_path", "")))
            if not relative_output.is_absolute() and ".." not in relative_output.parts:
                (directory / relative_output).unlink(missing_ok=True)
        raise HTTPException(status_code=502, detail="Creative agent request failed. Check API access and the configured agent model.") from exc
    except (ValueError, RuntimeError, OSError) as exc:
        if result is not None:
            relative_output = Path(str(result.edit_state.get("output_path", "")))
            if not relative_output.is_absolute() and ".." not in relative_output.parts:
                (directory / relative_output).unlink(missing_ok=True)
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@app.get("/api/projects/{project_id}/renders/{render_id}")
def projects_get_render(project_id: str, render_id: str) -> FileResponse:
    if not re.fullmatch(r"[0-9a-f]{32}", render_id):
        raise HTTPException(status_code=400, detail="Invalid render id")
    try:
        from app.projects import project_directory
        directory = project_directory(project_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail="Invalid project id") from exc
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail="Project not found") from exc
    render_directory = directory / "renders"
    candidates = list(render_directory.glob(f"{render_id}.*"))
    path = next((item for item in candidates if item.is_file() and item.parent == render_directory), None)
    if path is None:
        raise HTTPException(status_code=404, detail="Render not found")
    return FileResponse(path, filename=path.name)



@app.post("/api/projects/{project_id}/snapshots/{snapshot_id}/restore", response_model=LocalProject)
def projects_restore_snapshot(project_id: str, snapshot_id: str) -> LocalProject:
    if not re.fullmatch(r"[0-9a-f]{32}", snapshot_id):
        raise HTTPException(status_code=400, detail="Invalid snapshot id")
    try:
        directory = project_directory(project_id)
        snapshot_path = directory / "snapshots" / f"{snapshot_id}.json"
        if not snapshot_path.is_file():
            raise HTTPException(status_code=404, detail="Snapshot not found")
        snapshot = json.loads(snapshot_path.read_text(encoding="utf-8"))
        if snapshot.get("project_id") != project_id or not isinstance(snapshot.get("edit_state"), dict):
            raise HTTPException(status_code=422, detail="Snapshot payload is invalid for this project")
        return update_project(project_id, ProjectUpdate(edit_state=snapshot["edit_state"]))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail="Invalid project id") from exc
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail="Project not found") from exc
    except (OSError, json.JSONDecodeError) as exc:
        raise HTTPException(status_code=422, detail="Snapshot could not be read") from exc



@app.post("/api/projects/{project_id}/viralize/video", response_model=ViralizeVideoResponse)
def projects_viralize_video(project_id: str, payload: ViralizeVideoRequest) -> ViralizeVideoResponse:
    try:
        project = get_project(project_id)
        directory = project_directory(project_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail="Invalid project id") from exc
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail="Project not found") from exc

    source_asset = next(
        (item for item in project.assets if item.get("id") == payload.source_asset_id and item.get("category") == "media" and item.get("media_kind") == "video"),
        None,
    )
    reference_asset = next(
        (item for item in project.assets if item.get("id") == payload.reference_asset_id and item.get("category") == "reference" and item.get("media_kind") == "video"),
        None,
    )
    if source_asset is None:
        raise HTTPException(status_code=404, detail="Source video asset not found")
    if reference_asset is None:
        raise HTTPException(status_code=404, detail="Reference video asset not found")

    saved_reference = next(
        (item for item in project.references if item.get("asset_id") == payload.reference_asset_id and item.get("status") == "ready"),
        None,
    )
    if saved_reference is None or not isinstance(saved_reference.get("blueprint"), dict):
        raise HTTPException(status_code=409, detail="Analyze the reference video into a blueprint first")
    try:
        blueprint = VideoBlueprint.model_validate(saved_reference["blueprint"])
    except ValueError as exc:
        raise HTTPException(status_code=422, detail="Saved reference blueprint is not a valid video blueprint") from exc

    relative = Path(str(source_asset.get("storage_path", "")))
    if relative.is_absolute() or ".." in relative.parts:
        raise HTTPException(status_code=400, detail="Invalid source asset path")
    source_path = (directory / relative).resolve()
    if directory not in source_path.parents or not source_path.is_file():
        raise HTTPException(status_code=404, detail="Source video file not found")

    try:
        source_profile = probe_video(source_path)
    except (ValueError, RuntimeError, subprocess.SubprocessError, OSError) as exc:
        raise HTTPException(status_code=422, detail="Unable to measure selected source video") from exc
    semantic_review = None
    if payload.remote_ai_consent:
        if not is_configured():
            raise HTTPException(status_code=422, detail="Remote semantic preflight requires a configured AI provider")
        cached = saved_reference.get("semantic_preflight")
        fingerprint = _video_blueprint_fingerprint(blueprint)
        if (
            isinstance(cached, dict)
            and cached.get("source_asset_id") == payload.source_asset_id
            and cached.get("reference_blueprint_sha256") == fingerprint
            and isinstance(cached.get("review"), dict)
        ):
            try:
                semantic_review = SourceReferenceCompatibility.model_validate(cached["review"])
            except ValueError:
                semantic_review = None
        if semantic_review is None:
            reference_relative = Path(str(reference_asset.get("storage_path", "")))
            if reference_relative.is_absolute() or ".." in reference_relative.parts:
                raise HTTPException(status_code=400, detail="Invalid reference asset path")
            reference_path = (directory / reference_relative).resolve()
            if directory not in reference_path.parents or not reference_path.is_file():
                raise HTTPException(status_code=404, detail="Reference video file not found")
            try:
                source_blueprint = analyze_video_with_vision(source_path)
                semantic_review = compare_video_blueprints_with_vision(blueprint, source_blueprint)
                _store_semantic_preflight(project_id, project, payload.reference_asset_id, payload.source_asset_id, blueprint, semantic_review)
            except APIError as exc:
                raise HTTPException(status_code=502, detail="Remote semantic preflight failed. Check provider access and configured model.") from exc
            except (ValueError, RuntimeError, OSError, subprocess.SubprocessError) as exc:
                raise HTTPException(status_code=422, detail="Unable to complete semantic source-reference preflight") from exc

    preflight = evaluate_video_compatibility(blueprint, source_profile, semantic_review)
    if preflight["decision"] == "soft_stop":
        limitation = preflight["limitations"][0]
        raise HTTPException(
            status_code=409,
            detail=f"Preflight soft stop — {limitation['title']}. {limitation['detail']} Remedy: {limitation['remedy']}",
        )
    if preflight["decision"] == "adapt":
        guidance = "; ".join(preflight["adaptation_actions"])
        blueprint = blueprint.model_copy(update={
            "limitations": [
                *blueprint.limitations,
                f"Preflight adaptation guidance based on source duration: {guidance}. Do not treat ordinary capture quality as a blocker.",
            ],
        })

    result: VideoViralizeResponse | None = None
    try:
        result = run_video_viralize(
            project_id=project_id,
            project_directory=directory,
            source_asset_id=payload.source_asset_id,
            reference_asset_id=payload.reference_asset_id,
            source_path=source_path,
            reference_blueprint=blueprint,
            previous_edit_state=project.edit_state,
            remote_ai_consent=payload.remote_ai_consent,
        )
        update_project(project_id, ProjectUpdate(edit_state=result.edit_state))
        return result
    except APIError as exc:
        if result is not None:
            relative_output = Path(str(result.edit_state.get("output_path", "")))
            if not relative_output.is_absolute() and ".." not in relative_output.parts:
                (directory / relative_output).unlink(missing_ok=True)
        raise HTTPException(status_code=502, detail="Video creative agent request failed. Check API access and the configured model.") from exc
    except (ValueError, RuntimeError, OSError, subprocess.SubprocessError) as exc:
        if result is not None:
            relative_output = Path(str(result.edit_state.get("output_path", "")))
            if not relative_output.is_absolute() and ".." not in relative_output.parts:
                (directory / relative_output).unlink(missing_ok=True)
        raise HTTPException(status_code=422, detail=str(exc)) from exc



@app.post("/api/projects/{project_id}/manual/photo", response_model=ManualEditResponse)
def projects_manual_photo_edit(project_id: str, payload: ManualPhotoEditRequest) -> ManualEditResponse:
    try:
        project = get_project(project_id)
        directory = project_directory(project_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail="Invalid project id") from exc
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail="Project not found") from exc

    source_asset = next(
        (item for item in project.assets if item.get("id") == payload.source_asset_id and item.get("category") == "media" and item.get("media_kind") == "photo"),
        None,
    )
    if source_asset is None:
        raise HTTPException(status_code=404, detail="Source photo asset not found")
    relative = Path(str(source_asset.get("storage_path", "")))
    if relative.is_absolute() or ".." in relative.parts:
        raise HTTPException(status_code=400, detail="Invalid source asset path")
    source_path = (directory / relative).resolve()
    if directory not in source_path.parents or not source_path.is_file():
        raise HTTPException(status_code=404, detail="Source photo file not found")

    result: ManualEditResponse | None = None
    try:
        result = apply_manual_photo_edit(
            project_id=project_id,
            project_directory=directory,
            source_asset_id=payload.source_asset_id,
            source_relative_path=relative.as_posix(),
            source_original_path=source_path,
            current_edit_state=project.edit_state,
            operations=payload.operations,
        )
        update_project(project_id, ProjectUpdate(edit_state=result.edit_state))
        return result
    except (ValueError, RuntimeError, OSError, subprocess.SubprocessError) as exc:
        if result is not None:
            output_relative = Path(str(result.edit_state.get("output_path", "")))
            if not output_relative.is_absolute() and ".." not in output_relative.parts:
                (directory / output_relative).unlink(missing_ok=True)
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@app.post("/api/projects/{project_id}/manual/video", response_model=ManualEditResponse)
def projects_manual_video_edit(project_id: str, payload: ManualVideoEditRequest) -> ManualEditResponse:
    try:
        project = get_project(project_id)
        directory = project_directory(project_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail="Invalid project id") from exc
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail="Project not found") from exc

    source_asset = next(
        (item for item in project.assets if item.get("id") == payload.source_asset_id and item.get("category") == "media" and item.get("media_kind") == "video"),
        None,
    )
    if source_asset is None:
        raise HTTPException(status_code=404, detail="Source video asset not found")
    relative = Path(str(source_asset.get("storage_path", "")))
    if relative.is_absolute() or ".." in relative.parts:
        raise HTTPException(status_code=400, detail="Invalid source asset path")
    source_path = (directory / relative).resolve()
    if directory not in source_path.parents or not source_path.is_file():
        raise HTTPException(status_code=404, detail="Source video file not found")

    result: ManualEditResponse | None = None
    try:
        result = apply_manual_video_edit(
            project_id=project_id,
            project_directory=directory,
            source_asset_id=payload.source_asset_id,
            source_relative_path=relative.as_posix(),
            source_original_path=source_path,
            current_edit_state=project.edit_state,
            operations=payload.operations,
        )
        update_project(project_id, ProjectUpdate(edit_state=result.edit_state))
        return result
    except (ValueError, RuntimeError, OSError, subprocess.SubprocessError) as exc:
        if result is not None:
            output_relative = Path(str(result.edit_state.get("output_path", "")))
            if not output_relative.is_absolute() and ".." not in output_relative.parts:
                (directory / output_relative).unlink(missing_ok=True)
        raise HTTPException(status_code=422, detail=str(exc)) from exc



def _timeline_progress_message(stage: str, progress: float) -> str:
    labels = {
        "preparing": "Preparing source clips and render settings…",
        "rendering": "Rendering the timeline with FFmpeg…",
        "verifying": "Verifying the rendered video and decoding every frame…",
        "saving": "Finalizing the render and saving the project state…",
        "completed": "Timeline render completed.",
    }
    return labels.get(stage, f"Timeline render {progress:.0f}% complete.")


def _run_timeline_render_worker(
    project_id: str,
    job_id: str,
    directory: Path,
    current_edit_state: dict[str, object],
    resolved_clips: list[tuple[TimelineClip, Path, str]],
    cancel_event: Event,
) -> None:
    result: ManualEditResponse | None = None
    try:
        _update_timeline_job(
            job_id,
            status="running" if not cancel_event.is_set() else "cancelling",
            stage="preparing",
            progress=2.0,
            message=_timeline_progress_message("preparing", 2.0),
        )

        def report_progress(progress: float, stage: str) -> None:
            with _TIMELINE_JOB_LOCK:
                job = _TIMELINE_JOBS.get(job_id)
                if job is None or job.get("status") == "cancelling":
                    return
                job.update(
                    status="running",
                    progress=max(0.0, min(100.0, progress)),
                    stage=stage,
                    message=_timeline_progress_message(stage, progress),
                )

        result = render_multi_clip_timeline(
            project_id=project_id,
            project_directory=directory,
            current_edit_state=current_edit_state,
            clips=resolved_clips,
            progress_callback=report_progress,
            cancel_event=cancel_event,
        )
        if cancel_event.is_set():
            output_relative = Path(str(result.edit_state.get("output_path", "")))
            if not output_relative.is_absolute() and ".." not in output_relative.parts:
                (directory / output_relative).unlink(missing_ok=True)
            raise TimelineRenderCancelled("Timeline render cancelled by user.")
        current_project = get_project(project_id)
        if current_project.edit_state != current_edit_state:
            output_relative = Path(str(result.edit_state.get("output_path", "")))
            if not output_relative.is_absolute() and ".." not in output_relative.parts:
                (directory / output_relative).unlink(missing_ok=True)
            raise RuntimeError("Project edit state changed while rendering; the render was not committed to the project.")
        update_project(project_id, ProjectUpdate(edit_state=result.edit_state))
        _update_timeline_job(
            job_id,
            status="completed",
            progress=100.0,
            stage="completed",
            message=result.message,
            result=result,
            error=None,
        )
    except TimelineRenderCancelled as exc:
        if result is not None:
            output_relative = Path(str(result.edit_state.get("output_path", "")))
            if not output_relative.is_absolute() and ".." not in output_relative.parts:
                (directory / output_relative).unlink(missing_ok=True)
        _update_timeline_job(
            job_id,
            status="cancelled",
            stage="cancelled",
            message="Render cancelled. The previous project state is unchanged.",
            error=str(exc),
            result=None,
        )
    except Exception as exc:
        if result is not None:
            output_relative = Path(str(result.edit_state.get("output_path", "")))
            if not output_relative.is_absolute() and ".." not in output_relative.parts:
                (directory / output_relative).unlink(missing_ok=True)
        _update_timeline_job(
            job_id,
            status="failed",
            stage="failed",
            message="Timeline render failed; the previous project state is unchanged.",
            error=str(exc),
            result=None,
        )


@app.post("/api/projects/{project_id}/timeline/render", response_model=TimelineRenderJobResponse, status_code=202)
def projects_render_timeline(project_id: str, payload: TimelineRenderRequest) -> TimelineRenderJobResponse:
    try:
        project = get_project(project_id)
        directory = project_directory(project_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail="Invalid project id") from exc
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail="Project not found") from exc

    resolved_clips: list[tuple[TimelineClip, Path, str]] = []
    for clip in payload.clips:
        asset = next(
            (item for item in project.assets if item.get("id") == clip.asset_id and item.get("category") == "media" and item.get("media_kind") == "video"),
            None,
        )
        if asset is None:
            raise HTTPException(status_code=404, detail=f"Timeline source asset not found: {clip.asset_id}")
        relative = Path(str(asset.get("storage_path", "")))
        if relative.is_absolute() or ".." in relative.parts:
            raise HTTPException(status_code=400, detail="Invalid timeline source asset path")
        source_path = (directory / relative).resolve()
        if directory.resolve() not in source_path.parents or not source_path.is_file():
            raise HTTPException(status_code=404, detail="Timeline source video file not found")
        resolved_clips.append((clip, source_path, relative.as_posix()))

    job_id = uuid4().hex
    cancel_event = Event()
    job_record: dict[str, object] = {
        "job_id": job_id,
        "project_id": project_id,
        "status": "queued",
        "progress": 0.0,
        "stage": "queued",
        "message": "Timeline render queued.",
        "result": None,
        "error": None,
    }
    with _TIMELINE_JOB_LOCK:
        _TIMELINE_JOBS[job_id] = job_record
        _TIMELINE_CANCEL_EVENTS[job_id] = cancel_event
        # Keep only a bounded in-memory history; no database or account is involved.
        terminal_jobs = [key for key, value in _TIMELINE_JOBS.items() if value.get("status") in {"completed", "failed", "cancelled"}]
        while len(terminal_jobs) > 50:
            oldest = terminal_jobs.pop(0)
            _TIMELINE_JOBS.pop(oldest, None)
            _TIMELINE_CANCEL_EVENTS.pop(oldest, None)

    worker = Thread(
        target=_run_timeline_render_worker,
        args=(project_id, job_id, directory, project.edit_state, resolved_clips, cancel_event),
        daemon=True,
        name=f"villian-timeline-{job_id[:8]}",
    )
    try:
        worker.start()
    except RuntimeError as exc:
        _update_timeline_job(job_id, status="failed", stage="failed", message="Could not start timeline render worker.", error=str(exc))
        raise HTTPException(status_code=500, detail="Could not start timeline render worker.") from exc
    return TimelineRenderJobResponse.model_validate(job_record)


@app.get("/api/projects/{project_id}/timeline/jobs/{job_id}", response_model=TimelineRenderJobResponse)
def projects_get_timeline_job(project_id: str, job_id: str) -> TimelineRenderJobResponse:
    with _TIMELINE_JOB_LOCK:
        job = _TIMELINE_JOBS.get(job_id)
        if job is None or job.get("project_id") != project_id:
            raise HTTPException(status_code=404, detail="Timeline render job not found")
        return TimelineRenderJobResponse.model_validate(job)


@app.post("/api/projects/{project_id}/timeline/jobs/{job_id}/cancel", response_model=TimelineRenderJobResponse)
def projects_cancel_timeline_job(project_id: str, job_id: str) -> TimelineRenderJobResponse:
    with _TIMELINE_JOB_LOCK:
        job = _TIMELINE_JOBS.get(job_id)
        cancel_event = _TIMELINE_CANCEL_EVENTS.get(job_id)
        if job is None or job.get("project_id") != project_id or cancel_event is None:
            raise HTTPException(status_code=404, detail="Timeline render job not found")
        if job.get("status") in {"queued", "running"}:
            cancel_event.set()
            job.update(status="cancelling", message="Cancellation requested; stopping FFmpeg…")
        return TimelineRenderJobResponse.model_validate(job)


@app.post("/api/projects/{project_id}/agent-chat/photo", response_model=AgentChatPhotoResponse)
def projects_agent_chat_photo(project_id: str, payload: AgentChatRequest) -> AgentChatPhotoResponse:
    try:
        project = get_project(project_id)
        directory = project_directory(project_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail="Invalid project id") from exc
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail="Project not found") from exc

    source_asset = next((item for item in project.assets if item.get("id") == payload.source_asset_id and item.get("category") == "media" and item.get("media_kind") == "photo"), None)
    if source_asset is None:
        raise HTTPException(status_code=404, detail="Source photo asset not found")
    reference = next((item for item in project.references if item.get("media_kind") == "photo" and item.get("status") == "ready" and isinstance(item.get("blueprint"), dict)), None)
    if reference is None:
        raise HTTPException(status_code=409, detail="Analyze a photo reference before using agent chat")
    relative = Path(str(source_asset.get("storage_path", "")))
    if relative.is_absolute() or ".." in relative.parts:
        raise HTTPException(status_code=400, detail="Invalid source asset path")
    source_path = (directory / relative).resolve()
    if directory not in source_path.parents or not source_path.is_file():
        raise HTTPException(status_code=404, detail="Source photo file not found")
    try:
        result = run_photo_agent_chat(project_id, directory, payload.source_asset_id, relative.as_posix(), source_path, project.edit_state, PhotoBlueprint.model_validate(reference["blueprint"]), payload.message, payload.remote_ai_consent)
        update_project(project_id, ProjectUpdate(edit_state=result.edit_state))
        return result
    except APIError as exc:
        raise HTTPException(status_code=502, detail="Photo agent request failed. Check API access and the configured model.") from exc
    except (ValueError, RuntimeError, OSError, subprocess.SubprocessError) as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@app.post("/api/projects/{project_id}/agent-chat/video", response_model=AgentChatVideoResponse)
def projects_agent_chat_video(project_id: str, payload: AgentChatRequest) -> AgentChatVideoResponse:
    try:
        project = get_project(project_id)
        directory = project_directory(project_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail="Invalid project id") from exc
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail="Project not found") from exc

    source_asset = next((item for item in project.assets if item.get("id") == payload.source_asset_id and item.get("category") == "media" and item.get("media_kind") == "video"), None)
    if source_asset is None:
        raise HTTPException(status_code=404, detail="Source video asset not found")
    reference = next((item for item in project.references if item.get("media_kind") == "video" and item.get("status") == "ready" and isinstance(item.get("blueprint"), dict)), None)
    if reference is None:
        raise HTTPException(status_code=409, detail="Analyze a video reference before using agent chat")
    relative = Path(str(source_asset.get("storage_path", "")))
    if relative.is_absolute() or ".." in relative.parts:
        raise HTTPException(status_code=400, detail="Invalid source asset path")
    source_path = (directory / relative).resolve()
    if directory not in source_path.parents or not source_path.is_file():
        raise HTTPException(status_code=404, detail="Source video file not found")
    try:
        result = run_video_agent_chat(project_id, directory, payload.source_asset_id, relative.as_posix(), source_path, project.edit_state, VideoBlueprint.model_validate(reference["blueprint"]), payload.message, payload.remote_ai_consent)
        update_project(project_id, ProjectUpdate(edit_state=result.edit_state))
        return result
    except APIError as exc:
        raise HTTPException(status_code=502, detail="Video agent request failed. Check API access and the configured model.") from exc
    except (ValueError, RuntimeError, OSError, subprocess.SubprocessError) as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@app.get("/api/projects/{project_id}/assets/{asset_id}/profile", response_model=AssetProfileResponse)
def projects_asset_profile(project_id: str, asset_id: str) -> AssetProfileResponse:
    try:
        project = get_project(project_id)
        directory = project_directory(project_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail="Invalid project id") from exc
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail="Project not found") from exc

    asset = next(
        (item for item in project.assets if item.get("id") == asset_id and item.get("category") == "media"),
        None,
    )
    if asset is None:
        raise HTTPException(status_code=404, detail="Source media asset not found")
    relative = Path(str(asset.get("storage_path", "")))
    if relative.is_absolute() or ".." in relative.parts:
        raise HTTPException(status_code=400, detail="Invalid source asset path")

    try:
        base_path, _ = _resolve_base(directory, asset_id, relative.as_posix(), project.edit_state, str(asset.get("media_kind")))
        if asset.get("media_kind") == "video":
            profile = probe_video(base_path)
        elif asset.get("media_kind") == "photo":
            with Image.open(base_path) as image:
                width, height = image.size
                exif = image.getexif()
                focal = exif.get(37386)
                exposure = exif.get(33434)
                profile = {
                    "width": width,
                    "height": height,
                    "aspect_ratio": round(width / height, 5) if height else None,
                    "orientation": "landscape" if width > height else "portrait" if height > width else "square",
                    "mode": image.mode,
                    "focal_length_mm": float(focal) if isinstance(focal, (int, float)) else None,
                    "exposure_seconds": float(exposure) if isinstance(exposure, (int, float)) else None,
                    **measure_photo(base_path),
                }
        else:
            raise ValueError("Unsupported media kind")
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail="Profile base media file not found") from exc
    except (ValueError, RuntimeError, OSError, subprocess.SubprocessError) as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    return AssetProfileResponse(asset_id=asset_id, media_kind=MediaKind(str(asset.get("media_kind"))), profile=profile)
