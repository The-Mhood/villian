from contextlib import contextmanager

from fastapi.testclient import TestClient

from app.main import app
from app.video_generation import GenerationJobStatus, VideoGenerationCapabilities, VideoGenerationJob


class FakeVideoProvider:
    @property
    def capabilities(self):
        return VideoGenerationCapabilities(
            provider_id="xai-imagine",
            display_name="xAI Imagine Video",
            configured=True,
            supports_text_to_video=True,
            supports_image_to_video=True,
            supports_async_jobs=True,
        )

    def submit(self, request):
        assert request.prompt == "A product shot with a slow camera push-in."
        return VideoGenerationJob(
            provider_id="xai-imagine",
            status=GenerationJobStatus.QUEUED,
            job_id="test-job-001",
            message="queued",
            is_placeholder=False,
        )

    def poll(self, job_id):
        assert job_id == "test-job-001"
        return VideoGenerationJob(
            provider_id="xai-imagine",
            status=GenerationJobStatus.RUNNING,
            job_id=job_id,
            message="running",
            is_placeholder=False,
        )


def test_submit_and_poll_generation_job_is_project_scoped_and_persisted(tmp_path, monkeypatch):
    monkeypatch.setenv("VILLIAN_HOME", str(tmp_path / "projects"))
    monkeypatch.setattr("app.main.get_video_generation_provider", lambda: FakeVideoProvider())
    client = TestClient(app)
    project = client.post("/api/projects", json={"title": "Video generation"}).json()

    submitted = client.post(
        f"/api/projects/{project['id']}/video-generation/jobs",
        json={
            "remote_ai_consent": True,
            "prompt": "A product shot with a slow camera push-in.",
            "duration_seconds": 5,
            "aspect_ratio": "9:16",
            "resolution": "480p",
        },
    )
    assert submitted.status_code == 200, submitted.text
    assert submitted.json()["status"] == "queued"
    assert submitted.json()["is_placeholder"] is False

    polled = client.get(f"/api/projects/{project['id']}/video-generation/jobs/test-job-001")
    assert polled.status_code == 200, polled.text
    assert polled.json()["status"] == "running"

    history = (tmp_path / "projects" / project["id"] / "generation_jobs.json").read_text()
    assert "test-job-001" in history
    assert "A product shot with a slow camera push-in." in history

    listed = client.get(f"/api/projects/{project['id']}/video-generation/jobs")
    assert listed.status_code == 200
    assert listed.json()[0]["job_id"] == "test-job-001"
    assert listed.json()[0]["prompt"] == "A product shot with a slow camera push-in."


def test_completed_generation_downloads_into_project_as_local_asset(tmp_path, monkeypatch):
    monkeypatch.setenv("VILLIAN_HOME", str(tmp_path / "projects"))

    class CompletedProvider(FakeVideoProvider):
        def poll(self, job_id):
            return VideoGenerationJob(
                provider_id="xai-imagine",
                status=GenerationJobStatus.SUCCEEDED,
                job_id=job_id,
                output_url="https://vidgen.x.ai/generated.mp4",
                message="ready",
                is_placeholder=False,
            )

    class FakeDownloadResponse:
        def raise_for_status(self):
            pass

        def iter_bytes(self, chunk_size):
            assert chunk_size == 1024 * 1024
            yield b"fake-mp4-content"

    @contextmanager
    def fake_stream(method, url, **kwargs):
        assert method == "GET"
        assert url == "https://vidgen.x.ai/generated.mp4"
        yield FakeDownloadResponse()

    monkeypatch.setattr("app.main.get_video_generation_provider", lambda: CompletedProvider())
    monkeypatch.setattr("app.main.httpx.stream", fake_stream)
    client = TestClient(app)
    project = client.post("/api/projects", json={"title": "Generated asset"}).json()
    submitted = client.post(
        f"/api/projects/{project['id']}/video-generation/jobs",
        json={"remote_ai_consent": True, "prompt": "A product shot with a slow camera push-in.", "duration_seconds": 5},
    )
    assert submitted.status_code == 200

    completed = client.get(f"/api/projects/{project['id']}/video-generation/jobs/test-job-001")
    assert completed.status_code == 200, completed.text
    payload = completed.json()
    assert payload["status"] == "succeeded"
    assert payload["output_asset_id"]

    saved_project = client.get(f"/api/projects/{project['id']}").json()
    asset = next(item for item in saved_project["assets"] if item["id"] == payload["output_asset_id"])
    assert asset["media_kind"] == "video"
    assert asset["storage_path"].startswith("assets/originals/")
    fetched = client.get(f"/api/projects/{project['id']}/assets/{asset['id']}")
    assert fetched.status_code == 200
    assert fetched.content == b"fake-mp4-content"


