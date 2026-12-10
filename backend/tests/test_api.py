from fastapi.testclient import TestClient
from app.main import app

def test_local_project_routes(tmp_path, monkeypatch):
    monkeypatch.setenv("VILLIAN_HOME", str(tmp_path / "local-projects"))
    client = TestClient(app)
    response = client.post("/api/projects", json={"title": "Portrait test"})
    assert response.status_code == 201
    project_id = response.json()["id"]
    assert client.get("/api/projects").json()[0]["title"] == "Portrait test"
    updated = client.put(f"/api/projects/{project_id}", json={"edit_state": {"zoom": 1.2}})
    assert updated.status_code == 200
    assert updated.json()["edit_state"]["zoom"] == 1.2
    assert client.delete(f"/api/projects/{project_id}").status_code == 204

def test_media_upload_is_saved_and_served(tmp_path, monkeypatch):
    monkeypatch.setenv("VILLIAN_HOME", str(tmp_path / "local-projects"))
    client = TestClient(app)
    project = client.post("/api/projects", json={"title": "Media persistence"}).json()

    upload = client.post(
        f"/api/projects/{project['id']}/assets",
        data={"media_kind": "photo", "category": "media"},
        files={"file": ("portrait.jpg", b"sample-image-bytes", "image/jpeg")},
    )
    assert upload.status_code == 201
    saved = upload.json()
    assert len(saved["assets"]) == 1
    asset = saved["assets"][0]
    assert asset["original_name"] == "portrait.jpg"
    assert asset["size_bytes"] == len(b"sample-image-bytes")
    assert asset["storage_path"].startswith("assets/originals/")

    fetched = client.get(f"/api/projects/{project['id']}/assets/{asset['id']}")
    assert fetched.status_code == 200
    assert fetched.content == b"sample-image-bytes"

    reopened = client.get(f"/api/projects/{project['id']}")
    assert reopened.json()["assets"][0]["id"] == asset["id"]


def test_media_upload_rejects_extension_mismatch(tmp_path, monkeypatch):
    monkeypatch.setenv("VILLIAN_HOME", str(tmp_path / "local-projects"))
    client = TestClient(app)
    project = client.post("/api/projects", json={"title": "Invalid upload"}).json()
    response = client.post(
        f"/api/projects/{project['id']}/assets",
        data={"media_kind": "photo", "category": "media"},
        files={"file": ("malware.exe", b"not-a-photo", "application/octet-stream")},
    )
    assert response.status_code == 415


def test_agent_chat_requires_analyzed_reference(tmp_path, monkeypatch):
    monkeypatch.setenv("VILLIAN_HOME", str(tmp_path / "local-projects"))
    client = TestClient(app)
    project = client.post("/api/projects", json={"title": "Agent chat"}).json()
    upload = client.post(
        f"/api/projects/{project['id']}/assets",
        data={"media_kind": "photo", "category": "media"},
        files={"file": ("portrait.jpg", b"sample-image-bytes", "image/jpeg")},
    )
    assert upload.status_code == 201
    source_asset_id = upload.json()["assets"][0]["id"]

    response = client.post(
        f"/api/projects/{project['id']}/agent-chat/photo",
        json={"source_asset_id": source_asset_id, "message": "Make the lighting softer", "remote_ai_consent": True},
    )
    assert response.status_code == 409
    assert "Analyze a photo reference" in response.json()["detail"]



def test_video_viralize_soft_stops_when_source_duration_is_fundamentally_short(tmp_path, monkeypatch):
    monkeypatch.setenv("VILLIAN_HOME", str(tmp_path / "local-projects"))
    from app import main
    from app.schemas import VideoBlueprint

    monkeypatch.setattr(main, "probe_video", lambda _path: {"duration_seconds": 30.0, "width": 640, "height": 360})
    monkeypatch.setattr(main, "run_video_viralize", lambda **_kwargs: (_ for _ in ()).throw(AssertionError("VIRALIZE must not run after a preflight soft stop")))
    client = TestClient(app)
    project = client.post("/api/projects", json={"title": "Preflight soft stop"}).json()

    source_upload = client.post(
        f"/api/projects/{project['id']}/assets",
        data={"media_kind": "video", "category": "media"},
        files={"file": ("source.mp4", b"mock-video-bytes", "video/mp4")},
    )
    reference_upload = client.post(
        f"/api/projects/{project['id']}/assets",
        data={"media_kind": "video", "category": "reference"},
        files={"file": ("reference.mp4", b"mock-reference-bytes", "video/mp4")},
    )
    assert source_upload.status_code == 201
    assert reference_upload.status_code == 201
    source_id = source_upload.json()["assets"][0]["id"]
    reference_id = next(asset["id"] for asset in reference_upload.json()["assets"] if asset["category"] == "reference")
    blueprint = VideoBlueprint(target_duration_seconds=120, creative_objective="tutorial").model_dump(mode="json")
    updated = client.put(
        f"/api/projects/{project['id']}",
        json={"references": [{"asset_id": reference_id, "status": "ready", "media_kind": "video", "blueprint": blueprint}]},
    )
    assert updated.status_code == 200

    response = client.post(
        f"/api/projects/{project['id']}/viralize/video",
        json={"source_asset_id": source_id, "reference_asset_id": reference_id},
    )
    assert response.status_code == 409
    assert "Preflight soft stop" in response.json()["detail"]
    assert "Import more distinct footage" in response.json()["detail"]



