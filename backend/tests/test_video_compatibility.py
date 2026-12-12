from app.schemas import VideoBlueprint, ReferenceRequirementsResponse, SourceReferenceCompatibility
from app.video_compatibility import evaluate_video_compatibility


def test_very_short_source_soft_stops_for_long_reference_with_remedy():
    blueprint = VideoBlueprint(target_duration_seconds=120)
    result = evaluate_video_compatibility(blueprint, {"duration_seconds": 30})
    assert result["decision"] == "soft_stop"
    assert result["assist_first"] is True
    assert result["limitations"][0]["severity"] == "fundamental_content_gap"
    assert "Import more distinct footage" in result["limitations"][0]["remedy"]


def test_moderate_duration_gap_adapts_instead_of_soft_stop():
    blueprint = VideoBlueprint(target_duration_seconds=60)
    result = evaluate_video_compatibility(blueprint, {"duration_seconds": 40})
    assert result["decision"] == "adapt"
    assert result["adaptation_actions"]
    assert result["limitations"][0]["severity"] == "adaptable"


def test_duration_sufficient_does_not_claim_semantic_match():
    blueprint = VideoBlueprint(target_duration_seconds=60)
    result = evaluate_video_compatibility(blueprint, {"duration_seconds": 58, "width": 640, "height": 360})
    assert result["decision"] == "proceed"
    assert all(item["status"] == "unknown" for item in result["unknown_dimensions"])
    assert "not assessed" in result["notice"]


def test_no_source_profile_requests_measurement():
    result = evaluate_video_compatibility(VideoBlueprint(target_duration_seconds=60), None)
    assert result["decision"] == "needs_source_measurement"



def test_reference_semantics_are_distinguished_from_source_match_status():
    blueprint = VideoBlueprint(
        target_duration_seconds=60,
        creative_objective="tutorial",
        scene_setting="indoor studio",
        content_beats=["introduce topic", "demonstrate step", "recap"],
    )
    result = evaluate_video_compatibility(blueprint, {"duration_seconds": 58})
    objective = next(item for item in result["unknown_dimensions"] if item["key"] == "creative_objective")
    beats = next(item for item in result["unknown_dimensions"] if item["key"] == "content_beats")
    assert objective["status"] == "reference_observed_source_unassessed"
    assert "tutorial" in objective["detail"]
    assert "introduce topic" in beats["detail"]



def test_high_confidence_fundamental_semantic_mismatch_soft_stops():
    blueprint = VideoBlueprint(target_duration_seconds=60)
    review = SourceReferenceCompatibility(
        compatibility="fundamental_mismatch",
        confidence="high",
        creative_objective_match=False,
        missing_essential_elements=["The source is unrelated to the reference's core objective"],
        soft_stop_reason="Source is a landscape montage; reference is a detailed instructional demonstration.",
        summary="The creative objectives are fundamentally unrelated.",
    )
    result = evaluate_video_compatibility(blueprint, {"duration_seconds": 60}, review)
    assert result["decision"] == "soft_stop"
    assert result["limitations"][-1]["key"] == "semantic_fundamental_mismatch"
    assert "comparable creative objective" in result["limitations"][-1]["remedy"]


def test_semantic_preflight_marks_only_explicitly_assessed_dimensions():
    blueprint = VideoBlueprint(
        target_duration_seconds=60,
        creative_objective="product showcase",
        scene_setting="outdoor",
        content_beats=["show product", "demonstrate use"],
        subject_actions=["pick up product"],
        camera_angles=["close-up"],
    )
    review = SourceReferenceCompatibility(
        compatibility="adapt",
        confidence="medium",
        creative_objective_match=True,
        scene_setting_is_essential=True,
        scene_setting_match=False,
        content_beat_coverage=0.5,
        essential_action_match=False,
        summary="Objective matches, but some essential visual requirements are missing.",
    )
    result = evaluate_video_compatibility(blueprint, {"duration_seconds": 60}, review)
    statuses = {item["key"]: item["status"] for item in result["unknown_dimensions"]}
    assert statuses["creative_objective"] == "assessed_match"
    assert statuses["scene_setting"] == "assessed_mismatch"
    assert statuses["content_beats"] == "assessed_partial_coverage"
    assert statuses["subject_actions"] == "assessed_mismatch"
    assert statuses["camera_angles"] == "reference_observed_source_unassessed"
    assert "assessed only the dimensions explicitly reported" in result["notice"]


def test_semantic_adaptation_review_does_not_soft_stop():
    blueprint = VideoBlueprint(target_duration_seconds=60)
    review = SourceReferenceCompatibility(
        compatibility="adapt",
        confidence="medium",
        adaptation_recommendations=["Prioritize the available demonstration beats"],
        summary="The format is similar but source coverage is incomplete.",
    )
    result = evaluate_video_compatibility(blueprint, {"duration_seconds": 58}, review)
    assert result["decision"] == "adapt"
    assert "Prioritize the available demonstration beats" in result["adaptation_actions"]