def test_generation_submit_rejects_when_provider_is_not_configured(tmp_path, monkeypatch):
    monkeypatch.setenv("VILLIAN_HOME", str(tmp_path / "projects"))

    class UnconfiguredProvider(FakeVideoProvider):
        @property
        def capabilities(self):
            return VideoGenerationCapabilities(provider_id="placeholder", display_name="Offline placeholder", configured=False)

    monkeypatch.setattr("app.main.get_video_generation_provider", lambda: UnconfiguredProvider())
    client = TestClient(app)
    project = client.post("/api/projects", json={"title": "No provider"}).json()
    response = client.post(
        f"/api/projects/{project['id']}/video-generation/jobs",
        json={"remote_ai_consent": True, "prompt": "A product shot with a slow camera push-in.", "duration_seconds": 5},
    )
    assert response.status_code == 503
    assert "configured locally" in response.json()["detail"]

def test_image_to_video_resolves_local_photo_into_provider_input(tmp_path, monkeypatch):
    from io import BytesIO
    from PIL import Image

    monkeypatch.setenv("VILLIAN_HOME", str(tmp_path / "projects"))
    captured = {}

    class ImageInputProvider(FakeVideoProvider):
        def submit(self, request):
            captured["image_data_url"] = request.image_data_url
            return VideoGenerationJob(
                provider_id="xai-imagine",
                status=GenerationJobStatus.QUEUED,
                job_id="image-job-001",
                message="queued",
                is_placeholder=False,
            )

    monkeypatch.setattr("app.main.get_video_generation_provider", lambda: ImageInputProvider())
    client = TestClient(app)
    project = client.post("/api/projects", json={"title": "Image to video"}).json()
    image_buffer = BytesIO()
    Image.new("RGB", (320, 240), (80, 110, 140)).save(image_buffer, format="PNG")
    upload = client.post(
        f"/api/projects/{project['id']}/assets",
        data={"media_kind": "photo", "category": "media"},
        files={"file": ("starting-frame.png", image_buffer.getvalue(), "image/png")},
    )
    assert upload.status_code == 201
    image_asset_id = upload.json()["assets"][0]["id"]

    submitted = client.post(
        f"/api/projects/{project['id']}/video-generation/jobs",
        json={
            "remote_ai_consent": True,
            "prompt": "Animate the still with subtle movement.",
            "duration_seconds": 5,
            "reference_image_ids": [image_asset_id],
        },
    )
    assert submitted.status_code == 200, submitted.text
    assert captured["image_data_url"].startswith("data:image/jpeg;base64,")

def test_video_generation_requires_explicit_remote_consent(tmp_path, monkeypatch):
    monkeypatch.setenv("VILLIAN_HOME", str(tmp_path / "projects"))
    monkeypatch.setattr("app.main.get_video_generation_provider", lambda: FakeVideoProvider())
    client = TestClient(app)
    project = client.post("/api/projects", json={"title": "Consent required"}).json()
    response = client.post(
        f"/api/projects/{project['id']}/video-generation/jobs",
        json={"prompt": "A product shot with a slow camera push-in.", "duration_seconds": 5},
    )
    assert response.status_code == 400
    assert "consent" in response.json()["detail"].lower()
