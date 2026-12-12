from __future__ import annotations

from typing import Any

from app.schemas import VideoBlueprint, SourceReferenceCompatibility


def evaluate_video_compatibility(
    blueprint: VideoBlueprint,
    source_profile: dict[str, Any] | None,
    semantic_review: SourceReferenceCompatibility | None = None,
) -> dict[str, Any]:
    """Evaluate hard feasibility separately from ordinary quality/adaptation gaps.

    The evaluator uses only grounded metadata today. It does not infer scene,
    subject, action, or objective similarity from duration/resolution metadata.
    """
    profile = source_profile or {}
    target = blueprint.target_duration_seconds
    actual = profile.get("duration_seconds")
    limitations: list[dict[str, str]] = []
    actions: list[str] = []
    decision = "not_evaluated"
    confidence = "low"

    if target and actual is not None:
        target_seconds = float(target)
        source_seconds = float(actual)
        ratio = source_seconds / target_seconds if target_seconds > 0 else 1.0
        if ratio < 0.35 and target_seconds >= 60:
            decision = "soft_stop"
            confidence = "medium"
            limitations.append({
                "key": "duration_gap",
                "severity": "fundamental_content_gap",
                "title": "The source is much shorter than the reference",
                "detail": f"Your source is {source_seconds:.1f}s while the reference target is {target_seconds:.1f}s. Metadata alone cannot establish enough distinct content to recreate its sustained beats.",
                "remedy": "Import more distinct footage or choose a shorter reference. Villian can still enhance the existing source, but this match should not proceed as a full recreation without additional content.",
            })
        elif ratio < 0.83:
            decision = "adapt"
            confidence = "medium"
            limitations.append({
                "key": "duration_gap",
                "severity": "adaptable",
                "title": "Less usable footage than recommended",
                "detail": f"Your source is {source_seconds:.1f}s; a flexible reference-informed range starts around {target_seconds * 0.83:.1f}s.",
                "remedy": "Villian can tighten pacing and adapt beats. Add footage only if you want to preserve more distinct moments.",
            })
            actions.extend(["adapt pacing", "prioritize the strongest available beats"])
        else:
            decision = "proceed"
            confidence = "medium"
    elif target:
        decision = "needs_source_measurement"
        limitations.append({
            "key": "duration_unknown",
            "severity": "unknown",
            "title": "Source duration has not been measured",
            "detail": "Select a source video to measure its duration.",
            "remedy": "Choose a source video; this checklist will update.",
        })

    if semantic_review is not None:
        if semantic_review.compatibility == "fundamental_mismatch" and semantic_review.confidence.value == "high":
            decision = "soft_stop"
            confidence = "high"
            reason = semantic_review.soft_stop_reason or semantic_review.summary
            limitations.append({
                "key": "semantic_fundamental_mismatch",
                "severity": "fundamental_content_gap",
                "title": "The creative objective or an essential requirement is fundamentally mismatched",
                "detail": reason,
                "remedy": "Choose footage with a comparable creative objective or supply the essential scene/action. Villian will not fabricate an uncertain essential match.",
            })
        elif semantic_review.compatibility == "adapt" and decision == "proceed":
            decision = "adapt"
            confidence = semantic_review.confidence.value
            actions.extend(semantic_review.adaptation_recommendations)
        elif semantic_review.compatibility == "uncertain" and decision == "proceed":
            decision = "adapt"
            confidence = semantic_review.confidence.value
            actions.append("Proceed conservatively; semantic compatibility is uncertain and should be reviewed.")
    # Scene setting, objective, actions, and content beats are not reliably
    # available in the present blueprint schema. Keep them explicitly unknown.
    semantic_dimensions = [
        ("creative_objective", blueprint.creative_objective, "Compare the selected source's purpose/format against the reference objective."),
        ("scene_setting", blueprint.scene_setting, "Compare selected-source environment only if scene setting is integral to the creative objective."),
        ("content_beats", blueprint.content_beats, "Compare source coverage against the reference's ordered content beats."),
        ("subject_actions", blueprint.subject_actions, "Check whether source footage contains or can plausibly supply these actions."),
        ("camera_angles", blueprint.camera_angles, "Check available source coverage and generated-shot feasibility for these angles."),
        ("camera_movements", blueprint.camera_movements, "Compare observed source movement with the reference movement."),
        ("visual_realism_notes", blueprint.visual_realism_notes, "Use these reference traits for shot-level quality review."),
    ]
    assessed_status: dict[str, tuple[str, str]] = {}
    if semantic_review is not None:
        if semantic_review.creative_objective_match is not None:
            assessed_status["creative_objective"] = (
                "assessed_match" if semantic_review.creative_objective_match else "assessed_mismatch",
                "AI semantic comparison assessed the creative objective.",
            )
        if semantic_review.scene_setting_is_essential and semantic_review.scene_setting_match is not None:
            assessed_status["scene_setting"] = (
                "assessed_match" if semantic_review.scene_setting_match else "assessed_mismatch",
                "AI semantic comparison assessed an essential scene setting.",
            )
        if semantic_review.content_beat_coverage is not None:
            assessed_status["content_beats"] = (
                "assessed_partial_coverage",
                f"AI estimated reference beat coverage at {semantic_review.content_beat_coverage:.0%}.",
            )
        if semantic_review.essential_action_match is not None:
            assessed_status["subject_actions"] = (
                "assessed_match" if semantic_review.essential_action_match else "assessed_mismatch",
                "AI semantic comparison assessed essential subject/action coverage.",
            )

    unknowns = []
    for key, value, explanation in semantic_dimensions:
        status = "reference_observed_source_unassessed" if value else "unknown"
        details = f"Reference observation: {', '.join(value) if isinstance(value, list) else value}. {explanation}" if value else f"Reference observation for {key.replace('_', ' ')} is unavailable. {explanation}"
        if key in assessed_status:
            status, assessment = assessed_status[key]
            details += " " + assessment
        unknowns.append({"key": key, "status": status, "detail": details})

    notice = (
        "This is a conservative preflight, not a verdict on creative quality. Ordinary capture weaknesses are enhancement targets. "
        "Consent-based AI semantic comparison assessed only the dimensions explicitly reported in its review; all other source-match dimensions remain unknown."
        if semantic_review is not None
        else "This is a conservative preflight, not a verdict on creative quality. Ordinary capture weaknesses are enhancement targets. Semantic scene and action matching remain unassessed without consent-based source-reference analysis."
    )
    return {
        "decision": decision,
        "confidence": confidence,
        "assist_first": True,
        "limitations": limitations,
        "adaptation_actions": actions,
        "unknown_dimensions": unknowns,
        "semantic_review": semantic_review.model_dump(mode="json") if semantic_review is not None else None,
        "notice": notice,
    }
