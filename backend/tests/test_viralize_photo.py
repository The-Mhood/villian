from io import BytesIO
import json

from PIL import Image, ImageDraw
from fastapi.testclient import TestClient

from app.main import app


def gradient_bytes(seed: int) -> bytes:
    image = Image.new("RGB", (320, 200))
    draw = ImageDraw.Draw(image)
    for x in range(image.width):
        color = ((x + seed) % 256, (x * 2 + seed * 3) % 256, (x * 3 + seed * 7) % 256)
        draw.line((x, 0, x, image.height), fill=color)
    buffer = BytesIO()
    image.save(buffer, format="PNG")
    return buffer.getvalue()


def test_photo_viralize_runs_saves_snapshot_and_serves_output(tmp_path, monkeypatch):
    monkeypatch.setenv("VILLIAN_HOME", str(tmp_path / "projects"))
    client = TestClient(app)
    project = client.post("/api/projects", json={"title": "Photo VIRALIZE"}).json()
    project_id = project["id"]

    seeded = client.put(f"/api/projects/{project_id}", json={"edit_state": {"prior": "manual-state"}})
    assert seeded.status_code == 200

    source_upload = client.post(
        f"/api/projects/{project_id}/assets",
        data={"media_kind": "photo", "category": "media"},
        files={"file": ("source.png", gradient_bytes(10), "image/png")},
    )
    reference_upload = client.post(
        f"/api/projects/{project_id}/assets",
        data={"media_kind": "photo", "category": "reference"},
        files={"file": ("reference.png", gradient_bytes(70), "image/png")},
    )
    source_id = source_upload.json()["assets"][0]["id"]
    reference_id = next(asset["id"] for asset in reference_upload.json()["assets"] if asset["category"] == "reference")
    source_original = client.get(f"/api/projects/{project_id}/assets/{source_id}").content

    analyzed = client.post(f"/api/projects/{project_id}/references/{reference_id}/analyze")
    assert analyzed.status_code == 200, analyzed.text
    assert analyzed.json()["blueprint"]["measured_contrast"] is not None

    response = client.post(
        f"/api/projects/{project_id}/viralize/photo",
        json={"source_asset_id": source_id, "reference_asset_id": reference_id, "remote_ai_consent": False},
    )
    assert response.status_code == 200, response.text
    result = response.json()
    assert result["status"] == "ready"
    assert result["plan"]["provider"] == "local-planner"
    assert result["plan"]["operations"]
    assert all("parameters" not in operation for operation in result["plan"]["operations"])
    assert result["quality_checks"]["output_decodes"] is True
    assert result["quality_checks"]["source_original_preserved"] is True

    persisted = client.get(f"/api/projects/{project_id}").json()
    assert persisted["edit_state"]["mode"] == "viralize"
    assert persisted["edit_state"]["snapshot_id"] == result["snapshot_id"]
    snapshot_path = tmp_path / "projects" / project_id / "snapshots" / f"{result['snapshot_id']}.json"
    snapshot = json.loads(snapshot_path.read_text(encoding="utf-8"))
    assert snapshot["edit_state"] == {"prior": "manual-state"}

    fetched_output = client.get(f"/api/projects/{project_id}/renders/{result['run_id']}")
    assert fetched_output.status_code == 200
    assert len(fetched_output.content) > 100
    fetched_source = client.get(f"/api/projects/{project_id}/assets/{source_id}")
    assert fetched_source.content == source_original

    restored = client.post(f"/api/projects/{project_id}/snapshots/{result['snapshot_id']}/restore")
    assert restored.status_code == 200
    assert restored.json()["edit_state"] == {"prior": "manual-state"}


def test_photo_viralize_requires_an_analyzed_reference(tmp_path, monkeypatch):
    monkeypatch.setenv("VILLIAN_HOME", str(tmp_path / "projects"))
    client = TestClient(app)
    project = client.post("/api/projects", json={"title": "No blueprint"}).json()
    source_upload = client.post(
        f"/api/projects/{project['id']}/assets",
        data={"media_kind": "photo", "category": "media"},
        files={"file": ("source.png", gradient_bytes(5), "image/png")},
    )
    reference_upload = client.post(
        f"/api/projects/{project['id']}/assets",
        data={"media_kind": "photo", "category": "reference"},
        files={"file": ("reference.png", gradient_bytes(90), "image/png")},
    )
    source_id = source_upload.json()["assets"][0]["id"]
    reference_id = next(asset["id"] for asset in reference_upload.json()["assets"] if asset["category"] == "reference")
    response = client.post(
        f"/api/projects/{project['id']}/viralize/photo",
        json={"source_asset_id": source_id, "reference_asset_id": reference_id},
    )
    assert response.status_code == 409, response.text



