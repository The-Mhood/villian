from pathlib import Path

from app import ai_reference
from app.schemas import SourceReferenceCompatibility, VideoBlueprint


class FakeResponses:
    def __init__(self, parsed, captured):
        self.parsed = parsed
        self.captured = captured

    def parse(self, **kwargs):
        self.captured.append(kwargs["model"])
        return type("Response", (), {"output_parsed": self.parsed})()


class FakeClient:
    def __init__(self, parsed, captured):
        self.responses = FakeResponses(parsed, captured)


def test_video_reference_vision_uses_selected_xai_vision_model(monkeypatch, tmp_path):
    monkeypatch.setenv("VILLIAN_AI_PROVIDER", "xai")
    monkeypatch.setenv("XAI_API_KEY", "test-key")
    monkeypatch.setenv("VILLIAN_XAI_VISION_MODEL", "xai-test-vision")
    monkeypatch.delenv("VILLIAN_VISION_MODEL", raising=False)

    captured = []
    parsed = VideoBlueprint(creative_objective="product showcase")
    monkeypatch.setattr(ai_reference, "_client", lambda: FakeClient(parsed, captured))
    monkeypatch.setattr(ai_reference, "_sample_video_frames", lambda path: [(1.0, "data:image/jpeg;base64,ZmFrZQ==")])

    result = ai_reference.analyze_video_with_vision(tmp_path / "reference.mp4")

    assert result is parsed
    assert captured == ["xai-test-vision"]


def test_video_compatibility_review_uses_selected_xai_vision_model(monkeypatch):
    monkeypatch.setenv("VILLIAN_AI_PROVIDER", "xai")
    monkeypatch.setenv("XAI_API_KEY", "test-key")
    monkeypatch.setenv("VILLIAN_XAI_VISION_MODEL", "xai-test-vision")
    monkeypatch.delenv("VILLIAN_VISION_MODEL", raising=False)

    captured = []
    parsed = SourceReferenceCompatibility(
        compatibility="adapt",
        summary="The objective is similar, with some coverage gaps.",
    )
    monkeypatch.setattr(ai_reference, "_client", lambda: FakeClient(parsed, captured))

    result = ai_reference.compare_video_blueprints_with_vision(VideoBlueprint(), VideoBlueprint())

    assert result is parsed
    assert captured == ["xai-test-vision"]
