from __future__ import annotations

import base64

import httpx
import pytest

from app.video_generation import GenerationJobStatus, VideoGenerationRequest
from app.higgsfield_video_generation import HiggsfieldVideoProvider


def _response(payload, status_code=200):
    return httpx.Response(status_code, json=payload, request=httpx.Request("GET", "https://api.higgsfield.ai"))


def test_higgsfield_text_to_video_submission_uses_key_auth_and_documented_route(monkeypatch):
    monkeypatch.setenv("HF_API_KEY", "key-id:key-secret")
    captured = {}

    def fake_post(url, **kwargs):
        captured.update(url=url, headers=kwargs["headers"], body=kwargs["json"])
        return _response({"request_id": "request-001", "status": "queued"})

    monkeypatch.setattr("app.higgsfield_video_generation.httpx.post", fake_post)
    job = HiggsfieldVideoProvider().submit(VideoGenerationRequest(prompt="A cinematic product shot.", duration_seconds=5))

    assert captured["url"] == "https://api.higgsfield.ai/bytedance/seedance-2.5/text-to-video"
    assert captured["headers"]["Authorization"] == "Key key-id:key-secret"
    assert captured["body"]["duration"] == 5
    assert job.provider_id == "higgsfield"
    assert job.status == GenerationJobStatus.QUEUED
    assert job.job_id == "request-001"
    assert job.is_placeholder is False


def test_higgsfield_image_to_video_upload_omits_api_auth_from_signed_put(monkeypatch):
    monkeypatch.setenv("HF_API_KEY", "key-id:key-secret")
    calls = []
    encoded = base64.b64encode(b"synthetic-image").decode()

    def fake_post(url, **kwargs):
        calls.append(("post", url, kwargs.get("headers"), kwargs.get("json")))
        if url.endswith("/files/generate-upload-url"):
            return _response({
                "upload_url": "https://storage.example/upload-token",
                "upload_headers": {"Content-Type": "image/jpeg", "x-upload-token": "signed"},
                "public_url": "https://cdn.example/reference.jpg",
            })
        return _response({"request_id": "image-job-001", "status": "queued"})

    def fake_put(url, **kwargs):
        calls.append(("put", url, kwargs["headers"], kwargs["content"]))
        return _response({})

    monkeypatch.setattr("app.higgsfield_video_generation.httpx.post", fake_post)
    monkeypatch.setattr("app.higgsfield_video_generation.httpx.put", fake_put)
    request = VideoGenerationRequest(
        prompt="Animate the uploaded reference image.", duration_seconds=5,
        image_data_url=f"data:image/jpeg;base64,{encoded}",
    )
    job = HiggsfieldVideoProvider().submit(request)

    assert calls[0][1].endswith("/files/generate-upload-url")
    assert calls[1][0] == "put"
    assert "Authorization" not in calls[1][2]
    assert calls[2][1].endswith("/image-to-video")
    assert calls[2][3]["image_url"] == "https://cdn.example/reference.jpg"
    assert job.job_id == "image-job-001"


@pytest.mark.parametrize(
    ("status", "expected"),
    [
        ("queued", GenerationJobStatus.RUNNING),
        ("in_progress", GenerationJobStatus.RUNNING),
        ("failed", GenerationJobStatus.FAILED),
        ("nsfw", GenerationJobStatus.FAILED),
        ("canceled", GenerationJobStatus.FAILED),
    ],
)
def test_higgsfield_poll_maps_documented_statuses(monkeypatch, status, expected):
    monkeypatch.setenv("HF_API_KEY", "key-id:key-secret")
    monkeypatch.setattr(
        "app.higgsfield_video_generation.httpx.get",
        lambda url, **kwargs: _response({"request_id": "job-1", "status": status}),
    )
    assert HiggsfieldVideoProvider().poll("job-1").status == expected


def test_higgsfield_completed_poll_returns_video_url(monkeypatch):
    monkeypatch.setenv("HF_API_KEY", "key-id:key-secret")
    monkeypatch.setattr(
        "app.higgsfield_video_generation.httpx.get",
        lambda url, **kwargs: _response({"request_id": "job-1", "status": "completed", "video": {"url": "https://cdn.example/video.mp4"}}),
    )
    job = HiggsfieldVideoProvider().poll("job-1")
    assert job.status == GenerationJobStatus.SUCCEEDED
    assert job.output_url == "https://cdn.example/video.mp4"
