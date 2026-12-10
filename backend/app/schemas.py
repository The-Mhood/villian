from __future__ import annotations
from enum import StrEnum
from typing import Literal
from pydantic import BaseModel, Field, HttpUrl

class MediaKind(StrEnum):
    VIDEO = "video"
    PHOTO = "photo"

class Confidence(StrEnum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"

class VideoBlueprint(BaseModel):
    kind: Literal[MediaKind.VIDEO] = MediaKind.VIDEO
    aspect_ratio: str | None = None
    source_frame_rate_fps: float | None = Field(default=None, gt=0)
    target_duration_seconds: float | None = Field(default=None, gt=0)
    pacing_bpm: float | None = Field(default=None, gt=0)
    cut_density: float | None = Field(default=None, ge=0, le=1)
    framing: str | None = None
    lens_look: str | None = None
    zoom: float | None = Field(default=None, gt=0)
    focus_style: str | None = None
    depth_of_field: str | None = None
    lighting: str | None = None
    exposure: float | None = None
    color_grade: str | None = None
    sharpness: float | None = None
    captions_style: str | None = None
    transition_style: str | None = None
    audio_profile: str | None = None
    confidence: Confidence = Confidence.LOW
    limitations: list[str] = Field(default_factory=list)

class PhotoBlueprint(BaseModel):
    kind: Literal[MediaKind.PHOTO] = MediaKind.PHOTO
    composition: str | None = None
    crop: str | None = None
    perspective: str | None = None
    lens_look: str | None = None
    focal_length_mm: float | None = Field(default=None, gt=0)
    exposure_time_seconds: float | None = Field(default=None, gt=0)
    focal_length_equivalent_mm: float | None = Field(default=None, gt=0)
    zoom: float | None = Field(default=None, gt=0)
    focus_point: str | None = None
    depth_of_field: str | None = None
    background_blur: float | None = Field(default=None, ge=0, le=1)
    subject_separation: float | None = Field(default=None, ge=0, le=1)
    lighting: str | None = None
    exposure: float | None = None
    white_balance: str | None = None
    color_grade: str | None = None
    contrast: float | None = None
    saturation: float | None = None
    sharpness: float | None = None
    texture: str | None = None
    confidence: Confidence = Confidence.LOW
    limitations: list[str] = Field(default_factory=list)

class ReferenceCreate(BaseModel):
    media_kind: MediaKind
    url: HttpUrl | None = None
    imported_path: str | None = None

class BlueprintResponse(BaseModel):
    status: Literal["pending", "ready", "unsupported", "failed"]
    media_kind: MediaKind
    blueprint: VideoBlueprint | PhotoBlueprint | None = None
    provider: Literal["local-measurements", "openai-vision"] = "local-measurements"
    message: str


class AnalyzeReferenceRequest(BaseModel):
    remote_ai_consent: bool = False