def test_ai_quality_review_allows_one_targeted_revision(tmp_path, monkeypatch):
    from app.schemas import PhotoEditPlan, PlannedPhotoOperation, PhotoQualityReview

    monkeypatch.setenv("VILLIAN_HOME", str(tmp_path / "projects"))
    planner_calls = []

    def fake_plan(source_path, reference, remote_ai_consent, revision_feedback=None, previous_plan=None):
        planner_calls.append(revision_feedback)
        return PhotoEditPlan(
            summary="Conservative AI-directed contrast adjustment",
            operations=[PlannedPhotoOperation(operation="contrast", factor=1.1, rationale="Match measured reference contrast.")],
            provider="openai-agent",
        )

    reviews = iter([
        PhotoQualityReview(passed=False, identity_preserved=True, realism_score=0.6, plan_adherence_score=0.6, artifact_flags=["Contrast slightly overshot."], summary="Candidate needs a smaller contrast change.", revision_instructions="Reduce the contrast factor a little; leave all other properties unchanged."),
        PhotoQualityReview(passed=True, identity_preserved=True, realism_score=0.92, plan_adherence_score=0.9, summary="Targeted revision looks natural and follows the plan."),
    ])
    monkeypatch.setattr("app.viralize_service.plan_photo_edit", fake_plan)
    monkeypatch.setattr("app.viralize_service.review_photo_quality", lambda *args: next(reviews))

    client = TestClient(app)
    project = client.post("/api/projects", json={"title": "Bounded QC loop"}).json()
    source_upload = client.post(
        f"/api/projects/{project['id']}/assets",
        data={"media_kind": "photo", "category": "media"},
        files={"file": ("source.png", gradient_bytes(20), "image/png")},
    )
    reference_upload = client.post(
        f"/api/projects/{project['id']}/assets",
        data={"media_kind": "photo", "category": "reference"},
        files={"file": ("reference.png", gradient_bytes(80), "image/png")},
    )
    source_id = source_upload.json()["assets"][0]["id"]
    reference_id = next(asset["id"] for asset in reference_upload.json()["assets"] if asset["category"] == "reference")
    analyzed = client.post(f"/api/projects/{project['id']}/references/{reference_id}/analyze")
    assert analyzed.status_code == 200, analyzed.text

    result = client.post(
        f"/api/projects/{project['id']}/viralize/photo",
        json={"source_asset_id": source_id, "reference_asset_id": reference_id, "remote_ai_consent": True},
    )
    assert result.status_code == 200, result.text
    payload = result.json()
    assert payload["plan"]["provider"] == "openai-agent"
    assert payload["quality_review"]["passed"] is True
    assert payload["quality_checks"]["ai_revision_attempts"] == 1
    assert len(planner_calls) == 2
    assert planner_calls[1] is not None


def test_failed_ai_quality_review_falls_back_to_local_plan(tmp_path, monkeypatch):
    from app.schemas import PhotoEditPlan, PlannedPhotoOperation, PhotoQualityReview

    monkeypatch.setenv("VILLIAN_HOME", str(tmp_path / "projects"))
    monkeypatch.setattr(
        "app.viralize_service.plan_photo_edit",
        lambda *args, **kwargs: PhotoEditPlan(
            summary="AI-directed edit candidate",
            operations=[PlannedPhotoOperation(operation="contrast", factor=1.15, rationale="Reference style match.")],
            provider="openai-agent",
        ),
    )
    reviews = iter([
        PhotoQualityReview(passed=False, identity_preserved=False, realism_score=0.4, plan_adherence_score=0.4, artifact_flags=["Subject changed."], summary="The edit altered the subject.", revision_instructions="Preserve the subject."),
        PhotoQualityReview(passed=False, identity_preserved=False, realism_score=0.45, plan_adherence_score=0.5, artifact_flags=["Subject identity remains altered."], summary="Second candidate still changes the subject."),
    ])
    monkeypatch.setattr("app.viralize_service.review_photo_quality", lambda *args: next(reviews))

    client = TestClient(app)
    project = client.post("/api/projects", json={"title": "QC fallback"}).json()
    source_upload = client.post(
        f"/api/projects/{project['id']}/assets",
        data={"media_kind": "photo", "category": "media"},
        files={"file": ("source.png", gradient_bytes(25), "image/png")},
    )
    reference_upload = client.post(
        f"/api/projects/{project['id']}/assets",
        data={"media_kind": "photo", "category": "reference"},
        files={"file": ("reference.png", gradient_bytes(95), "image/png")},
    )
    source_id = source_upload.json()["assets"][0]["id"]
    reference_id = next(asset["id"] for asset in reference_upload.json()["assets"] if asset["category"] == "reference")
    analyzed = client.post(f"/api/projects/{project['id']}/references/{reference_id}/analyze")
    assert analyzed.status_code == 200, analyzed.text

    result = client.post(
        f"/api/projects/{project['id']}/viralize/photo",
        json={"source_asset_id": source_id, "reference_asset_id": reference_id, "remote_ai_consent": True},
    )
    assert result.status_code == 200, result.text
    payload = result.json()
    assert payload["plan"]["provider"] == "local-planner"
    assert payload["quality_review"]["passed"] is False
    assert payload["quality_checks"]["ai_review_rejected_plan"] is True
    assert "local fallback" in payload["message"]



