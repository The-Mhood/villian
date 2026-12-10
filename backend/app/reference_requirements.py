from __future__ import annotations

from math import floor
from typing import Any

from app.schemas import VideoBlueprint


def build_video_requirements(blueprint: VideoBlueprint, source_profile: dict[str, Any] | None = None) -> dict[str, Any]:
    """Project a reference blueprint into a plain-language, assist-first checklist.

    This is guidance, not a compatibility verdict. Unknown semantic fields remain
    explicitly unknown rather than being inferred from container metadata.
    """
    requirements: list[dict[str, Any]] = []
    target_duration = blueprint.target_duration_seconds
    if target_duration:
        lower = max(1, floor(target_duration * 0.83))
        upper = max(lower, floor(target_duration))
        requirements.append({
            "key": "usable_duration",
            "tier": "recommended",
            "title": "Usable footage duration",
            "expectation": f"Roughly {lower}–{upper} seconds of usable footage",
            "rationale": "This gives the edit room to follow the reference's pacing and content beats. The range is flexible.",
            "source_status": "unknown",
            "villian_can": ["trim", "adapt pacing", "reframe the edit"],
            "user_may_need": ["provide more distinct footage if the reference requires sustained unique content"],
            "confidence": blueprint.confidence.value,
        })

    semantic = [
        ("framing", "Camera framing and shot coverage", "Match the reference's shot scale and framing where observable.", ["reframe", "crop", "propose generated coverage when supported and consented"]),
        ("lens_look", "Camera / lens character", "Aim for a comparable perspective and lens-like visual character; this is an approximation.", ["simulate a lens look", "grade and sharpen within source limits"]),
        ("focus_style", "Focus and depth", "Follow the reference's focus character where discernible.", ["simulate depth or focus effects where supported"]),
        ("depth_of_field", "Depth of field", "Use a comparable subject/background separation when feasible.", ["apply supported depth effects"]),
        ("lighting", "Lighting and atmosphere", "Lighting should feel consistent with the reference, not require identical capture conditions.", ["enhance exposure and color", "use consented generation if capability exists"]),
        ("color_grade", "Color and texture", "Adapt the color palette and finish to the reference.", ["grade color, contrast, saturation, and detail"]),
        ("transition_style", "Cuts and transitions", "Follow the reference's editing rhythm where the available content allows.", ["adapt cuts and transitions"]),
        ("audio_profile", "Audio character", "Audio matching depends on actual audio analysis; stream presence alone is not sound-quality evidence.", ["adjust available audio levels/fades", "offer audio limitations honestly"]),
        ("creative_objective", "Creative objective / format", "The source should support a comparable creative purpose. This is reference analysis, not proof the selected source matches.", ["adapt edit structure and emphasis"]),
        ("scene_setting", "Scene setting", "Use a comparable environment when it is integral to the reference; indoor/outdoor is not a blanket compatibility gate.", ["adapt color and atmosphere", "propose generation only where supported and reviewed"]),
        ("content_beats", "Reference content beats", "These ordered beats describe the reference. Source-footage coverage still needs semantic analysis.", ["prioritize or adapt available beats"]),
        ("subject_actions", "Subject actions", "The actions are reference observations; do not assume they exist in the selected source.", ["adapt the edit around present actions"]),
        ("camera_angles", "Reference camera angles", "Observed angles inform coverage; missing angles may be generated only with capable provider support and continuity review.", ["reframe source", "propose generated coverage when supported and consented"]),
        ("camera_movements", "Camera movement", "Movement is listed only when discernible in sampled frames.", ["stabilize or adapt movement where supported"]),
        ("visual_realism_notes", "Visual continuity and realism", "Use these reference-informed visual traits to guide edit planning and later quality review.", ["match grade and supported visual characteristics"]),
        ("shot_sequence", "Timestamped camera coverage", "Sampled shot observations indicate camera scale, angle, action, and time position; sample times are not exact cut boundaries.", ["use observed shot sequence to inform coverage and edit pacing", "propose missing angles only when provider support and continuity review allow"]),

    ]
    for field, title, expectation, capabilities in semantic:
        value = getattr(blueprint, field, None)
        if value is not None and (bool(value) if isinstance(value, list) else bool(str(value).strip())):
            if isinstance(value, list):
                formatted_parts: list[str] = []
                for part in value:
                    if hasattr(part, "model_dump"):
                        shot = part.model_dump(exclude_none=True)
                        label = f"Shot {shot.get('shot_index', '?')} @ {float(shot.get('sample_time_seconds', 0)):.1f}s"
                        details = [
                            str(shot[key]) for key in (
                                "shot_scale", "camera_angle", "camera_movement", "subject_action",
                                "scene_setting", "lighting_character", "composition_notes", "continuity_notes",
                            ) if shot.get(key)
                        ]
                        formatted_parts.append(label + (": " + ", ".join(details) if details else ""))
                    else:
                        formatted_parts.append(str(part))
                display_value = "; ".join(formatted_parts)
            else:
                display_value = str(value)
            requirements.append({
                "key": field,
                "tier": "helpful",
                "title": title,
                "expectation": display_value,
                "rationale": expectation,
                "source_status": "unknown",
                "villian_can": capabilities,
                "user_may_need": [],
                "confidence": blueprint.confidence.value,
            })

    requirements.extend([
        {
            "key": "capture_quality",
            "tier": "helpful",
            "title": "Capture quality",
            "expectation": "No professional camera or filming skill is required.",
            "rationale": "Villian should enhance imperfect capture where feasible; missing detail cannot always be recovered.",
            "source_status": "enhanceable",
            "villian_can": ["improve exposure, contrast, color, sharpness, and framing within technical limits"],
            "user_may_need": [],
            "confidence": "high",
        },
        {
            "key": "missing_camera_coverage",
            "tier": "helpful",
            "title": "Camera angles and missing coverage",
            "expectation": "The reference's camera coverage is a creative target; you do not need to capture every angle yourself.",
            "rationale": "Villian may adapt existing footage or propose generated shots when a capable provider, consent, and continuity confidence are available.",
            "source_status": "unknown",
            "villian_can": ["reframe existing footage", "propose generated coverage subject to provider support and review"],
            "user_may_need": ["supply real coverage if a generated shot cannot meet realism or continuity requirements"],
            "confidence": "medium",
        },
    ])

    profile = source_profile or {}
    for item in requirements:
        if item["key"] == "usable_duration" and profile.get("duration_seconds") is not None:
            source_duration = float(profile["duration_seconds"])
            item["source_status"] = "present" if source_duration >= floor(target_duration * 0.83) else "needs_review"
            item["source_observation"] = f"{source_duration:.1f} seconds measured"
        if item["key"] == "capture_quality" and profile:
            item["source_status"] = "measured_enhancement_target"
            if profile.get("width") and profile.get("height"):
                item["source_observation"] = f"{profile['width']}×{profile['height']} pixels"

    return {
        "status": "guidance",
        "title": "What your video needs",
        "decision": "not_evaluated",
        "assist_first": True,
        "requirements": requirements,
        "notice": "This checklist is advisory. Camera quality, lighting, framing, and ordinary mismatches are adaptation targets—not automatic rejection reasons. Generated coverage is not guaranteed and will be disclosed.",
    }
