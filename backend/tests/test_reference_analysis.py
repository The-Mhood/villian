from io import BytesIO

from PIL import Image
from fastapi.testclient import TestClient

from app.main import app


def test_reference_photo_analysis_is_saved(tmp_path, monkeypatch):
    monkeypatch.setenv("VILLIAN_HOME", str(tmp_path / "local-projects"))
    client = TestClient(app)
    project = client.post("/api/projects", json={"title": "Reference analysis"}).json()

    image_bytes = BytesIO()
    Image.new("RGB", (640, 960), (120, 80, 40)).save(image_bytes, format="JPEG")
    upload = client.post(
        f"/api/projects/{project['id']}/assets",
        data={"media_kind": "photo", "category": "reference"},
        files={"file": ("reference.jpg", image_bytes.getvalue(), "image/jpeg")},
    )
    assert upload.status_code == 201
    asset_id = upload.json()["assets"][0]["id"]

    analyzed = client.post(f"/api/projects/{project['id']}/references/{asset_id}/analyze")
    assert analyzed.status_code == 200
    payload = analyzed.json()
    assert payload["status"] == "ready"
    assert payload["media_kind"] == "photo"
    assert payload["blueprint"]["composition"].startswith("portrait orientation")
    assert payload["blueprint"]["confidence"] == "medium"
    assert payload["blueprint"]["limitations"]

    reopened = client.get(f"/api/projects/{project['id']}").json()
    saved_reference = next(item for item in reopened["references"] if item["asset_id"] == asset_id)
    assert saved_reference["blueprint"]["composition"] == payload["blueprint"]["composition"]


def test_reference_analysis_rejects_non_reference_asset(tmp_path, monkeypatch):
    monkeypatch.setenv("VILLIAN_HOME", str(tmp_path / "local-projects"))
    client = TestClient(app)
    project = client.post("/api/projects", json={"title": "Not a reference"}).json()
    upload = client.post(
        f"/api/projects/{project['id']}/assets",
        data={"media_kind": "photo", "category": "media"},
        files={"file": ("photo.jpg", b"not decoded here", "image/jpeg")},
    )
    asset_id = upload.json()["assets"][0]["id"]
    response = client.post(f"/api/projects/{project['id']}/references/{asset_id}/analyze")
    assert response.status_code == 404
