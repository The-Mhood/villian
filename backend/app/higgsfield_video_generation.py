"""Higgsfield asynchronous video-generation adapter.

Credentials are loaded from the local backend environment only. This adapter uses
Higgsfield's documented REST request lifecycle and keeps temporary output URLs out
of persisted job records.
"""
from __future__ import annotations

import base64
import os
import re

import httpx

from app.video_generation import (
    GenerationJobStatus,
    VideoGenerationCapabilities,
    VideoGenerationJob,
    VideoGenerationRequest,
)


_HIGGSFIELD_API = "https://api.higgsfield.ai"
_TERMINAL = {"completed", "failed", "nsfw", "canceled"}
_REQUEST_ID_PATTERN = re.compile(r"^[A-Za-z0-9-]{1,128}$")


class HiggsfieldVideoProvider:
    """Seedance 2.5 adapter, with text-to-video and image-to-video modes."""

    def __init__(self, api_key: str | None = None, base_url: str | None = None):
        key = api_key if api_key is not None else os.getenv("HF_API_KEY", "")
        if not key.strip():
            key_id = os.getenv("HF_API_KEY_ID", "").strip()
            key_secret = os.getenv("HF_API_KEY_SECRET", "").strip()
            key = f"{key_id}:{key_secret}" if key_id and key_secret else ""
        self.api_key = key.strip()
        self.base_url = (base_url or os.getenv("VILLIAN_HIGGSFIELD_BASE_URL", _HIGGSFIELD_API)).rstrip("/")
        self.model_path = os.getenv("VILLIAN_HIGGSFIELD_VIDEO_MODEL", "bytedance/seedance-2.5").strip().strip("/")

    def _headers(self) -> dict[str, str]:
        if not self.api_key:
            raise RuntimeError("Higgsfield video generation requires HF_API_KEY configured locally")
        return {"Authorization": f"Key {self.api_key}", "Content-Type": "application/json"}

    @property
    def capabilities(self) -> VideoGenerationCapabilities:
        configured = bool(self.api_key)
        return VideoGenerationCapabilities(
            provider_id="higgsfield",
            display_name="Higgsfield Video",
            configured=configured,
            supports_text_to_video=configured,
            supports_image_to_video=configured,
            supports_video_to_video=False,
            supports_reference_guidance=False,
            supports_character_consistency=False,
            supports_camera_controls=False,
            supports_audio_generation=configured,
            supports_async_jobs=configured,
            notes=[
                "Seedance 2.5 text-to-video and single-image-to-video are supported.",
                "Higgsfield jobs are asynchronous; completed media is downloaded into the local project.",
                "This adapter does not yet expose video-to-video, multi-reference, or camera-control workflows.",
            ],
        )

    def _upload_image(self, data_url: str) -> str:
        if not data_url.startswith("data:image/") or "," not in data_url:
            raise ValueError("Higgsfield image-to-video requires a valid local image data URL")
        header, encoded = data_url.split(",", 1)
        mime = header[5:].split(";", 1)[0].lower()
        if mime not in {"image/jpeg", "image/png", "image/webp"} or "base64" not in header:
            raise ValueError("Higgsfield reference image must be a base64 JPEG, PNG, or WebP")
        try:
            image_bytes = base64.b64decode(encoded, validate=True)
        except (ValueError, base64.binascii.Error) as exc:
            raise ValueError("Higgsfield reference image data is malformed") from exc
        if not image_bytes or len(image_bytes) > 30 * 1024 * 1024:
            raise ValueError("Higgsfield reference image must be between 1 byte and 30 MB")

        upload_response = httpx.post(
            f"{self.base_url}/files/generate-upload-url",
            headers=self._headers(),
            json={"content_type": mime},
            timeout=30,
        )
        upload_response.raise_for_status()
        upload = upload_response.json()
        upload_url, public_url = upload.get("upload_url"), upload.get("public_url")
        upload_headers = upload.get("upload_headers") or {}
        if not isinstance(upload_url, str) or not isinstance(public_url, str) or not isinstance(upload_headers, dict):
            raise RuntimeError("Higgsfield upload URL response is missing required fields")
        if not upload_url.startswith("https://") or not public_url.startswith("https://"):
            raise RuntimeError("Higgsfield returned an invalid secure upload/public URL")
        # Signed storage upload: provider-supplied headers only; never forward API credentials.
        put_response = httpx.put(upload_url, headers=upload_headers, content=image_bytes, timeout=120)
        put_response.raise_for_status()
        return public_url

    def submit(self, request: VideoGenerationRequest) -> VideoGenerationJob:
        prompt = request.prompt.strip()
        if not prompt:
            raise ValueError("Video generation prompt cannot be empty")
        duration = max(4, min(30, round(request.duration_seconds)))
        if request.resolution not in {"480p", "720p", "1080p"}:
            raise ValueError("Higgsfield Seedance resolution must be 480p, 720p, or 1080p")
        body: dict[str, object] = {
            "prompt": prompt,
            "duration": duration,
            "resolution": request.resolution,
            "aspect_ratio": request.aspect_ratio,
            "output_format": "mp4",
            "generate_audio": request.generate_audio,
        }
        if request.negative_prompt:
            body["prompt"] = prompt + "\nAvoid: " + request.negative_prompt.strip()
        if request.continuity_context:
            body["prompt"] = str(body["prompt"]) + "\nContinuity constraints: " + request.continuity_context.strip()

        if request.image_data_url:
            body["image_url"] = self._upload_image(request.image_data_url)
            endpoint = f"{self.model_path}/image-to-video"
        else:
            endpoint = f"{self.model_path}/text-to-video"

        response = httpx.post(f"{self.base_url}/{endpoint}", headers=self._headers(), json=body, timeout=60)
        response.raise_for_status()
        data = response.json()
        request_id = data.get("request_id")
        status = str(data.get("status", "queued")).lower()
        if not isinstance(request_id, str) or not _REQUEST_ID_PATTERN.fullmatch(request_id):
            raise RuntimeError("Higgsfield generation response did not include a valid request_id")
        if status in _TERMINAL:
            raise RuntimeError(f"Higgsfield returned terminal status '{status}' before job was accepted")
        return VideoGenerationJob(
            provider_id="higgsfield",
            status=GenerationJobStatus.QUEUED,
            job_id=request_id,
            message="Video generation was submitted to Higgsfield and is queued.",
            is_placeholder=False,
        )

    def poll(self, job_id: str) -> VideoGenerationJob:
        if not _REQUEST_ID_PATTERN.fullmatch(job_id or ""):
            raise ValueError("Invalid Higgsfield request id")
        response = httpx.get(f"{self.base_url}/requests/{job_id}/status", headers=self._headers(), timeout=30)
        response.raise_for_status()
        data = response.json()
        status = str(data.get("status", "")).lower()
        if status in {"queued", "in_progress"}:
            return VideoGenerationJob(
                provider_id="higgsfield", status=GenerationJobStatus.RUNNING, job_id=job_id,
                message="Higgsfield is generating the video.", is_placeholder=False,
            )
        if status == "completed":
            video = data.get("video") or {}
            output_url = video.get("url") if isinstance(video, dict) else None
            if not isinstance(output_url, str) or not output_url.startswith("https://"):
                raise RuntimeError("Higgsfield completed generation but returned no secure video URL")
            return VideoGenerationJob(
                provider_id="higgsfield", status=GenerationJobStatus.SUCCEEDED, job_id=job_id,
                output_url=output_url, message="Higgsfield generated video is ready to download.", is_placeholder=False,
            )
        if status in {"failed", "nsfw", "canceled"}:
            error = data.get("error") or {}
            detail = error.get("message") if isinstance(error, dict) else None
            return VideoGenerationJob(
                provider_id="higgsfield", status=GenerationJobStatus.FAILED, job_id=job_id,
                message=str(detail or f"Higgsfield generation ended with status '{status}'."),
                is_placeholder=False,
            )
        raise RuntimeError(f"Higgsfield returned an unrecognized generation status: {status or 'missing'}")


def get_higgsfield_video_provider() -> HiggsfieldVideoProvider:
    return HiggsfieldVideoProvider()
