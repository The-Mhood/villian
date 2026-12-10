import pytest
from pydantic import ValidationError
from app.schemas import PhotoBlueprint, VideoBlueprint, Confidence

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
