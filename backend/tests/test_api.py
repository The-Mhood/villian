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
