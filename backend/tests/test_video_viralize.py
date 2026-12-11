from pathlib import Path
import shutil

from fastapi.testclient import TestClient

from app.main import app
from app.schemas import Confidence, PlannedVideoOperation, VideoBlueprint, VideoEditPlan, VideoQualityReview, SourceReferenceCompatibility, VideoReferenceShot
from app.video_viralize_service import reconcile_shot_coverage


PROFILE = {
    "width": 1280,
    "height": 720,
    "aspect_ratio": "16:9",
    "fps": 30.0,
    "duration_seconds": 4.0,
    "audio_present": True,
    "audio_codec": "aac",
    "video_codec": "h264",
}


def prepare_video_project(client: TestClient, title: str):
    project = client.post("/api/projects", json={"title": title}).json()
    source_upload = client.post(
        f"/api/projects/{project['id']}/assets",
        data={"media_kind": "video", "category": "media"},
        files={"file": ("source.mp4", b"source video bytes", "video/mp4")},
    )
    reference_upload = client.post(
        f"/api/projects/{project['id']}/assets",
        data={"media_kind": "video", "category": "reference"},
        files={"file": ("reference.mp4", b"reference video bytes", "video/mp4")},
    )
    source_id = source_upload.json()["assets"][0]["id"]
    reference_id = next(asset["id"] for asset in reference_upload.json()["assets"] if asset["category"] == "reference")
    return project, source_id, reference_id


def fake_apply_video(source_path: Path, output_path: Path, plan: VideoEditPlan):
    shutil.copyfile(source_path, output_path)
    return {
        "output_decodes": True,
        "source_original_preserved": True,
        "output_resolution": "1280x720",
        "output_duration_seconds": 2.0,
        "output_frame_rate_fps": 30.0,
        "output_audio_present": True,
        "output_file_bytes": output_path.stat().st_size,
    }


def test_video_viralize_endpoint_persists_render_and_restorable_snapshot(tmp_path, monkeypatch):
    monkeypatch.setenv("VILLIAN_HOME", str(tmp_path / "projects"))
    reference_blueprint = VideoBlueprint(aspect_ratio="16:9", source_frame_rate_fps=30.0, target_duration_seconds=2.0, confidence=Confidence.MEDIUM)
    monkeypatch.setattr("app.main.analyze_reference", lambda path, kind: reference_blueprint)
    monkeypatch.setattr("app.video_viralize_service.probe_video", lambda path: dict(PROFILE))
    monkeypatch.setattr("app.main.probe_video", lambda path: dict(PROFILE))
    monkeypatch.setattr(
        "app.video_viralize_service.plan_video_edit",
        lambda *args, **kwargs: VideoEditPlan(
            summary="Trim to the reference duration.",
            operations=[PlannedVideoOperation(operation="trim", start_seconds=0.0, end_seconds=2.0, rationale="Match duration.")],
            provider="local-planner",
        ),
    )
    monkeypatch.setattr("app.video_viralize_service.apply_video_plan", fake_apply_video)

    client = TestClient(app)
    project, source_id, reference_id = prepare_video_project(client, "Video VIRALIZE")
    seeded = client.put(f"/api/projects/{project['id']}", json={"edit_state": {"previous": "manual"}})
    assert seeded.status_code == 200
    analyzed = client.post(f"/api/projects/{project['id']}/references/{reference_id}/analyze")
    assert analyzed.status_code == 200, analyzed.text

    response = client.post(
        f"/api/projects/{project['id']}/viralize/video",
        json={"source_asset_id": source_id, "reference_asset_id": reference_id, "remote_ai_consent": False},
    )
    assert response.status_code == 200, response.text
    result = response.json()
    assert result["status"] == "ready"
    assert result["plan"]["provider"] == "local-planner"
    assert result["quality_checks"]["output_decodes"] is True
    assert result["quality_checks"]["source_original_preserved"] is True

    persisted = client.get(f"/api/projects/{project['id']}").json()
    assert persisted["edit_state"]["mode"] == "viralize"
    snapshot_path = tmp_path / "projects" / project["id"] / "snapshots" / f"{result['snapshot_id']}.json"
    assert snapshot_path.is_file()
    render = client.get(f"/api/projects/{project['id']}/renders/{result['run_id']}")
    assert render.status_code == 200
    assert render.content == b"source video bytes"

    restored = client.post(f"/api/projects/{project['id']}/snapshots/{result['snapshot_id']}/restore")
    assert restored.status_code == 200
    assert restored.json()["edit_state"] == {"previous": "manual"}


