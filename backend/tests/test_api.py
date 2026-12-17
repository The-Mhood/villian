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



def test_project_duplicate_copies_assets_state_and_rebases_recovery_snapshots(tmp_path, monkeypatch):
    import json
    from app.projects import project_directory

    monkeypatch.setenv("VILLIAN_HOME", str(tmp_path / "local-projects"))
    client = TestClient(app)
    project = client.post("/api/projects", json={"title": "Campaign master"}).json()
    project_id = project["id"]

    media_upload = client.post(
        f"/api/projects/{project_id}/assets",
        data={"media_kind": "photo", "category": "media"},
        files={"file": ("source.jpg", b"original-source-bytes", "image/jpeg")},
    )
    reference_upload = client.post(
        f"/api/projects/{project_id}/assets",
        data={"media_kind": "photo", "category": "reference"},
        files={"file": ("reference.jpg", b"reference-bytes", "image/jpeg")},
    )
    assert media_upload.status_code == 201
    assert reference_upload.status_code == 201
    media_asset = next(asset for asset in media_upload.json()["assets"] if asset["category"] == "media")
    reference_asset = next(asset for asset in reference_upload.json()["assets"] if asset["category"] == "reference")

    updated = client.put(
        f"/api/projects/{project_id}",
        json={
            "edit_state": {"mode": "manual", "exposure": 0.8},
            "references": [{
                "asset_id": reference_asset["id"],
                "status": "ready",
                "media_kind": "photo",
                "blueprint": {"lighting": "soft", "palette": ["warm"]},
            }],
        },
    )
    assert updated.status_code == 200

    source_directory = project_directory(project_id)
    snapshot_id = "a" * 32
    (source_directory / "snapshots" / f"{snapshot_id}.json").write_text(
        json.dumps({
            "snapshot_id": snapshot_id,
            "project_id": project_id,
            "reason": "before-manual-edit",
            "edit_state": {"mode": "original", "exposure": 0.1},
        }),
        encoding="utf-8",
    )
    (source_directory / "generation_jobs.json").write_text(
        json.dumps({"provider-job-1": {"status": "running"}}),
        encoding="utf-8",
    )
    (source_directory / "cache").mkdir(exist_ok=True)
    (source_directory / "cache" / "temporary.bin").write_bytes(b"temporary-cache")

    duplicated_response = client.post(f"/api/projects/{project_id}/duplicate")
    assert duplicated_response.status_code == 201, duplicated_response.text
    duplicated = duplicated_response.json()
    duplicate_id = duplicated["id"]

    assert duplicate_id != project_id
    assert duplicated["title"] == "Copy of Campaign master"
    assert duplicated["assets"] == updated.json()["assets"]
    assert duplicated["references"] == updated.json()["references"]
    assert duplicated["edit_state"] == updated.json()["edit_state"]
    assert duplicated["created_at"] != project["created_at"]

    duplicate_media = client.get(
        f"/api/projects/{duplicate_id}/assets/{media_asset['id']}"
    )
    original_media = client.get(
        f"/api/projects/{project_id}/assets/{media_asset['id']}"
    )
    assert duplicate_media.status_code == 200
    assert duplicate_media.content == b"original-source-bytes"
    assert original_media.content == b"original-source-bytes"

    duplicate_directory = project_directory(duplicate_id)
    assert (
        duplicate_directory / media_asset["storage_path"]
    ).resolve() != (source_directory / media_asset["storage_path"]).resolve()
    assert not (duplicate_directory / "cache").exists()

    # Provider jobs are intentionally not cloned: they belong to the original
    # project and must not be polled or downloaded twice from a copied workspace.
    jobs = client.get(f"/api/projects/{duplicate_id}/video-generation/jobs")
    assert jobs.status_code == 200
    assert jobs.json() == []

    # The copied recovery point must belong to the new project and remain restorable.
    copied_snapshot = json.loads(
        (duplicate_directory / "snapshots" / f"{snapshot_id}.json").read_text(encoding="utf-8")
    )
    assert copied_snapshot["project_id"] == duplicate_id
    restored = client.post(f"/api/projects/{duplicate_id}/snapshots/{snapshot_id}/restore")
    assert restored.status_code == 200
    assert restored.json()["edit_state"] == {"mode": "original", "exposure": 0.1}

    # Restoring the duplicate must not change the original project's edit state.
    original_after_restore = client.get(f"/api/projects/{project_id}").json()
    assert original_after_restore["edit_state"] == {"mode": "manual", "exposure": 0.8}


