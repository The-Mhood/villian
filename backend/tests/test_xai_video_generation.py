from app.video_generation import GenerationJobStatus, VideoGenerationRequest, XaiImagineVideoProvider


class FakeResponse:
    def __init__(self, payload):
        self.payload = payload

    def raise_for_status(self):
        pass

    def json(self):
        return self.payload


def test_xai_video_submit_builds_supported_request_and_returns_remote_job(monkeypatch):
    captured = {}
    monkeypatch.setenv("XAI_API_KEY", "test-xai-key")
    monkeypatch.setenv("VILLIAN_XAI_VIDEO_MODEL", "grok-imagine-video-1.5-lite")

    def fake_post(url, *, headers, json, timeout):
        captured.update({"url": url, "headers": headers, "json": json, "timeout": timeout})
        return FakeResponse({"request_id": "xai-job-123"})

    monkeypatch.setattr("httpx.post", fake_post)
    provider = XaiImagineVideoProvider()
    request = VideoGenerationRequest(
        prompt="A realistic portrait shot with a slow push-in.",
        duration_seconds=5.2,
        aspect_ratio="9:16",
        resolution="480p",
        generate_audio=True,
        remote_ai_consent=True,
        image_data_url="data:image/jpeg;base64,ZmFrZQ==",
    )

    job = provider.submit(request)

    assert job.job_id == "xai-job-123"
    assert job.status == GenerationJobStatus.QUEUED
    assert job.is_placeholder is False
    assert captured["url"] == "https://api.x.ai/v1/videos/generations"
    assert captured["headers"]["Authorization"] == "Bearer test-xai-key"
    assert captured["json"]["model"] == "grok-imagine-video-1.5-lite"
    assert captured["json"]["duration"] == 5
    assert captured["json"]["aspect_ratio"] == "9:16"
    assert captured["json"]["resolution"] == "480p"
    assert captured["json"]["generate_audio"] is True
    assert captured["json"]["image"]["url"] == "data:image/jpeg;base64,ZmFrZQ=="


def test_xai_video_poll_maps_running_and_done_statuses(monkeypatch):
    monkeypatch.setenv("XAI_API_KEY", "test-xai-key")
    provider = XaiImagineVideoProvider()
    payloads = iter([
        {"status": "pending"},
        {"status": "done", "video": {"url": "https://vidgen.x.ai/generated.mp4", "respect_moderation": True}},
    ])

    def fake_get(url, *, headers, timeout):
        assert url == "https://api.x.ai/v1/videos/xai-job-123"
        return FakeResponse(next(payloads))

    monkeypatch.setattr("httpx.get", fake_get)
    running = provider.poll("xai-job-123")
    completed = provider.poll("xai-job-123")

    assert running.status == GenerationJobStatus.RUNNING
    assert completed.status == GenerationJobStatus.SUCCEEDED
    assert completed.output_url == "https://vidgen.x.ai/generated.mp4"
    assert completed.is_placeholder is False


def test_xai_video_provider_is_not_configured_without_local_key(monkeypatch):
    monkeypatch.delenv("XAI_API_KEY", raising=False)
    provider = XaiImagineVideoProvider()
    assert provider.capabilities.configured is False
    assert provider.capabilities.supports_text_to_video is False
