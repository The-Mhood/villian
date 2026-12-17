from __future__ import annotations
import json
import os
import re
import shutil
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4
from pydantic import BaseModel, Field

PROJECT_SCHEMA_VERSION = 1
ID_PATTERN = re.compile(r"^[0-9a-f]{32}$")

def projects_root() -> Path:
    configured = os.environ.get("VILLIAN_HOME")
    root = Path(configured).expanduser() if configured else Path.home() / "Villian Projects"
    root.mkdir(parents=True, exist_ok=True)
    return root.resolve()

class LocalProject(BaseModel):
    id: str = Field(pattern=r"^[0-9a-f]{32}$")
    title: str = Field(min_length=1, max_length=120)
    schema_version: int = PROJECT_SCHEMA_VERSION
    created_at: datetime
    updated_at: datetime
    assets: list[dict[str, object]] = Field(default_factory=list)
    edit_state: dict[str, object] = Field(default_factory=dict)
    references: list[dict[str, object]] = Field(default_factory=list)

class ProjectCreate(BaseModel):
    title: str = Field(min_length=1, max_length=120)

class ProjectUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=120)
    edit_state: dict[str, object] | None = None
    assets: list[dict[str, object]] | None = None
    references: list[dict[str, object]] | None = None

class ProjectDuplicate(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=120)

class ProjectSummary(BaseModel):
    id: str
    title: str
    created_at: datetime
    updated_at: datetime
    asset_count: int
    photo_count: int
    video_count: int
    reference_count: int
    stored_bytes: int
    render_count: int
    latest_media_asset_id: str | None = None

def _project_dir(project_id: str) -> Path:
    if not ID_PATTERN.fullmatch(project_id):
        raise ValueError("Invalid project id")
    root = projects_root()
    directory = (root / project_id).resolve()
    if directory.parent != root:
        raise ValueError("Project path escapes workspace")
    return directory

def project_directory(project_id: str) -> Path:
    """Return a validated path to an existing local project directory."""
    directory = _project_dir(project_id)
    if not directory.is_dir():
        raise FileNotFoundError("Project not found")
    return directory

def _manifest_path(project_id: str) -> Path:
    return _project_dir(project_id) / "project.json"

def _write_manifest(manifest: LocalProject) -> None:
    directory = _project_dir(manifest.id)
    directory.mkdir(parents=True, exist_ok=True)
    destination = directory / "project.json"
    fd, temp_name = tempfile.mkstemp(prefix="project-", suffix=".tmp", dir=directory)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            stream.write(manifest.model_dump_json(indent=2))
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temp_name, destination)
    finally:
        if os.path.exists(temp_name):
            os.unlink(temp_name)

def list_projects() -> list[LocalProject]:
    found: list[LocalProject] = []
    for manifest_path in projects_root().glob("*/project.json"):
        # Ignore temporary staging directories and any non-project folders.
        if not ID_PATTERN.fullmatch(manifest_path.parent.name):
            continue
        try:
            found.append(LocalProject.model_validate_json(manifest_path.read_text(encoding="utf-8")))
        except (OSError, ValueError):
            continue
    return sorted(found, key=lambda item: item.updated_at, reverse=True)

def create_project(title: str) -> LocalProject:
    now = datetime.now(timezone.utc)
    manifest = LocalProject(id=uuid4().hex, title=title.strip(), created_at=now, updated_at=now)
    _write_manifest(manifest)
    for folder in ("assets/originals", "assets/references", "assets/proxies", "snapshots", "renders", "cache"):
        (_project_dir(manifest.id) / folder).mkdir(parents=True, exist_ok=True)
    return manifest

