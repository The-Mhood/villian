from pathlib import Path
from types import SimpleNamespace

import pytest

from app.schemas import Confidence, PlannedVideoOperation, VideoBlueprint, VideoEditPlan
from app.video_editing import apply_video_plan, build_local_video_plan, validate_video_operation


PROFILE = {
    "width": 1280,
    "height": 720,
    "aspect_ratio": "16:9",
    "fps": 24.0,
    "duration_seconds": 10.0,
    "audio_present": True,
    "audio_codec": "aac",
    "video_codec": "h264",
}


def test_local_video_planner_uses_safe_duration_and_fps_metadata(monkeypatch, tmp_path):
    source = tmp_path / "source.mp4"
    source.write_bytes(b"fake video")
    monkeypatch.setattr("app.video_editing.probe_video", lambda path: dict(PROFILE))
    reference = VideoBlueprint(
        aspect_ratio="16:9",
        source_frame_rate_fps=30.0,
        target_duration_seconds=7.0,
        confidence=Confidence.MEDIUM,
    )
    plan = build_local_video_plan(source, reference)
    assert plan.provider == "local-planner"
    assert [operation.operation for operation in plan.operations] == ["trim", "set_fps"]
    assert plan.operations[0].end_seconds == 7.0
    assert plan.operations[1].fps == 30.0


def test_ffmpeg_executor_builds_allowlisted_filters_and_checks_output(monkeypatch, tmp_path):
    source = tmp_path / "source.mp4"
    source.write_bytes(b"immutable source video bytes")
    output = tmp_path / "render.mp4"
    monkeypatch.setattr("app.video_editing.probe_video", lambda path: dict(PROFILE))
    monkeypatch.setattr("app.video_editing.shutil.which", lambda name: "ffmpeg")
    commands = []
    run_kwargs = []

    def fake_run(command, **kwargs):
        commands.append(command)
        run_kwargs.append(kwargs)
        if command[-1] != "-":
            Path(command[-1]).write_bytes(b"mock encoded video bytes")
        return SimpleNamespace(stdout="", stderr="")

    monkeypatch.setattr("app.video_editing.subprocess.run", fake_run)
    plan = VideoEditPlan(
        summary="Short conservative video match",
        operations=[
            PlannedVideoOperation(operation="trim", start_seconds=0.0, end_seconds=7.0, rationale="Match reference duration."),
            PlannedVideoOperation(operation="crop", left=0.25, top=0.25, right=0.75, bottom=0.75, rationale="Centered aspect-preserving zoom."),
            PlannedVideoOperation(operation="exposure", stops=0.2, rationale="Small exposure adjustment."),
            PlannedVideoOperation(operation="contrast", factor=1.1, rationale="Match contrast."),
            PlannedVideoOperation(operation="sharpness", factor=1.2, rationale="Small sharpness adjustment."),
            PlannedVideoOperation(operation="audio_fade", fade_out_seconds=0.5, rationale="Soft audio ending."),
        ],
        provider="local-planner",
    )
    checks = apply_video_plan(source, output, plan)
    assert output.is_file()
    assert checks["output_decodes"] is True
    assert checks["source_original_preserved"] is True
    assert checks["output_resolution"] == "1280x720"
    assert len(commands) == 2
    render_command = commands[0]
    assert "-vf" in render_command
    video_filter = render_command[render_command.index("-vf") + 1]
    assert "trim=start=0.000:end=7.000" in video_filter
    assert "crop=640:360:320:180" in video_filter
    assert "scale=1280:720" in video_filter
    assert "exposure=exposure=0.200" in video_filter
    assert "eq=contrast=1.100" in video_filter
    assert "unsharp=5:5:0.200:5:5:0.0" in video_filter
    audio_filter = render_command[render_command.index("-af") + 1]
    assert "afade=t=out" in audio_filter
    assert all("shell" not in kwargs for kwargs in run_kwargs)


def test_trim_schema_rejects_negative_start_time():
    with pytest.raises(ValueError, match="greater than or equal to 0"):
        PlannedVideoOperation(operation="trim", start_seconds=-0.25, end_seconds=2.0, rationale="Invalid negative offset.")


def test_video_operation_schema_rejects_odd_resize_and_empty_audio_fade():
    with pytest.raises(ValueError, match="even"):
        PlannedVideoOperation(operation="resize", width=641, height=360, rationale="Odd dimension.")
    with pytest.raises(ValueError, match="positive duration"):
        PlannedVideoOperation(operation="audio_fade", fade_in_seconds=0.0, fade_out_seconds=0.0, rationale="No-op fade.")


def test_video_crop_validation_limits_removed_area():
    with pytest.raises(ValueError, match="90%"):
        PlannedVideoOperation(
            operation="crop",
            left=0.0,
            top=0.0,
            right=0.2,
            bottom=0.2,
            rationale="Crop down to less than ten percent of the image.",
        )



