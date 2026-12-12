import pytest
from pydantic import ValidationError
from app.schemas import PhotoBlueprint, VideoBlueprint, Confidence, PlannedReferenceShotCoverage, VideoEditPlan

def test_photo_blueprint_accepts_portrait_properties():
    blueprint = PhotoBlueprint(lens_look="portrait telephoto", focal_length_equivalent_mm=85, background_blur=0.65, confidence=Confidence.MEDIUM)
    assert blueprint.kind == "photo"
    assert blueprint.focal_length_equivalent_mm == 85
    assert blueprint.background_blur == 0.65

def test_photo_blur_is_bounded():
    with pytest.raises(ValidationError):
        PhotoBlueprint(background_blur=1.2)

def test_video_blueprint_accepts_media_quality_and_editing_properties():
    blueprint = VideoBlueprint(lens_look="cinematic", cut_density=0.4, sharpness=0.2, audio_profile="ambient")
    assert blueprint.kind == "video"
    assert blueprint.cut_density == 0.4
    assert blueprint.audio_profile == "ambient"

def test_video_cut_density_is_bounded():
    with pytest.raises(ValidationError):
        VideoBlueprint(cut_density=-0.1)

def test_ai_video_plan_requires_a_generation_prompt_for_missing_shots():
    coverage = PlannedReferenceShotCoverage(
        reference_shot_index=1,
        reference_time_seconds=2.0,
        coverage="generation_needed",
        rationale="The source does not include the essential close-up movement.",
        generation_prompt="A photorealistic close-up of the subject turning toward camera with a gentle push-in, soft side lighting, and natural movement.",
    )
    plan = VideoEditPlan(summary="Fill one missing reference shot.", operations=[], provider="openai-agent", shot_coverage=[coverage])
    assert plan.shot_coverage[0].generation_prompt.startswith("A photorealistic close-up")


def test_ai_video_plan_rejects_missing_generation_prompt():
    coverage = PlannedReferenceShotCoverage(
        reference_shot_index=1,
        reference_time_seconds=2.0,
        coverage="generation_needed",
        rationale="The source does not include the essential close-up movement.",
    )
    with pytest.raises(ValidationError, match="require generation prompts"):
        VideoEditPlan(summary="Fill one missing reference shot.", operations=[], provider="openai-agent", shot_coverage=[coverage])
