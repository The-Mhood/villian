from pathlib import Path

from app.schemas import Confidence, VideoBlueprint, VideoEditPlan, VideoReferenceShot


def test_video_planner_passes_timestamped_source_samples_and_reference_shot_sequence(monkeypatch):
    reference = VideoBlueprint(
        target_duration_seconds=5,
        shot_sequence=[
            VideoReferenceShot(
                shot_index=1,
                sample_time_seconds=1.25,
                shot_scale="close-up",
                camera_angle="eye-level",
                camera_movement="slow push-in",
                subject_action="turns toward camera",
                confidence=Confidence.HIGH,
            )
        ],
    )
    parsed_plan = VideoEditPlan(summary="Keep source unchanged.", operations=[], provider="openai-agent", shot_coverage=[{"reference_shot_index": 1, "reference_time_seconds": 1.25, "coverage": "adaptation_needed", "suggested_source_time_seconds": 2.125, "rationale": "The source sample supports a similar framing but not the exact push-in."}])
    captured = {}

    class FakeResponses:
        def parse(self, *, model, input, text_format):
            captured["model"] = model
            captured["content"] = input[0]["content"]
            captured["text_format"] = text_format
            return type("ParsedResponse", (), {"output_parsed": parsed_plan})()

    class FakeOpenAI:
        def __init__(self, *, api_key):
            assert api_key == "test-key"
            self.responses = FakeResponses()

    monkeypatch.setenv("OPENAI_API_KEY", "test-key")
    monkeypatch.setattr("app.video_agent.probe_video", lambda _path: {"duration_seconds": 8.0})
    monkeypatch.setattr(
        "app.video_agent._sample_video_frames",
        lambda _path, limit: [(2.125, "data:image/jpeg;base64,source-a"), (6.5, "data:image/jpeg;base64,source-b")],
    )
    monkeypatch.setattr("app.video_agent.provider_client", lambda: FakeOpenAI(api_key="test-key"))

    result = __import__("app.video_agent", fromlist=["plan_video_edit"]).plan_video_edit(
        Path("source.mp4"), reference, remote_ai_consent=True
    )

    assert result.provider == "openai-agent"
    assert result.shot_coverage[0].reference_shot_index == 1
    assert result.shot_coverage[0].coverage == "adaptation_needed"
    assert result.shot_coverage[0].suggested_source_time_seconds == 2.125
    texts = [part.get("text", "") for part in captured["content"] if part["type"] == "input_text"]
    assert any("shot_sequence" in text and "slow push-in" in text for text in texts)
    assert any("source sample 1; timestamp 2.125 seconds" in text for text in texts)
    assert any("source sample 2; timestamp 6.500 seconds" in text for text in texts)
    images = [part["image_url"] for part in captured["content"] if part["type"] == "input_image"]
    assert images == ["data:image/jpeg;base64,source-a", "data:image/jpeg;base64,source-b"]