def test_project_duplicate_accepts_custom_title_and_handles_missing_projects(tmp_path, monkeypatch):
    monkeypatch.setenv("VILLIAN_HOME", str(tmp_path / "local-projects"))
    client = TestClient(app)
    project = client.post("/api/projects", json={"title": "Original project"}).json()

    duplicated = client.post(
        f"/api/projects/{project['id']}/duplicate",
        json={"title": "Spring campaign alternate"},
    )
    assert duplicated.status_code == 201
    assert duplicated.json()["title"] == "Spring campaign alternate"

    assert client.post("/api/projects/not-a-project-id/duplicate").status_code == 400
    missing_id = "f" * 32
    assert client.post(f"/api/projects/{missing_id}/duplicate").status_code == 404

    empty_title = client.post(
        f"/api/projects/{project['id']}/duplicate",
        json={"title": "   "},
    )
    assert empty_title.status_code == 400



def test_project_library_overview_returns_compact_media_and_storage_metadata(tmp_path, monkeypatch):
    from app.projects import project_directory

    monkeypatch.setenv("VILLIAN_HOME", str(tmp_path / "local-projects"))
    client = TestClient(app)
    project = client.post("/api/projects", json={"title": "Project library card"}).json()
    project_id = project["id"]

    photo = client.post(
        f"/api/projects/{project_id}/assets",
        data={"media_kind": "photo", "category": "media"},
        files={"file": ("portrait.jpg", b"photo-bytes", "image/jpeg")},
    )
    video = client.post(
        f"/api/projects/{project_id}/assets",
        data={"media_kind": "video", "category": "media"},
        files={"file": ("cut.mp4", b"video-bytes", "video/mp4")},
    )
    reference = client.post(
        f"/api/projects/{project_id}/assets",
        data={"media_kind": "photo", "category": "reference"},
        files={"file": ("style.jpg", b"reference-bytes", "image/jpeg")},
    )
    assert photo.status_code == video.status_code == reference.status_code == 201

    photo_id = next(asset["id"] for asset in photo.json()["assets"] if asset["original_name"] == "portrait.jpg")
    # The video-upload response includes both media assets; select the newly
    # uploaded file by its name rather than taking the first media record.
    video_id = next(asset["id"] for asset in video.json()["assets"] if asset["original_name"] == "cut.mp4")
    render_directory = project_directory(project_id) / "renders"
    (render_directory / "render-output.mp4").write_bytes(b"rendered-output")

    # A concurrent duplicate operation stages its manifest before an atomic
    # directory rename. Staging folders must never appear as real projects.
    staging_directory = project_directory(project_id).parent / ".copy-in-progress"
    staging_directory.mkdir()
    staging_manifest = client.get(f"/api/projects/{project_id}").text
    (staging_directory / "project.json").write_text(staging_manifest, encoding="utf-8")

    response = client.get("/api/projects/overview")
    assert response.status_code == 200
    assert len(response.json()) == 1
    summary = response.json()[0]
    assert summary == {
        "id": project_id,
        "title": "Project library card",
        "created_at": project["created_at"],
        "updated_at": summary["updated_at"],
        "asset_count": 2,
        "photo_count": 1,
        "video_count": 1,
        "reference_count": 1,
        "stored_bytes": len(b"photo-bytes") + len(b"video-bytes") + len(b"reference-bytes"),
        "render_count": 1,
        "latest_media_asset_id": video_id,
    }
    assert summary["latest_media_asset_id"] != photo_id
    # The compact library response must not leak internal storage paths.
    assert "storage_path" not in summary



def test_project_duplicate_rejects_symbolic_links_without_creating_a_copy(tmp_path, monkeypatch):
    from app.projects import project_directory

    monkeypatch.setenv("VILLIAN_HOME", str(tmp_path / "local-projects"))
    client = TestClient(app)
    project = client.post("/api/projects", json={"title": "Symlink safety"}).json()
    project_directory_path = project_directory(project["id"])

    external_file = tmp_path / "outside-project.txt"
    external_file.write_text("must not be followed", encoding="utf-8")
    (project_directory_path / "external-link.txt").symlink_to(external_file)

    response = client.post(f"/api/projects/{project['id']}/duplicate")
    assert response.status_code == 400
    assert "symbolic link" in response.json()["detail"]
    assert [item["id"] for item in client.get("/api/projects").json()] == [project["id"]]