def test_video_agent_quality_loop_requests_one_targeted_revision(tmp_path, monkeypatch):
    monkeypatch.setenv("VILLIAN_HOME", str(tmp_path / "projects"))
    reference_blueprint = VideoBlueprint(aspect_ratio="16:9", target_duration_seconds=2.0, confidence=Confidence.MEDIUM, shot_sequence=[VideoReferenceShot(shot_index=1, sample_time_seconds=1.0, confidence=Confidence.HIGH)])
    monkeypatch.setattr("app.main.analyze_reference", lambda path, kind: reference_blueprint)
    monkeypatch.setattr("app.video_viralize_service.probe_video", lambda path: dict(PROFILE))
    monkeypatch.setattr("app.main.probe_video", lambda path: dict(PROFILE))
    monkeypatch.setattr("app.main.is_configured", lambda: True)
    monkeypatch.setattr("app.main.analyze_video_with_vision", lambda _path: reference_blueprint)
    monkeypatch.setattr("app.main.compare_video_blueprints_with_vision", lambda _reference, _source: SourceReferenceCompatibility(compatibility="compatible", confidence="high", summary="The source and reference objectives are comparable."))
    planner_feedback = []

    def fake_plan(source_path, reference, remote_ai_consent, revision_feedback=None, previous_plan=None):
        planner_feedback.append(revision_feedback)
        return VideoEditPlan(
            summary="Conservative AI-directed video trim.",
            operations=[PlannedVideoOperation(operation="trim", start_seconds=0.0, end_seconds=2.0, rationale="Match reference duration.")],
            provider="openai-agent",
            shot_coverage=[{"reference_shot_index": 1, "reference_time_seconds": 1.0 if len(planner_feedback) == 1 else 1.8, "coverage": "source_match_possible", "suggested_source_time_seconds": 1.5, "rationale": "Candidate match."}],
        )

    reviews = iter([
        VideoQualityReview(passed=False, visual_consistency_score=0.6, plan_adherence_score=0.6, motion_consistency=False, audio_stream_retained=True, artifact_flags=["Cut feels abrupt."], summary="The trim creates an abrupt cut.", revision_instructions="Adjust the trim slightly to avoid the abrupt cut."),
        VideoQualityReview(passed=True, visual_consistency_score=0.9, plan_adherence_score=0.9, motion_consistency=True, audio_stream_retained=True, summary="The revised cut is coherent and follows the plan."),
    ])
    monkeypatch.setattr("app.video_viralize_service.plan_video_edit", fake_plan)
    monkeypatch.setattr("app.video_viralize_service.review_video_quality", lambda *args: next(reviews))
    monkeypatch.setattr("app.video_viralize_service.apply_video_plan", fake_apply_video)

    client = TestClient(app)
    project, source_id, reference_id = prepare_video_project(client, "Video QC revision")
    analyzed = client.post(f"/api/projects/{project['id']}/references/{reference_id}/analyze")
    assert analyzed.status_code == 200, analyzed.text

    response = client.post(
        f"/api/projects/{project['id']}/viralize/video",
        json={"source_asset_id": source_id, "reference_asset_id": reference_id, "remote_ai_consent": True},
    )
    assert response.status_code == 200, response.text
    result = response.json()
    assert result["plan"]["provider"] == "openai-agent"
    assert result["quality_review"]["passed"] is True
    assert result["quality_checks"]["ai_revision_attempts"] == 1
    assert len(planner_feedback) == 2
    assert planner_feedback[1] is not None
    final_shot = result["plan"]["shot_coverage"][0]
    assert final_shot["reference_time_seconds"] == 1.0
    assert final_shot["coverage"] == "uncertain"
    assert final_shot["suggested_source_time_seconds"] is None


