"""Opt-in live synthetic-image vision test; never uploads user media."""
import os
from io import BytesIO

import pytest
from dotenv import load_dotenv

load_dotenv()
from PIL import Image, ImageDraw

pytestmark = pytest.mark.skipif(
    os.getenv("VILLIAN_LIVE_AI_MEDIA_SMOKE") != "1",
    reason="Set VILLIAN_LIVE_AI_MEDIA_SMOKE=1 to enable live synthetic-image vision smoke test",
)


def test_selected_provider_returns_structured_photo_blueprint(tmp_path):
    from app.ai_provider import is_configured, selected_provider
    from app.ai_reference import analyze_photo_with_vision
    from app.schemas import PhotoBlueprint

    assert is_configured(), f"Configure the selected {selected_provider()} provider key locally."
    image = Image.new("RGB", (512, 768), (38, 52, 66))
    draw = ImageDraw.Draw(image)
    draw.ellipse((150, 140, 360, 350), fill=(195, 160, 112))
    draw.rectangle((120, 340, 390, 680), fill=(75, 108, 94))
    draw.rectangle((0, 0, 512, 768), outline=(220, 220, 210), width=8)
    fixture = tmp_path / "synthetic-reference.png"
    image.save(fixture, format="PNG")

    blueprint = analyze_photo_with_vision(fixture)
    assert isinstance(blueprint, PhotoBlueprint)
    assert blueprint.composition.strip()
    assert blueprint.confidence in {"low", "medium", "high"}
    assert isinstance(blueprint.limitations, list)
