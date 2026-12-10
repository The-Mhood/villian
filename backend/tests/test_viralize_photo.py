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