def test_generative_photo_operation_routes_to_image_model_adapter(tmp_path, monkeypatch):
    import shutil
    from app.schemas import PhotoEditPlan, PlannedPhotoOperation, PhotoQualityReview

    monkeypatch.setenv("VILLIAN_HOME", str(tmp_path / "projects"))
    plan = PhotoEditPlan(
        summary="Make the requested reference-specific background adjustment only.",
        operations=[
            PlannedPhotoOperation(
                operation="generative_edit",
                prompt="Replace only the background with a natural softly lit studio wall.",
                rationale="The reference specifically requires a content-aware background change.",
            ),
        ],
        provider="openai-agent",
    )
    monkeypatch.setattr("app.viralize_service.plan_photo_edit", lambda *args, **kwargs: plan)
    generated_models = []

    def fake_image_edit(source_path, prompt, output_path):
        assert "background" in prompt
        shutil.copyfile(source_path, output_path)
        generated_models.append("mock-gpt-image-2.6-sunburst")
        return "mock-gpt-image-2.6-sunburst"

    monkeypatch.setattr("app.viralize_service.generate_or_edit_photo", fake_image_edit)
    monkeypatch.setattr(
        "app.viralize_service.review_photo_quality",
        lambda *args: PhotoQualityReview(passed=True, identity_preserved=True, realism_score=0.95, plan_adherence_score=0.92, summary="The candidate appears natural and follows the scoped edit."),
    )

    client = TestClient(app)
    project = client.post("/api/projects", json={"title": "Selective generation"}).json()
    source_upload = client.post(
        f"/api/projects/{project['id']}/assets",
        data={"media_kind": "photo", "category": "media"},
        files={"file": ("source.png", gradient_bytes(30), "image/png")},
    )
    reference_upload = client.post(
        f"/api/projects/{project['id']}/assets",
        data={"media_kind": "photo", "category": "reference"},
        files={"file": ("reference.png", gradient_bytes(100), "image/png")},
    )
    source_id = source_upload.json()["assets"][0]["id"]
    reference_id = next(asset["id"] for asset in reference_upload.json()["assets"] if asset["category"] == "reference")
    analyzed = client.post(f"/api/projects/{project['id']}/references/{reference_id}/analyze")
    assert analyzed.status_code == 200, analyzed.text

    response = client.post(
        f"/api/projects/{project['id']}/viralize/photo",
        json={"source_asset_id": source_id, "reference_asset_id": reference_id, "remote_ai_consent": True},
    )
    assert response.status_code == 200, response.text
    result = response.json()
    assert result["plan"]["operations"][0]["operation"] == "generative_edit"
    assert result["quality_checks"]["generative_edit_used"] is True
    assert result["quality_checks"]["image_edit_model"] == "mock-gpt-image-2.6-sunburst"
    assert result["quality_review"]["passed"] is True
    assert generated_models == ["mock-gpt-image-2.6-sunburst"]



def test_generative_plan_is_rejected_without_remote_consent(tmp_path, monkeypatch):
    import pytest
    from PIL import Image
    from app.schemas import Confidence, PhotoBlueprint, PhotoEditPlan, PlannedPhotoOperation
    from app.viralize_service import run_photo_viralize

    source = tmp_path / "source.png"
    Image.new("RGB", (64, 64), (80, 90, 100)).save(source, format="PNG")
    plan = PhotoEditPlan(
        summary="Content-aware edit",
        operations=[PlannedPhotoOperation(operation="generative_edit", prompt="Replace only the background with a natural wall.", rationale="Reference requires a content-aware background change.")],
        provider="openai-agent",
    )
    monkeypatch.setattr("app.viralize_service.plan_photo_edit", lambda *args, **kwargs: plan)
    project_directory = tmp_path / "project"
    with pytest.raises(ValueError, match="consented OpenAI"):
        run_photo_viralize(
            project_id="project",
            project_directory=project_directory,
            source_asset_id="a" * 32,
            reference_asset_id="b" * 32,
            source_path=source,
            reference_blueprint=PhotoBlueprint(confidence=Confidence.LOW),
            previous_edit_state={},
            remote_ai_consent=False,
        )
    assert not (project_directory / "snapshots").exists()
