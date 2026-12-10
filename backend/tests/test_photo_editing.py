from pathlib import Path

import pytest
from PIL import Image, ImageDraw

from app.photo_editing import apply_photo_plan, build_local_photo_plan, measure_photo, validate_operation
from app.schemas import Confidence, PhotoBlueprint, PlannedPhotoOperation


def make_gradient(path: Path) -> None:
    image = Image.new("RGB", (320, 200))
    draw = ImageDraw.Draw(image)
    for x in range(image.width):
        color = (x % 256, (x * 2) % 256, (x * 3) % 256)
        draw.line((x, 0, x, image.height), fill=color)
    image.save(path, format="PNG")


def test_local_photo_plan_executes_and_preserves_original(tmp_path):
    source = tmp_path / "source.png"
    output = tmp_path / "renders" / "viralized.png"
    make_gradient(source)
    profile = measure_photo(source)
    reference = PhotoBlueprint(
        measured_contrast=min(1.0, profile["contrast"] * 1.2),
        measured_saturation=min(1.0, profile["saturation"] * 1.15),
        measured_sharpness=min(1.0, profile["sharpness"] * 1.1),
        mean_luminance=min(1.0, profile["mean_luminance"] * 1.2),
        confidence=Confidence.MEDIUM,
    )
    plan = build_local_photo_plan(source, reference)
    assert plan.provider == "local-planner"
    assert plan.operations

    before = source.read_bytes()
    checks = apply_photo_plan(source, output, plan)
    assert output.is_file()
    assert checks["output_decodes"] is True
    assert checks["source_original_preserved"] is True
    assert 0 <= checks["clipping_ratio"] <= 1
    assert isinstance(checks["no_extreme_clipping"], bool)
    assert source.read_bytes() == before
    assert checks["output_resolution"] == "320x200"


def test_photo_operation_allowlist_rejects_unsafe_factor():
    operation = PlannedPhotoOperation.model_construct(
        operation="contrast",
        factor=3.0,
        rationale="test deliberately out of bounds",
        confidence=Confidence.MEDIUM,
    )
    with pytest.raises(ValueError, match="factor between"):
        validate_operation(operation)


def test_local_planner_avoids_guessing_without_comparable_metrics(tmp_path):
    source = tmp_path / "source.png"
    make_gradient(source)
    plan = build_local_photo_plan(source, PhotoBlueprint(confidence=Confidence.LOW))
    assert plan.operations == []
    assert plan.limitations



def test_edit_plan_schema_has_only_typed_operation_fields():
    from app.schemas import PhotoEditPlan

    schema = PhotoEditPlan.model_json_schema()
    operation_schema = schema["$defs"]["PlannedPhotoOperation"]
    properties = operation_schema["properties"]
    assert "parameters" not in properties
    assert operation_schema["additionalProperties"] is False
    assert properties["operation"]["enum"] == ["exposure", "contrast", "saturation", "sharpness", "crop", "rotate", "resize"]
