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

    from app.schemas import PhotoEditPlan
    from app.viralize_agent import plan_photo_edit

    photo_plan = plan_photo_edit(fixture, blueprint, remote_ai_consent=True)
    assert isinstance(photo_plan, PhotoEditPlan)
    assert photo_plan.summary.strip()
    assert isinstance(photo_plan.operations, list)


def test_selected_provider_returns_structured_video_blueprint_and_edit_plan(tmp_path):
    """Live multimodal check on a generated synthetic clip; opt-in to API spend."""
    import subprocess

    from app.ai_provider import is_configured, selected_provider
    from app.ai_reference import analyze_video_with_vision
    from app.schemas import VideoBlueprint, VideoEditPlan
    from app.video_agent import plan_video_edit

    assert is_configured(), f"Configure the selected {selected_provider()} provider key locally."
    clip = tmp_path / "synthetic-reference.mp4"
    # A generated test clip avoids sending any user-owned footage to the provider.
    subprocess.run(
        [
            "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
            "-f", "lavfi", "-i", "color=c=navy:s=320x480:r=12:d=2",
            "-vf", "drawbox=x=100:y=120:w=120:h=180:color=lime:t=fill",
            "-pix_fmt", "yuv420p", "-c:v", "libx264", str(clip),
        ],
        check=True,
        timeout=30,
    )

    blueprint = analyze_video_with_vision(clip)
    assert isinstance(blueprint, VideoBlueprint)
    assert blueprint.creative_objective.strip()
    assert isinstance(blueprint.limitations, list)

    plan = plan_video_edit(clip, blueprint, remote_ai_consent=True)
    assert isinstance(plan, VideoEditPlan)
    assert plan.summary.strip()
    assert isinstance(plan.operations, list)
    assert isinstance(plan.shot_coverage, list)