def test_trim_video_without_audio_omits_audio_filter(monkeypatch, tmp_path):
    source = tmp_path / "silent.mp4"
    source.write_bytes(b"silent source")
    output = tmp_path / "silent-render.mp4"
    silent_profile = dict(PROFILE)
    silent_profile["audio_present"] = False
    silent_profile["audio_codec"] = None
    monkeypatch.setattr("app.video_editing.probe_video", lambda path: dict(silent_profile))
    monkeypatch.setattr("app.video_editing.shutil.which", lambda name: "ffmpeg")
    commands = []

    def fake_run(command, **kwargs):
        commands.append(command)
        if command[-1] != "-":
            Path(command[-1]).write_bytes(b"rendered silent stream")
        return SimpleNamespace(stdout="", stderr="")

    monkeypatch.setattr("app.video_editing.subprocess.run", fake_run)
    plan = VideoEditPlan(
        summary="Trim silent source",
        operations=[PlannedVideoOperation(operation="trim", start_seconds=0, end_seconds=2, rationale="Reference duration match.")],
        provider="local-planner",
    )
    checks = apply_video_plan(source, output, plan)
    assert checks["output_decodes"] is True
    render_command = commands[0]
    assert "-af" not in render_command



def test_video_plan_schema_uses_strict_typed_operations():
    from app.schemas import VideoEditPlan

    schema = VideoEditPlan.model_json_schema()
    operation_schema = schema["$defs"]["PlannedVideoOperation"]
    properties = operation_schema["properties"]
    assert operation_schema["additionalProperties"] is False
    assert "parameters" not in properties
    assert properties["operation"]["enum"] == ["trim", "crop", "resize", "exposure", "contrast", "saturation", "sharpness", "set_fps", "audio_volume", "audio_fade"]



def test_video_plan_bounds_audio_fade_to_trimmed_duration():
    with pytest.raises(ValueError, match="planned trimmed video duration"):
        VideoEditPlan(
            summary="Invalid fade exceeds output duration",
            operations=[
                PlannedVideoOperation(operation="trim", start_seconds=0, end_seconds=2, rationale="Short output."),
                PlannedVideoOperation(operation="audio_fade", fade_out_seconds=3, rationale="Fade exceeds output."),
            ],
            provider="local-planner",
        )



def test_video_quality_review_downgrades_inconsistent_pass():
    from app.schemas import VideoQualityReview

    review = VideoQualityReview(
        passed=True,
        visual_consistency_score=0.9,
        plan_adherence_score=0.9,
        motion_consistency=False,
        audio_stream_retained=True,
        summary="Motion consistency was not preserved.",
    )
    assert review.passed is False



def test_video_quality_review_downgrades_pass_when_audio_not_retained():
    from app.schemas import VideoQualityReview

    review = VideoQualityReview(
        passed=True,
        visual_consistency_score=0.9,
        plan_adherence_score=0.9,
        motion_consistency=True,
        audio_stream_retained=False,
        summary="The output dropped the source audio stream.",
    )
    assert review.passed is False



def test_odd_source_dimensions_are_normalized_for_h264(monkeypatch, tmp_path):
    source = tmp_path / "odd-source.mp4"
    source.write_bytes(b"odd-dimension source")
    output = tmp_path / "odd-output.mp4"
    odd_profile = dict(PROFILE, width=1279, height=719, aspect_ratio="1279:719", audio_present=False)
    monkeypatch.setattr("app.video_editing.probe_video", lambda path: dict(odd_profile))
    monkeypatch.setattr("app.video_editing.shutil.which", lambda name: "ffmpeg")
    commands = []

    def fake_run(command, **kwargs):
        commands.append(command)
        if command[-1] != "-":
            Path(command[-1]).write_bytes(b"rendered even output")
        return SimpleNamespace(stdout="", stderr="")

    monkeypatch.setattr("app.video_editing.subprocess.run", fake_run)
    plan = VideoEditPlan(summary="Normalize video dimensions", operations=[], provider="local-planner")
    apply_video_plan(source, output, plan)
    assert "-vf" in commands[0]
    assert "scale=trunc(iw/2)*2:trunc(ih/2)*2" in commands[0][commands[0].index("-vf") + 1]


def test_video_plan_requires_trim_before_timeline_effects():
    with pytest.raises(ValueError, match="Trim must be the first video operation"):
        VideoEditPlan(
            summary="Trim follows a fade operation",
            operations=[
                PlannedVideoOperation(operation="audio_fade", fade_out_seconds=0.5, rationale="Fade the ending."),
                PlannedVideoOperation(operation="trim", start_seconds=0, end_seconds=2, rationale="Shorten the timeline."),
            ],
            provider="local-planner",
        )
