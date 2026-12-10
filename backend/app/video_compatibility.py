from __future__ import annotations

from typing import Any

from app.schemas import VideoBlueprint


def evaluate_video_compatibility(
    blueprint: VideoBlueprint,
    source_profile: dict[str, Any] | None,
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

    # Scene setting, objective, actions, and content beats are not reliably
    # available in the present blueprint schema. Keep them explicitly unknown.
    unknowns = [
        {"key": "creative_objective", "status": "unknown", "detail": "The current reference blueprint does not expose a validated creative-objective label."},
        {"key": "scene_setting", "status": "unknown", "detail": "Indoor/outdoor and scene-setting semantics are not yet measured by this metadata-only evaluator."},
        {"key": "content_beats", "status": "unknown", "detail": "Distinct subject/action beats require shot-level reference analysis and source inspection."},
    ]

    return {
        "decision": decision,
        "confidence": confidence,
        "assist_first": True,
        "limitations": limitations,
        "adaptation_actions": actions,
        "unknown_dimensions": unknowns,
        "notice": "This is a conservative preflight, not a verdict on creative quality. Ordinary capture weaknesses are enhancement targets. Semantic scene and action matching remain unassessed until shot-level analysis is implemented.",
    }
