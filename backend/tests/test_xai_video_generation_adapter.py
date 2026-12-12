import pytest

from app.video_generation import (
    GenerationJobStatus,
    VideoGenerationRequest,
    XaiImagineVideoProvider,
)


class FakeResponse:
    def __init__(self, payload, status_code=200):
        self.payload = payload
        self.status_code = status_code

    def json(self):
        return self.payload

    def raise_for_status(self):
        if self.status_code >= 400:
            import httpx
            request = httpx.Request("POST", "https://api.x.ai/v1/videos/generations")
            response = httpx.Response(self.status_code, request=request)
            raise httpx.HTTPStatusError("provider error", request=request, response=response)


def request(**overrides):
    values = {
        "prompt": "A cinematic retro-futurist city, slow camera push, atmospheric lighting.",
        "duration_seconds": 5,
        "aspect_ratio": "9:16",
        "resolution": "720p",
        "generate_audio": False,
        "remote_ai_consent": True,
    }
    values.update(overrides)
    return VideoGenerationRequest(**values)


def test_xai_capabilities_are_truthful_when_key_is_missing():
    provider = XaiImagineVideoProvider(api_key="")

    assert provider.capabilities.configured is False
    assert provider.capabilities.supports_text_to_video is False
    assert provider.capabilities.supports_image_to_video is False
    assert provider.capabilities.supports_video_to_video is False


def test_xai_submit_requires_credentials():
    provider = XaiImagineVideoProvider(api_key="")

    with pytest.raises(RuntimeError, match="XAI_API_KEY"):
        provider.submit(request())


def test_xai_submit_sends_expected_text_to_video_payload(monkeypatch):
    monkeypatch.setenv("VILLIAN_XAI_VIDEO_MODEL", "test-video-model")
    captured = {}

    def fake_post(url, **kwargs):
        captured.update(url=url, **kwargs)
        return FakeResponse({"request_id": "job-123"})

    monkeypatch.setattr("app.video_generation.httpx.post", fake_post)
    provider = XaiImagineVideoProvider(api_key="secret-test-key")
    result = provider.submit(request(
        continuity_context="Keep the same blue jacket and dusk color palette.",
        negative_prompt="No text overlays or flicker.",
    ))

    assert result.status == GenerationJobStatus.QUEUED
    assert result.job_id == "job-123"
    assert result.is_placeholder is False
    assert captured["url"] == "https://api.x.ai/v1/videos/generations"
    assert captured["headers"]["Authorization"] == "Bearer secret-test-key"
    body = captured["json"]
    assert body["model"] == "test-video-model"
    assert body["duration"] == 5
    assert body["aspect_ratio"] == "9:16"
    assert body["resolution"] == "720p"
    assert body["generate_audio"] is False
    assert "Continuity constraints:" in body["prompt"]
    assert "Avoid:" in body["prompt"]


def test_xai_submit_supports_image_to_video_payload(monkeypatch):
    captured = {}

    def fake_post(url, **kwargs):
        captured.update(kwargs)
        return FakeResponse({"request_id": "img-job"})

    monkeypatch.setattr("app.video_generation.httpx.post", fake_post)
    provider = XaiImagineVideoProvider(api_key="test-key")
    image_url = "data:image/jpeg;base64,ZmFrZQ=="

    result = provider.submit(request(image_data_url=image_url))

    assert result.job_id == "img-job"
    assert captured["json"]["image"] == {"url": image_url}


def test_xai_submit_rejects_non_data_image_url(monkeypatch):
    monkeypatch.setattr("app.video_generation.httpx.post", lambda *args, **kwargs: pytest.fail("HTTP should not be called"))
    provider = XaiImagineVideoProvider(api_key="test-key")

    with pytest.raises(ValueError, match="local image data URL"):
        provider.submit(request(image_data_url="https://example.com/image.jpg"))


@pytest.mark.parametrize("payload", [{}, {"request_id": None}, {"request_id": ""}, {"request_id": 123}])
def test_xai_submit_rejects_missing_or_invalid_request_id(monkeypatch, payload):
    monkeypatch.setattr("app.video_generation.httpx.post", lambda *args, **kwargs: FakeResponse(payload))
    provider = XaiImagineVideoProvider(api_key="test-key")

    with pytest.raises(RuntimeError, match="request_id"):
        provider.submit(request())


@pytest.mark.parametrize(
    ("payload", "expected_status"),
    [
        ({"status": "pending"}, GenerationJobStatus.RUNNING),
        ({"status": "queued"}, GenerationJobStatus.RUNNING),
        ({"status": "done", "video": {"url": "https://temporary.example/video.mp4"}}, GenerationJobStatus.SUCCEEDED),
        ({"status": "done", "video": {"url": "https://temporary.example/video.mp4", "respect_moderation": False}}, GenerationJobStatus.FAILED),
        ({"status": "failed", "error": {"message": "provider rejected job"}}, GenerationJobStatus.FAILED),
        ({"status": "expired"}, GenerationJobStatus.FAILED),
    ],
)
def test_xai_poll_maps_provider_statuses(monkeypatch, payload, expected_status):
    captured = {}

    def fake_get(url, **kwargs):
        captured.update(url=url, **kwargs)
        return FakeResponse(payload)

    monkeypatch.setattr("app.video_generation.httpx.get", fake_get)
    provider = XaiImagineVideoProvider(api_key="test-key")

    result = provider.poll("job-abc")

    assert result.status == expected_status
    assert result.job_id == "job-abc"
    assert result.is_placeholder is False
    assert captured["url"] == "https://api.x.ai/v1/videos/job-abc"


@pytest.mark.parametrize("job_id", ["", "../escape", "folder/job", "folder\\job"])
def test_xai_poll_rejects_unsafe_job_ids(job_id):
    provider = XaiImagineVideoProvider(api_key="test-key")

    with pytest.raises(ValueError, match="Invalid video generation job id"):
        provider.poll(job_id)


def test_xai_poll_rejects_done_response_without_video_url(monkeypatch):
    monkeypatch.setattr("app.video_generation.httpx.get", lambda *args, **kwargs: FakeResponse({"status": "done", "video": {}}))
    provider = XaiImagineVideoProvider(api_key="test-key")

    with pytest.raises(RuntimeError, match="no video URL"):
        provider.poll("job-abc")


def test_xai_poll_rejects_unknown_provider_status(monkeypatch):
    monkeypatch.setattr("app.video_generation.httpx.get", lambda *args, **kwargs: FakeResponse({"status": "unexpected"}))
    provider = XaiImagineVideoProvider(api_key="test-key")

    with pytest.raises(RuntimeError, match="unrecognized generation status"):
        provider.poll("job-abc")


def test_xai_submit_requires_explicit_remote_consent():
    provider = XaiImagineVideoProvider(api_key="test-key")

    with pytest.raises(ValueError, match="consent"):
        provider.submit(request(remote_ai_consent=False))


def test_xai_submit_rejects_duration_above_provider_limit(monkeypatch):
    monkeypatch.setattr("app.video_generation.httpx.post", lambda *args, **kwargs: pytest.fail("HTTP should not be called"))
    provider = XaiImagineVideoProvider(api_key="test-key")

    with pytest.raises(ValueError, match="maximum duration of 15 seconds"):
        provider.submit(request(duration_seconds=16))
