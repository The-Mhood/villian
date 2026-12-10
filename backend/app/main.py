from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from app.projects import ProjectCreate, ProjectUpdate, LocalProject, create_project, list_projects, get_project, update_project, delete_project

app = FastAPI(title="Villian Local Media API", version="0.1.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000", "http://127.0.0.1:3000"],
    allow_credentials=False,
    allow_methods=["GET", "POST", "PUT", "DELETE"],
    allow_headers=["Content-Type"],
)

@app.get("/api/health")
def health() -> dict[str, str]:
    return {"status": "ok", "service": "villian-local-api", "storage": "local-filesystem"}

@app.get("/api/capabilities")
def capabilities() -> dict[str, object]:
    return {"media_kinds": ["video", "photo"], "local_projects": True, "reference_analysis": False, "viralize_render": False, "note": "Analysis and render capabilities are being connected in implementation batches; unavailable features are not mocked."}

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
