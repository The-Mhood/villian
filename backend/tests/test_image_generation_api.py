import base64
from io import BytesIO

from fastapi.testclient import TestClient
from PIL import Image

from app.main import app


def test_text_to_image_generation_saves_image_to_project(tmp_path, monkeypatch):
    monkeypatch.setenv("VILLIAN_HOME", str(tmp_path / "projects"))
    monkeypatch.setenv("XAI_API_KEY", "test-xai-key")
    monkeypatch.setenv("VILLIAN_XAI_IMAGE_GENERATION_MODEL", "grok-imagine-image-2.0")
    image_buffer = BytesIO()
    Image.new("RGB", (128, 96), (120, 90, 160)).save(image_buffer, format="PNG")
    encoded = base64.b64encode(image_buffer.getvalue()).decode("ascii")
    captured = {}

    class FakeResponse:
        def raise_for_status(self):
            pass

        def json(self):
            return {"data": [{"b64_json": encoded, "mime_type": "image/png"}]}

    def fake_post(url, *, headers, json, timeout):
        captured.update({"url": url, "headers": headers, "json": json, "timeout": timeout})
        return FakeResponse()

    monkeypatch.setattr("app.main.httpx.post", fake_post)
    client = TestClient(app)
    project = client.post("/api/projects", json={"title": "Text to image"}).json()

    generated = client.post(
        f"/api/projects/{project['id']}/image-generation",
        json={
            "prompt": "A cinematic still life of a glass perfume bottle on dark stone.",
            "aspect_ratio": "1:1",
            "resolution": "2k",
            "quality": "medium",
            "remote_ai_consent": True,
        },
    )
    assert generated.status_code == 200, generated.text
    payload = generated.json()
    assert payload["provider_id"] == "xai-imagine-image"
    assert payload["output_asset_id"]
    assert captured["url"] == "https://api.x.ai/v1/images/generations"
    assert captured["headers"]["Authorization"] == "Bearer test-xai-key"
    assert captured["json"]["model"] == "grok-imagine-image-2.0"
    assert captured["json"]["response_format"] == "b64_json"

    saved_project = client.get(f"/api/projects/{project['id']}").json()
    asset = next(item for item in saved_project["assets"] if item["id"] == payload["output_asset_id"])
    assert asset["media_kind"] == "photo"
    assert asset["category"] == "media"
    fetched = client.get(f"/api/projects/{project['id']}/assets/{asset['id']}")
    assert fetched.status_code == 200
    with Image.open(BytesIO(fetched.content)) as saved:
        assert saved.size == (128, 96)


def test_text_to_image_requires_explicit_remote_consent(tmp_path, monkeypatch):
    monkeypatch.setenv("VILLIAN_HOME", str(tmp_path / "projects"))
    monkeypatch.setenv("XAI_API_KEY", "test-xai-key")
    client = TestClient(app)
    project = client.post("/api/projects", json={"title": "Consent required"}).json()
    response = client.post(
        f"/api/projects/{project['id']}/image-generation",
        json={"prompt": "A cinematic still life of a glass perfume bottle on dark stone."},
    )
    assert response.status_code == 400
    assert "consent" in response.json()["detail"].lower()


def test_text_to_image_requires_local_xai_key(tmp_path, monkeypatch):
    monkeypatch.setenv("VILLIAN_HOME", str(tmp_path / "projects"))
    monkeypatch.delenv("XAI_API_KEY", raising=False)
    client = TestClient(app)
    project = client.post("/api/projects", json={"title": "No API key"}).json()
    response = client.post(
        f"/api/projects/{project['id']}/image-generation",
        json={
            "prompt": "A cinematic still life of a glass perfume bottle on dark stone.",
            "remote_ai_consent": True,
        },
    )
    assert response.status_code == 503
    assert "XAI_API_KEY" in response.json()["detail"]