def test_reconcile_shot_coverage_fills_missing_and_rejects_out_of_range_source_time():
    reference = VideoBlueprint(
        shot_sequence=[
            VideoReferenceShot(shot_index=1, sample_time_seconds=1.25, confidence=Confidence.HIGH),
            VideoReferenceShot(shot_index=2, sample_time_seconds=3.5, confidence=Confidence.HIGH),
        ]
    )
    plan = VideoEditPlan(
        summary="Shot coverage report",
        operations=[],
        provider="openai-agent",
        shot_coverage=[
            {
                "reference_shot_index": 1,
                "reference_time_seconds": 1.25,
                "coverage": "source_match_possible",
                "suggested_source_time_seconds": 7.0,
                "rationale": "Potential match",
            }
        ],
    )
    reconciled = reconcile_shot_coverage(plan, reference, source_duration_seconds=4.0)
    assert len(reconciled.shot_coverage) == 2
    assert reconciled.shot_coverage[0].coverage == "uncertain"
    assert reconciled.shot_coverage[0].suggested_source_time_seconds is None
    assert reconciled.shot_coverage[1].reference_shot_index == 2
    assert reconciled.shot_coverage[1].coverage == "uncertain"
    assert "missing" in reconciled.shot_coverage[1].rationale


def test_reconcile_shot_coverage_corrects_timestamp_mismatch_to_uncertain():
    reference = VideoBlueprint(
        shot_sequence=[VideoReferenceShot(shot_index=1, sample_time_seconds=2.0)]
    )
    plan = VideoEditPlan(
        summary="Shot coverage report",
        operations=[],
        provider="openai-agent",
        shot_coverage=[
            {
                "reference_shot_index": 1,
                "reference_time_seconds": 2.8,
                "coverage": "adaptation_needed",
                "suggested_source_time_seconds": 1.0,
                "rationale": "Potential match",
            }
        ],
    )
    reconciled = reconcile_shot_coverage(plan, reference, source_duration_seconds=4.0)
    shot = reconciled.shot_coverage[0]
    assert shot.reference_time_seconds == 2.0
    assert shot.coverage == "uncertain"
    assert shot.suggested_source_time_seconds is None


def test_reconcile_shot_coverage_rejects_match_outside_selected_trim_window():
    reference = VideoBlueprint(
        shot_sequence=[VideoReferenceShot(shot_index=1, sample_time_seconds=1.0)]
    )
    plan = VideoEditPlan(
        summary="Trimmed edit coverage",
        operations=[
            PlannedVideoOperation(
                operation="trim",
                start_seconds=1.0,
                end_seconds=3.0,
                rationale="Select the intended source segment.",
            )
        ],
        provider="openai-agent",
        shot_coverage=[
            {
                "reference_shot_index": 1,
                "reference_time_seconds": 1.0,
                "coverage": "source_match_possible",
                "suggested_source_time_seconds": 0.5,
                "rationale": "Potential match before selected segment.",
            }
        ],
    )

    reconciled = reconcile_shot_coverage(plan, reference, source_duration_seconds=4.0)
    shot = reconciled.shot_coverage[0]
    assert shot.coverage == "uncertain"
    assert shot.suggested_source_time_seconds is None
    assert "selected trim window" in shot.rationale


def test_reconcile_shot_coverage_rejects_exclusive_trim_end_timestamp():
    reference = VideoBlueprint(
        shot_sequence=[VideoReferenceShot(shot_index=1, sample_time_seconds=1.0)]
    )
    plan = VideoEditPlan(
        summary="Trim boundary coverage",
        operations=[
            PlannedVideoOperation(
                operation="trim",
                start_seconds=1.0,
                end_seconds=3.0,
                rationale="Select a source segment.",
            )
        ],
        provider="openai-agent",
        shot_coverage=[
            {
                "reference_shot_index": 1,
                "reference_time_seconds": 1.0,
                "coverage": "source_match_possible",
                "suggested_source_time_seconds": 3.0,
                "rationale": "Candidate lands at trim end.",
            }
        ],
    )

    reconciled = reconcile_shot_coverage(plan, reference, source_duration_seconds=4.0)
    shot = reconciled.shot_coverage[0]
    assert shot.coverage == "uncertain"
    assert shot.suggested_source_time_seconds is None
    assert "selected trim window" in shot.rationale