def test_reference_requirements_endpoint_caches_and_enforces_consent_semantic_soft_stop(tmp_path, monkeypatch):
    monkeypatch.setenv("VILLIAN_HOME", str(tmp_path / "local-projects"))
    from app import main
    from app.schemas import SourceReferenceCompatibility, VideoBlueprint

    monkeypatch.setattr(main, "probe_video", lambda _path: {"duration_seconds": 58.0, "width": 1280, "height": 720})
    monkeypatch.setattr(main, "is_configured", lambda: True)
    monkeypatch.setattr(main, "analyze_video_with_vision", lambda _path: VideoBlueprint(creative_objective="landscape montage"))
    monkeypatch.setattr(
        main,
        "compare_video_blueprints_with_vision",
        lambda _reference, _source: SourceReferenceCompatibility(
            compatibility="fundamental_mismatch",
            confidence="high",
            creative_objective_match=False,
            missing_essential_elements=["Instructional demonstration footage"],
            soft_stop_reason="The source is a landscape montage while the reference is a step-by-step tutorial.",
            summary="The source and reference creative objectives are fundamentally unrelated.",
        ),
    )
    monkeypatch.setattr(main, "run_video_viralize", lambda **_kwargs: (_ for _ in ()).throw(AssertionError("VIRALIZE must not run after semantic soft stop")))
    client = TestClient(app)
    project = client.post("/api/projects", json={"title": "Semantic requirements"}).json()
    source_upload = client.post(
        f"/api/projects/{project['id']}/assets",
        data={"media_kind": "video", "category": "media"},
        files={"file": ("source.mp4", b"mock-source", "video/mp4")},
    )
    reference_upload = client.post(
        f"/api/projects/{project['id']}/assets",
        data={"media_kind": "video", "category": "reference"},
        files={"file": ("reference.mp4", b"mock-reference", "video/mp4")},
    )
    source_id = next(asset["id"] for asset in source_upload.json()["assets"] if asset["category"] == "media")
    reference_id = next(asset["id"] for asset in reference_upload.json()["assets"] if asset["category"] == "reference")
    blueprint = VideoBlueprint(target_duration_seconds=60, creative_objective="product showcase").model_dump(mode="json")
    updated = client.put(
        f"/api/projects/{project['id']}",
        json={"references": [{"asset_id": reference_id, "status": "ready", "media_kind": "video", "blueprint": blueprint}]},
    )
    assert updated.status_code == 200

    response = client.get(
        f"/api/projects/{project['id']}/references/{reference_id}/requirements",
        params={"source_asset_id": source_id, "remote_ai_consent": "true"},
    )
    assert response.status_code == 200, response.text
    preflight = response.json()["preflight"]
    assert preflight["decision"] == "soft_stop"
    assert preflight["semantic_review"]["compatibility"] == "fundamental_mismatch"

    persisted = client.get(f"/api/projects/{project['id']}").json()
    cached = next(item for item in persisted["references"] if item["asset_id"] == reference_id)["semantic_preflight"]
    assert cached["source_asset_id"] == source_id
    assert cached["review"]["compatibility"] == "fundamental_mismatch"

    viralize = client.post(
        f"/api/projects/{project['id']}/viralize/video",
        json={"source_asset_id": source_id, "reference_asset_id": reference_id, "remote_ai_consent": True},
    )
    assert viralize.status_code == 409
    assert "Preflight soft stop" in viralize.json()["detail"]
    assert "landscape montage while the reference is a step-by-step tutorial" in viralize.json()["detail"]