def summarize_project(project: LocalProject) -> ProjectSummary:
    """Build lightweight project-library metadata without exposing filesystem paths."""
    media_assets = [
        asset for asset in project.assets
        if asset.get("category") == "media"
    ]
    references = [
        asset for asset in project.assets
        if asset.get("category") == "reference"
    ]
    photos = [asset for asset in media_assets if asset.get("media_kind") == "photo"]
    videos = [asset for asset in media_assets if asset.get("media_kind") == "video"]
    stored_bytes = sum(
        value for asset in project.assets
        if isinstance((value := asset.get("size_bytes")), int) and not isinstance(value, bool) and value > 0
    )

    latest_media_asset_id = next(
        (
            str(asset["id"]) for asset in reversed(media_assets)
            if isinstance(asset.get("id"), str) and asset.get("id")
        ),
        None,
    )
    render_directory = _project_dir(project.id) / "renders"
    render_count = 0
    if render_directory.is_dir():
        render_count = sum(
            1 for path in render_directory.iterdir()
            if path.is_file() and not path.is_symlink()
        )

    return ProjectSummary(
        id=project.id,
        title=project.title,
        created_at=project.created_at,
        updated_at=project.updated_at,
        asset_count=len(media_assets),
        photo_count=len(photos),
        video_count=len(videos),
        reference_count=len(references),
        stored_bytes=stored_bytes,
        render_count=render_count,
        latest_media_asset_id=latest_media_asset_id,
    )


def list_project_summaries() -> list[ProjectSummary]:
    return [summarize_project(project) for project in list_projects()]


def get_project(project_id: str) -> LocalProject:
    path = _manifest_path(project_id)
    if not path.is_file():
        raise FileNotFoundError("Project not found")
    return LocalProject.model_validate_json(path.read_text(encoding="utf-8"))

def update_project(project_id: str, changes: ProjectUpdate) -> LocalProject:
    current = get_project(project_id)
    values = changes.model_dump(exclude_unset=True)
    for key, value in values.items():
        if value is not None:
            setattr(current, key, value)
    current.updated_at = datetime.now(timezone.utc)
    _write_manifest(current)
    return current

def duplicate_project(project_id: str, title: str | None = None) -> LocalProject:
    """Create an independent copy of a project's durable files and edit history.

    Project identifiers and asset identifiers remain stable inside the copy so
    persisted edit-state references continue to resolve. Snapshot ownership is
    rewritten to the new project ID. Transient caches and provider jobs are not
    copied because jobs belong to the original project/provider submission.
    """
    source_project = get_project(project_id)
    source_directory = project_directory(project_id)
    root = projects_root()

    if title is None:
        duplicate_title = f"Copy of {source_project.title}"[:120]
    else:
        duplicate_title = title.strip()
        if not duplicate_title:
            raise ValueError("Duplicate project title cannot be empty")

    new_id = uuid4().hex
    now = datetime.now(timezone.utc)
    duplicate = source_project.model_copy(update={
        "id": new_id,
        "title": duplicate_title,
        "created_at": now,
        "updated_at": now,
    })

    # Do not follow symlinks from project-managed content during a copy.
    for candidate in source_directory.rglob("*"):
        if candidate.is_symlink():
            raise ValueError("Project contains a symbolic link and cannot be duplicated safely")

    staging = Path(tempfile.mkdtemp(prefix=f".{new_id}-", dir=root))
    destination = root / new_id
    try:
        for child in source_directory.iterdir():
            if child.name in {"cache", "generation_jobs.json"}:
                continue
            target = staging / child.name
            if child.is_dir():
                shutil.copytree(child, target, symlinks=False)
            elif child.is_file():
                shutil.copy2(child, target)

        snapshot_directory = staging / "snapshots"
        if snapshot_directory.exists():
            for snapshot_path in snapshot_directory.glob("*.json"):
                try:
                    snapshot = json.loads(snapshot_path.read_text(encoding="utf-8"))
                except (OSError, json.JSONDecodeError) as exc:
                    raise ValueError("Project contains an unreadable recovery snapshot") from exc
                if not isinstance(snapshot, dict) or snapshot.get("project_id") != project_id:
                    raise ValueError("Project contains a recovery snapshot with invalid ownership")
                snapshot["project_id"] = new_id
                snapshot_path.write_text(json.dumps(snapshot, indent=2), encoding="utf-8")

        # Write the new manifest inside the staging directory. The directory is
        # made visible only after all durable project data has been copied.
        (staging / "project.json").write_text(duplicate.model_dump_json(indent=2), encoding="utf-8")
        os.rename(staging, destination)
    except Exception:
        shutil.rmtree(staging, ignore_errors=True)
        raise

    return duplicate


def delete_project(project_id: str) -> None:
    directory = _project_dir(project_id)
    if not directory.exists():
        raise FileNotFoundError("Project not found")
    # Intentional project deletion is scoped to its validated generated ID folder.
    shutil.rmtree(directory)
