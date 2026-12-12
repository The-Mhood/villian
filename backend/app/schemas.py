from __future__ import annotations
from enum import StrEnum
from typing import Literal
from pydantic import BaseModel, Field, HttpUrl, model_validator

class MediaKind(StrEnum):
    VIDEO = "video"
    PHOTO = "photo"

class Confidence(StrEnum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"

class SourceReferenceCompatibility(BaseModel):
    compatibility: Literal["compatible", "adapt", "fundamental_mismatch", "uncertain"]
    confidence: Confidence = Confidence.LOW
    creative_objective_match: bool | None = None
    scene_setting_is_essential: bool = False
    scene_setting_match: bool | None = None
    content_beat_coverage: float | None = Field(default=None, ge=0, le=1)
    essential_action_match: bool | None = None
    missing_essential_elements: list[str] = Field(default_factory=list)
    adaptation_recommendations: list[str] = Field(default_factory=list)
    soft_stop_reason: str | None = None
    summary: str


class VideoReferenceShot(BaseModel):
    shot_index: int = Field(ge=1)
    sample_time_seconds: float = Field(ge=0)
    shot_scale: str | None = None
    camera_angle: str | None = None
    camera_movement: str | None = None
    subject_action: str | None = None
    scene_setting: str | None = None
    lighting_character: str | None = None
    composition_notes: str | None = None
    continuity_notes: str | None = None
    confidence: Confidence = Confidence.LOW


class VideoBlueprint(BaseModel):
    kind: Literal[MediaKind.VIDEO] = MediaKind.VIDEO
    aspect_ratio: str | None = None
    source_frame_rate_fps: float | None = Field(default=None, gt=0)
    target_duration_seconds: float | None = Field(default=None, gt=0)
    pacing_bpm: float | None = Field(default=None, gt=0)
    cut_density: float | None = Field(default=None, ge=0, le=1)
    cut_timestamps_seconds: list[float] = Field(default_factory=list)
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
    creative_objective: str | None = None
    scene_setting: str | None = None
    content_beats: list[str] = Field(default_factory=list)
    subject_actions: list[str] = Field(default_factory=list)
    camera_angles: list[str] = Field(default_factory=list)
    camera_movements: list[str] = Field(default_factory=list)
    visual_realism_notes: list[str] = Field(default_factory=list)
    shot_sequence: list[VideoReferenceShot] = Field(default_factory=list)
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
    measured_contrast: float | None = Field(default=None, ge=0, le=1)
    measured_saturation: float | None = Field(default=None, ge=0, le=1)
    measured_sharpness: float | None = Field(default=None, ge=0, le=1)
    mean_luminance: float | None = Field(default=None, ge=0, le=1)
    texture: str | None = None
    confidence: Confidence = Confidence.LOW
    limitations: list[str] = Field(default_factory=list)

class ReferenceCreate(BaseModel):
    media_kind: MediaKind
    url: HttpUrl | None = None
    imported_path: str | None = None

class ReferenceRequirement(BaseModel):
    key: str
    tier: Literal["recommended", "helpful", "essential"]
    title: str
    expectation: str
    rationale: str
    source_status: str = "unknown"
    villian_can: list[str] = Field(default_factory=list)
    user_may_need: list[str] = Field(default_factory=list)
    confidence: Confidence = Confidence.LOW
    source_observation: str | None = None


class CompatibilityLimitation(BaseModel):
    key: str
    severity: str
    title: str
    detail: str
    remedy: str


class CompatibilityUnknownDimension(BaseModel):
    key: str
    status: str
    detail: str


class VideoCompatibilityPreflight(BaseModel):
    decision: str
    confidence: Confidence = Confidence.LOW
    assist_first: bool = True
    limitations: list[CompatibilityLimitation] = Field(default_factory=list)
    adaptation_actions: list[str] = Field(default_factory=list)
    unknown_dimensions: list[CompatibilityUnknownDimension] = Field(default_factory=list)
    semantic_review: SourceReferenceCompatibility | None = None
    notice: str


class ReferenceRequirementsResponse(BaseModel):
    status: Literal["guidance"]
    title: str
    decision: Literal["not_evaluated"] = "not_evaluated"
    assist_first: bool = True
    requirements: list[ReferenceRequirement]
    preflight: VideoCompatibilityPreflight | None = None
    notice: str


class BlueprintResponse(BaseModel):
    status: Literal["pending", "ready", "unsupported", "failed"]
    media_kind: MediaKind
    blueprint: VideoBlueprint | PhotoBlueprint | None = None
    provider: Literal["local-measurements", "openai-vision", "xai-vision"] = "local-measurements"
    message: str


class GenerateImageRequest(BaseModel):
    prompt: str = Field(min_length=20, max_length=12000)
    aspect_ratio: Literal["9:16", "16:9", "1:1", "4:3", "3:4", "3:2", "2:3"] = "1:1"
    resolution: Literal["1k", "2k"] = "2k"
    quality: Literal["low", "medium", "auto"] = "medium"
    remote_ai_consent: bool = False


class AnalyzeReferenceRequest(BaseModel):
    remote_ai_consent: bool = False




class PlannedVideoOperation(BaseModel):
    model_config = {"extra": "forbid"}
    operation: Literal["trim", "crop", "resize", "exposure", "contrast", "saturation", "sharpness", "set_fps", "audio_volume", "audio_fade"]
    start_seconds: float | None = Field(default=None, ge=0)
    end_seconds: float | None = Field(default=None, gt=0)
    left: float | None = Field(default=None, ge=0, le=1)
    top: float | None = Field(default=None, ge=0, le=1)
    right: float | None = Field(default=None, ge=0, le=1)
    bottom: float | None = Field(default=None, ge=0, le=1)
    width: int | None = Field(default=None, ge=2, le=8192)
    height: int | None = Field(default=None, ge=2, le=8192)
    stops: float | None = Field(default=None, ge=-1, le=1)
    factor: float | None = Field(default=None, ge=0.5, le=1.6)
    fps: float | None = Field(default=None, ge=15, le=60)
    volume_factor: float | None = Field(default=None, ge=0, le=2)
    fade_in_seconds: float | None = Field(default=None, ge=0, le=5)
    fade_out_seconds: float | None = Field(default=None, ge=0, le=5)
    rationale: str = Field(min_length=1, max_length=500)
    confidence: Confidence = Confidence.MEDIUM

    @model_validator(mode="after")
    def require_video_operation_parameters(self) -> "PlannedVideoOperation":
        field_map = {
            "trim": {"start_seconds", "end_seconds"},
            "crop": {"left", "top", "right", "bottom"},
            "resize": {"width", "height"},
            "exposure": {"stops"},
            "contrast": {"factor"},
            "saturation": {"factor"},
            "sharpness": {"factor"},
            "set_fps": {"fps"},
            "audio_volume": {"volume_factor"},
            "audio_fade": {"fade_in_seconds", "fade_out_seconds"},
        }
        parameter_fields = set().union(*field_map.values())
        provided = {name for name in parameter_fields if getattr(self, name) is not None}
        expected = field_map[self.operation]
        if self.operation == "audio_fade":
            if not provided <= expected or not ((self.fade_in_seconds or 0) > 0 or (self.fade_out_seconds or 0) > 0):
                raise ValueError("Audio fade requires only fade-in/fade-out fields and at least one positive duration")
        elif provided != expected:
            raise ValueError(f"{self.operation} operation must provide only {sorted(expected)}")
        if self.operation == "trim" and self.end_seconds <= self.start_seconds:
            raise ValueError("Trim end must be after trim start")
        if self.operation == "resize" and (self.width % 2 != 0 or self.height % 2 != 0):
            raise ValueError("Resize dimensions must be even for standard H.264 output")
        if self.operation == "crop" and not (self.left < self.right and self.top < self.bottom):
            raise ValueError("Crop bounds must be normalized and ordered")
        if self.operation == "crop" and (self.right - self.left) * (self.bottom - self.top) < 0.1:
            raise ValueError("Crop may not remove more than 90% of the source area")
        return self

    @property
    def parameters(self) -> dict[str, float]:
        field_map = {
            "trim": ("start_seconds", "end_seconds"),
            "crop": ("left", "top", "right", "bottom"),
            "resize": ("width", "height"),
            "exposure": ("stops",),
            "contrast": ("factor",),
            "saturation": ("factor",),
            "sharpness": ("factor",),
            "set_fps": ("fps",),
            "audio_volume": ("volume_factor",),
            "audio_fade": tuple(name for name in ("fade_in_seconds", "fade_out_seconds") if getattr(self, name) is not None),
        }
        return {name: float(getattr(self, name)) for name in field_map[self.operation]}


class PlannedReferenceShotCoverage(BaseModel):
    """A planner's explicit coverage judgment for one observed reference shot."""

    model_config = {"extra": "forbid"}
    reference_shot_index: int = Field(ge=1)
    reference_time_seconds: float = Field(ge=0)
    coverage: Literal["source_match_possible", "adaptation_needed", "generation_needed", "uncertain"]
    suggested_source_time_seconds: float | None = Field(default=None, ge=0)
    generation_prompt: str | None = Field(default=None, min_length=40, max_length=4000)
    rationale: str = Field(min_length=1, max_length=500)


class VideoEditPlan(BaseModel):
    model_config = {"extra": "forbid"}
    summary: str = Field(min_length=1, max_length=1000)
    operations: list[PlannedVideoOperation] = Field(max_length=12)
    shot_coverage: list[PlannedReferenceShotCoverage] = Field(default_factory=list, max_length=100)
    confidence: Confidence = Confidence.MEDIUM
    limitations: list[str] = Field(default_factory=list, max_length=20)
    provider: Literal["local-planner", "openai-agent"] = "local-planner"

    @model_validator(mode="after")
    def bound_video_timeline_operations(self) -> "VideoEditPlan":
        trims = [item for item in self.operations if item.operation == "trim"]
        if len(trims) > 1:
            raise ValueError("A video edit plan may include at most one trim operation")
        if trims:
            trim_index = next(index for index, item in enumerate(self.operations) if item.operation == "trim")
            if trim_index != 0:
                raise ValueError("Trim must be the first video operation so timeline effects use the trimmed duration")
            effective_duration = trims[0].end_seconds - trims[0].start_seconds
            for operation in self.operations:
                if operation.operation == "audio_fade" and any(value is not None and value > effective_duration for value in (operation.fade_in_seconds, operation.fade_out_seconds)):
                    raise ValueError("Audio fade duration cannot exceed the planned trimmed video duration")
        indices = [shot.reference_shot_index for shot in self.shot_coverage]
        if len(indices) != len(set(indices)):
            raise ValueError("Reference shot coverage indices must be unique")
        if indices != sorted(indices):
            raise ValueError("Reference shot coverage must preserve reference sequence order")
        if self.provider == "openai-agent":
            missing_generation_prompts = [shot.reference_shot_index for shot in self.shot_coverage if shot.coverage == "generation_needed" and not (shot.generation_prompt and shot.generation_prompt.strip())]
            if missing_generation_prompts:
                raise ValueError(f"AI-planned generation-needed shots require generation prompts: {missing_generation_prompts}")
        return self


class VideoQualityReview(BaseModel):
    model_config = {"extra": "forbid"}
    passed: bool
    visual_consistency_score: float = Field(ge=0, le=1)
    plan_adherence_score: float = Field(ge=0, le=1)
    motion_consistency: bool | None = None
    audio_stream_retained: bool | None = None
    artifact_flags: list[str] = Field(default_factory=list, max_length=20)
    summary: str = Field(min_length=1, max_length=1000)
    revision_instructions: str | None = Field(default=None, max_length=1500)

    @model_validator(mode="after")
    def enforce_video_quality_thresholds(self) -> "VideoQualityReview":
        if self.passed and (self.visual_consistency_score < 0.75 or self.plan_adherence_score < 0.75 or self.motion_consistency is False or self.audio_stream_retained is False):
            self.passed = False
        return self


class ViralizeVideoRequest(BaseModel):
    source_asset_id: str = Field(pattern=r"^[0-9a-f]{32}$")
    reference_asset_id: str = Field(pattern=r"^[0-9a-f]{32}$")
    remote_ai_consent: bool = False


class ViralizeVideoResponse(BaseModel):
    status: Literal["ready", "failed"]
    run_id: str
    source_asset_id: str
    reference_asset_id: str
    snapshot_id: str
    output_url: str
    plan: VideoEditPlan
    edit_state: dict[str, object]
    quality_review: VideoQualityReview | None = None
    quality_checks: dict[str, bool | float | str]
    message: str



class ManualPhotoEditRequest(BaseModel):
    source_asset_id: str = Field(pattern=r"^[0-9a-f]{32}$")
    operations: list[PlannedPhotoOperation] = Field(max_length=12)


class ManualVideoEditRequest(BaseModel):
    source_asset_id: str = Field(pattern=r"^[0-9a-f]{32}$")
    operations: list[PlannedVideoOperation] = Field(max_length=12)


class TimelineClip(BaseModel):
    model_config = {"extra": "forbid"}
    clip_id: str = Field(pattern=r"^[0-9a-f]{32}$")
    asset_id: str = Field(pattern=r"^[0-9a-f]{32}$")
    start_seconds: float = Field(ge=0)
    end_seconds: float = Field(gt=0)
    audio_volume_factor: float = Field(default=1.0, ge=0, le=2)
    audio_fade_in_seconds: float = Field(default=0.0, ge=0, le=5)
    audio_fade_out_seconds: float = Field(default=0.0, ge=0, le=5)
    video_fade_out_seconds: float = Field(default=0.0, ge=0, le=3)
    transition_out: Literal["cut", "crossfade"] = "cut"
    transition_duration_seconds: float = Field(default=0.0, ge=0, le=2)

    @model_validator(mode="after")
    def validate_clip_range(self) -> "TimelineClip":
        duration = self.end_seconds - self.start_seconds
        if duration <= 0:
            raise ValueError("Timeline clip end must be after its start")
        if any(value > duration for value in (
            self.audio_fade_in_seconds, self.audio_fade_out_seconds, self.video_fade_out_seconds,
            self.transition_duration_seconds,
        )):
            raise ValueError("Clip fade/transition durations cannot exceed the selected segment duration")
        if self.transition_out == "crossfade" and self.transition_duration_seconds <= 0:
            raise ValueError("Crossfade transitions require a positive duration")
        if self.transition_out == "cut" and self.transition_duration_seconds != 0:
            raise ValueError("Cut transitions must have zero duration")
        return self


class TimelineRenderRequest(BaseModel):
    model_config = {"extra": "forbid"}
    clips: list[TimelineClip] = Field(min_length=1, max_length=30)


class ManualEditResponse(BaseModel):
    status: Literal["ready", "failed"]
    run_id: str
    snapshot_id: str
    output_url: str
    edit_state: dict[str, object]
    quality_checks: dict[str, bool | float | str]
    message: str


class TimelineRenderJobResponse(BaseModel):
    job_id: str = Field(pattern=r"^[0-9a-f]{32}$")
    status: Literal["queued", "running", "cancelling", "completed", "failed", "cancelled"]
    progress: float = Field(ge=0, le=100)
    stage: str
    message: str
    result: ManualEditResponse | None = None
    error: str | None = None


class ViralizePhotoRequest(BaseModel):
    source_asset_id: str = Field(pattern=r"^[0-9a-f]{32}$")
    reference_asset_id: str = Field(pattern=r"^[0-9a-f]{32}$")
    remote_ai_consent: bool = False


class PlannedPhotoOperation(BaseModel):
    model_config = {"extra": "forbid"}
    operation: Literal["exposure", "contrast", "saturation", "sharpness", "crop", "rotate", "resize", "generative_edit"]
    stops: float | None = Field(default=None, ge=-1, le=1)
    factor: float | None = Field(default=None, ge=0.5, le=1.6)
    left: float | None = Field(default=None, ge=0, le=1)
    top: float | None = Field(default=None, ge=0, le=1)
    right: float | None = Field(default=None, ge=0, le=1)
    bottom: float | None = Field(default=None, ge=0, le=1)
    degrees: float | None = Field(default=None, ge=-15, le=15)
    width: int | None = Field(default=None, ge=1, le=8192)
    height: int | None = Field(default=None, ge=1, le=8192)
    prompt: str | None = Field(default=None, min_length=20, max_length=32000)
    rationale: str = Field(min_length=1, max_length=500)
    confidence: Confidence = Confidence.MEDIUM

    @model_validator(mode="after")
    def require_operation_parameters(self) -> "PlannedPhotoOperation":
        field_map = {
            "exposure": {"stops"},
            "contrast": {"factor"},
            "saturation": {"factor"},
            "sharpness": {"factor"},
            "crop": {"left", "top", "right", "bottom"},
            "rotate": {"degrees"},
            "resize": {"width", "height"},
            "generative_edit": {"prompt"},
        }
        parameter_fields = set().union(*field_map.values())
        provided = {name for name in parameter_fields if getattr(self, name) is not None}
        if provided != field_map[self.operation]:
            raise ValueError(f"{self.operation} operation must provide only {sorted(field_map[self.operation])}")
        if self.operation == "crop" and not (self.left < self.right and self.top < self.bottom):
            raise ValueError("Crop bounds must be normalized and ordered")
        if self.operation == "crop" and (self.right - self.left) * (self.bottom - self.top) < 0.1:
            raise ValueError("Crop may not remove more than 90% of the source area")
        return self

    @property
    def parameters(self) -> dict[str, float | str]:
        field_map = {
            "exposure": ("stops",),
            "contrast": ("factor",),
            "saturation": ("factor",),
            "sharpness": ("factor",),
            "crop": ("left", "top", "right", "bottom"),
            "rotate": ("degrees",),
            "resize": ("width", "height"),
            "generative_edit": ("prompt",),
        }
        return {name: (str(getattr(self, name)) if name == "prompt" else float(getattr(self, name))) for name in field_map[self.operation]}


class PhotoEditPlan(BaseModel):
    model_config = {"extra": "forbid"}
    summary: str = Field(min_length=1, max_length=1000)
    operations: list[PlannedPhotoOperation] = Field(max_length=12)
    confidence: Confidence = Confidence.MEDIUM
    limitations: list[str] = Field(default_factory=list, max_length=20)
    provider: Literal["local-planner", "openai-agent"] = "local-planner"

    @model_validator(mode="after")
    def bound_generative_operation(self) -> "PhotoEditPlan":
        generation_indices = [index for index, item in enumerate(self.operations) if item.operation == "generative_edit"]
        if len(generation_indices) > 1:
            raise ValueError("A photo edit plan may include at most one generative operation")
        if generation_indices and generation_indices[0] != len(self.operations) - 1:
            raise ValueError("Generative editing must be the final operation")
        if generation_indices and self.provider != "openai-agent":
            raise ValueError("Generative editing requires the OpenAI creative planner")
        return self


class ViralizePhotoResponse(BaseModel):
    status: Literal["ready", "failed"]
    run_id: str
    source_asset_id: str
    reference_asset_id: str
    snapshot_id: str
    output_url: str
    plan: PhotoEditPlan
    edit_state: dict[str, object]
    quality_review: PhotoQualityReview | None = None
    quality_checks: dict[str, bool | float | str]
    message: str



class PhotoQualityReview(BaseModel):
    model_config = {"extra": "forbid"}
    passed: bool
    identity_preserved: bool | None = None
    realism_score: float = Field(ge=0, le=1)
    plan_adherence_score: float = Field(ge=0, le=1)
    artifact_flags: list[str] = Field(default_factory=list, max_length=20)
    summary: str = Field(min_length=1, max_length=1000)
    revision_instructions: str | None = Field(default=None, max_length=1500)

    @model_validator(mode="after")
    def enforce_quality_thresholds(self) -> "PhotoQualityReview":
        if self.passed and (self.realism_score < 0.75 or self.plan_adherence_score < 0.75 or self.identity_preserved is False):
            self.passed = False
        return self



class AssetProfileResponse(BaseModel):
    asset_id: str
    media_kind: MediaKind
    profile: dict[str, object]



class AgentChatRequest(BaseModel):
    source_asset_id: str = Field(pattern=r"^[0-9a-f]{32}$")
    message: str = Field(min_length=1, max_length=2000)
    remote_ai_consent: bool = False


class AgentChatPhotoResponse(BaseModel):
    status: Literal["ready", "failed"]
    run_id: str
    snapshot_id: str
    output_url: str
    edit_state: dict[str, object]
    plan: PhotoEditPlan
    quality_review: PhotoQualityReview | None = None
    quality_checks: dict[str, bool | float | str]
    agent_reply: str = Field(min_length=1, max_length=2000)
    message: str


class AgentChatVideoResponse(BaseModel):
    status: Literal["ready", "failed"]
    run_id: str
    snapshot_id: str
    output_url: str
    edit_state: dict[str, object]
    plan: VideoEditPlan
    quality_review: VideoQualityReview | None = None
    quality_checks: dict[str, bool | float | str]
    agent_reply: str = Field(min_length=1, max_length=2000)
    message: str
