from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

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
    return {
        "media_kinds": ["video", "photo"],
        "local_projects": True,
        "reference_analysis": False,
        "viralize_render": False,
        "note": "Analysis and render capabilities are being connected in implementation batches; unavailable features are not mocked.",
    }
