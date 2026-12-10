from __future__ import annotations
import json
import os
import re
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

def delete_project(project_id: str) -> None:
    directory = _project_dir(project_id)
    if not directory.exists():
        raise FileNotFoundError("Project not found")
    # Intentional project deletion is scoped to its validated generated ID folder.
    import shutil
    shutil.rmtree(directory)
