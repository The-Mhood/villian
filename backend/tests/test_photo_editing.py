from pathlib import Path

import pytest
from PIL import Image, ImageDraw

from app.photo_editing import apply_photo_plan, build_local_photo_plan, measure_photo, validate_operation
from app.schemas import Confidence, PhotoBlueprint, PhotoEditPlan, PlannedPhotoOperation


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
    assert properties["operation"]["enum"] == ["exposure", "contrast", "saturation", "sharpness", "crop", "rotate", "resize", "generative_edit"]



def test_generative_operation_is_single_and_last():
    from app.schemas import PhotoEditPlan

    generation = PlannedPhotoOperation(
        operation="generative_edit",
        prompt="Replace only the background with a subtle natural studio backdrop.",
        rationale="Reference explicitly calls for a background change.",
        confidence=Confidence.MEDIUM,
    )
    PhotoEditPlan(summary="Scoped content-aware edit", operations=[generation], provider="openai-agent")
    deterministic = PlannedPhotoOperation(operation="contrast", factor=1.05, rationale="Small contrast match.")
    with pytest.raises(ValueError, match="final operation"):
        PhotoEditPlan(summary="Invalid order", operations=[generation, deterministic], provider="openai-agent")
    with pytest.raises(ValueError, match="requires the OpenAI"):
        PhotoEditPlan(summary="Invalid provider", operations=[generation], provider="local-planner")


def test_image_edit_adapter_uses_model_and_preserves_dimensions(tmp_path, monkeypatch):
    import base64
    from io import BytesIO
    from types import SimpleNamespace
    from app.image_generation import generate_or_edit_photo

    source = tmp_path / "source.png"
    Image.new("RGB", (320, 200), (80, 100, 120)).save(source, format="PNG")
    generated_buffer = BytesIO()
    Image.new("RGB", (100, 100), (120, 140, 160)).save(generated_buffer, format="PNG")
    generated_b64 = base64.b64encode(generated_buffer.getvalue()).decode("ascii")
    captured = {}

    class FakeImages:
        def edit(self, **kwargs):
            captured.update(kwargs)
            return SimpleNamespace(data=[SimpleNamespace(b64_json=generated_b64)])

    class FakeOpenAI:
        def __init__(self, api_key):
            self.images = FakeImages()

    monkeypatch.setenv("OPENAI_API_KEY", "test-key-not-used")
    monkeypatch.setattr("app.image_generation.OpenAI", FakeOpenAI)
    output = tmp_path / "generated.png"
    model = generate_or_edit_photo(source, "Replace only the background with a natural studio backdrop.", output)
    assert model == "gpt-image-2.6-sunburst"
    assert captured["quality"] == "high"
    assert captured["complexity"] == "medium"
    assert captured["output_format"] == "png"
    with Image.open(output) as image:
        assert image.size == (320, 200)



def test_photo_quality_review_downgrades_inconsistent_pass():
    from app.schemas import PhotoQualityReview

    review = PhotoQualityReview(
        passed=True,
        identity_preserved=False,
        realism_score=0.95,
        plan_adherence_score=0.9,
        summary="Reviewer detected identity change.",
    )
    assert review.passed is False



def test_aspect_preserving_crop_zoom_keeps_original_resolution(tmp_path):
    source = tmp_path / "zoom-source.png"
    output = tmp_path / "zoom-output.png"
    Image.new("RGB", (320, 200), (80, 100, 120)).save(source, format="PNG")
    plan = PhotoEditPlan(
        summary="Centered zoom crop",
        operations=[PlannedPhotoOperation(operation="crop", left=0.25, top=0.25, right=0.75, bottom=0.75, rationale="User crop zoom.")],
        provider="local-planner",
    )
    apply_photo_plan(source, output, plan)
    with Image.open(output) as rendered:
        assert rendered.size == (320, 200)
