from app.reference_requirements import build_video_requirements
from app.schemas import VideoBlueprint, ReferenceRequirementsResponse, VideoReferenceShot


def test_requirements_are_advisory_and_duration_is_a_range():
    blueprint = VideoBlueprint(target_duration_seconds=60, framing="close-ups and wide coverage", lighting="soft natural light")
    result = build_video_requirements(blueprint)
    assert result["status"] == "guidance"
    assert result["decision"] == "not_evaluated"
    assert result["assist_first"] is True
    duration = next(item for item in result["requirements"] if item["key"] == "usable_duration")
    assert duration["expectation"] == "Roughly 49–60 seconds of usable footage"
    assert duration["tier"] == "recommended"
    assert "flexible" in duration["rationale"]


def test_source_profile_updates_duration_readiness_without_hard_gate():
    blueprint = VideoBlueprint(target_duration_seconds=60)
    result = build_video_requirements(blueprint, {"duration_seconds": 52, "width": 1280, "height": 720})
    duration = next(item for item in result["requirements"] if item["key"] == "usable_duration")
    assert duration["source_status"] == "present"
    assert duration["source_observation"] == "52.0 seconds measured"
    assert result["decision"] == "not_evaluated"


def test_capture_quality_and_missing_angles_are_assistable_not_rejection_dimensions():
    result = build_video_requirements(VideoBlueprint(target_duration_seconds=30))
    quality = next(item for item in result["requirements"] if item["key"] == "capture_quality")
    angles = next(item for item in result["requirements"] if item["key"] == "missing_camera_coverage")
    assert quality["source_status"] == "enhanceable"
    assert any("generated coverage" in capability for capability in angles["villian_can"])
    assert result["notice"].find("not automatic rejection") >= 0


def test_requirements_response_schema_validates_projection():
    response = ReferenceRequirementsResponse.model_validate(build_video_requirements(VideoBlueprint(target_duration_seconds=20)))
    assert response.title == "What your video needs"
    assert response.assist_first is True



def test_reference_semantic_fields_appear_as_guidance_without_claiming_source_match():
    blueprint = VideoBlueprint(
        target_duration_seconds=60,
        creative_objective="product showcase",
        scene_setting="outdoor garden",
        content_beats=["opening wide shot", "detail close-up", "product reveal"],
        camera_angles=["wide", "close-up", "low angle"],
    )
    result = build_video_requirements(blueprint)
    objective = next(item for item in result["requirements"] if item["key"] == "creative_objective")
    beats = next(item for item in result["requirements"] if item["key"] == "content_beats")
    angles = next(item for item in result["requirements"] if item["key"] == "camera_angles")
    assert objective["expectation"] == "product showcase"
    assert "opening wide shot" in beats["expectation"]
    assert "low angle" in angles["expectation"]
    assert all(item["source_status"] == "unknown" for item in [objective, beats, angles])



def test_timestamped_shot_sequence_becomes_readable_camera_coverage_guidance():
    blueprint = VideoBlueprint(
        shot_sequence=[
            VideoReferenceShot(
                shot_index=1,
                sample_time_seconds=4.25,
                shot_scale="close-up",
                camera_angle="low angle",
                camera_movement="slow push-in",
                subject_action="turns toward camera",
                confidence="high",
            ),
        ],
    )
    result = build_video_requirements(blueprint)
    shots = next(item for item in result["requirements"] if item["key"] == "shot_sequence")
    assert "Shot 1 @ 4.2s" in shots["expectation"]
    assert "close-up" in shots["expectation"]
    assert "slow push-in" in shots["expectation"]
    assert "not exact cut boundaries" in shots["rationale"]
