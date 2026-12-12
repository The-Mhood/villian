from pathlib import Path
import shutil

from fastapi.testclient import TestClient
from PIL import Image

from app.main import app


VIDEO_PROFILE = {
    "width": 1280,
    "height": 720,
    "aspect_ratio": "16:9",
    "fps": 30.0,
    "duration_seconds": 4.0,
    "audio_present": True,
    "audio_codec": "aac",
    "video_codec": "h264",
}


def test_manual_photo_reapplies_from_stable_base_and_restores_snapshot(tmp_path, monkeypatch):
    monkeypatch.setenv("VILLIAN_HOME", str(tmp_path / "projects"))
    client = TestClient(app)
    project = client.post("/api/projects", json={"title": "Manual photo"}).json()
    source_image = Image.new("RGB", (120, 80), (80, 90, 100))
    source_path_buffer = tmp_path / "source.png"
    source_image.save(source_path_buffer, format="PNG")
    source_bytes = source_path_buffer.read_bytes()
    upload = client.post(
        f"/api/projects/{project['id']}/assets",
        data={"media_kind": "photo", "category": "media"},
        files={"file": ("source.png", source_bytes, "image/png")},
    )
    source_id = upload.json()["assets"][0]["id"]

    project_dir = tmp_path / "projects" / project["id"]
    base_path = project_dir / "renders" / "base.png"
    base_path.parent.mkdir(parents=True, exist_ok=True)
    Image.new("RGB", (120, 80), (150, 130, 110)).save(base_path, format="PNG")
    seeded_state = {"mode": "viralize", "source_asset_id": source_id, "output_path": "renders/base.png", "run_id": "base-run"}
    seeded = client.put(f"/api/projects/{project['id']}", json={"edit_state": seeded_state})
    assert seeded.status_code == 200

    first = client.post(
        f"/api/projects/{project['id']}/manual/photo",
        json={"source_asset_id": source_id, "operations": [
            {"operation": "exposure", "stops": 0.25, "rationale": "Manual exposure slider.", "confidence": "high"},
            {"operation": "contrast", "factor": 1.1, "rationale": "Manual contrast slider.", "confidence": "high"},
        ]},
    )
    assert first.status_code == 200, first.text
    first_state = first.json()["edit_state"]
    assert first_state["mode"] == "manual-photo"
    assert first_state["base_output_path"] == "renders/base.png"
    assert first.json()["quality_checks"]["source_asset_preserved"] is True

    second = client.post(
        f"/api/projects/{project['id']}/manual/photo",
        json={"source_asset_id": source_id, "operations": [
            {"operation": "contrast", "factor": 1.2, "rationale": "Replace contrast setting.", "confidence": "high"},
        ]},
    )
    assert second.status_code == 200, second.text
    assert second.json()["edit_state"]["base_output_path"] == "renders/base.png"
    assert base_path.is_file()
    assert client.get(f"/api/projects/{project['id']}/assets/{source_id}").content == source_bytes

    restored = client.post(f"/api/projects/{project['id']}/snapshots/{second.json()['snapshot_id']}/restore")
    assert restored.status_code == 200
    assert restored.json()["edit_state"]["output_path"] == first_state["output_path"]


def test_manual_video_endpoint_uses_stable_base_and_recovery_snapshot(tmp_path, monkeypatch):
    monkeypatch.setenv("VILLIAN_HOME", str(tmp_path / "projects"))
    monkeypatch.setattr("app.manual_edit_service.probe_video", lambda path: dict(VIDEO_PROFILE))

    def fake_apply(source_path: Path, output_path: Path, plan):
        shutil.copyfile(source_path, output_path)
        return {
            "output_decodes": True,
            "source_original_preserved": True,
            "output_resolution": "1280x720",
            "output_duration_seconds": 4.0,
            "output_frame_rate_fps": 30.0,
            "output_audio_present": True,
            "output_file_bytes": output_path.stat().st_size,
        }

    monkeypatch.setattr("app.manual_edit_service.apply_video_plan", fake_apply)
    client = TestClient(app)
    project = client.post("/api/projects", json={"title": "Manual video"}).json()
    source_bytes = b"source video bytes"
    upload = client.post(
        f"/api/projects/{project['id']}/assets",
        data={"media_kind": "video", "category": "media"},
        files={"file": ("source.mp4", source_bytes, "video/mp4")},
    )
    source_id = upload.json()["assets"][0]["id"]

    project_dir = tmp_path / "projects" / project["id"]
    base_path = project_dir / "renders" / "base.mp4"
    base_path.parent.mkdir(parents=True, exist_ok=True)
    base_path.write_bytes(b"base VIRALIZE video")
    seeded_state = {"mode": "viralize", "source_asset_id": source_id, "output_path": "renders/base.mp4", "run_id": "base-run"}
    seeded = client.put(f"/api/projects/{project['id']}", json={"edit_state": seeded_state})
    assert seeded.status_code == 200

    result = client.post(
        f"/api/projects/{project['id']}/manual/video",
        json={"source_asset_id": source_id, "operations": [
            {"operation": "contrast", "factor": 1.1, "rationale": "Manual contrast slider.", "confidence": "high"},
            {"operation": "audio_volume", "volume_factor": 0.8, "rationale": "Manual volume slider.", "confidence": "high"},
        ]},
    )
    assert result.status_code == 200, result.text
    state = result.json()["edit_state"]
    assert state["mode"] == "manual-video"
    assert state["base_output_path"] == "renders/base.mp4"
    assert result.json()["quality_checks"]["source_asset_preserved"] is True
    assert client.get(f"/api/projects/{project['id']}/assets/{source_id}").content == source_bytes

    restored = client.post(f"/api/projects/{project['id']}/snapshots/{result.json()['snapshot_id']}/restore")
    assert restored.status_code == 200
    assert restored.json()["edit_state"] == seeded_state



def test_video_asset_profile_uses_current_stable_edit_base(tmp_path, monkeypatch):
    monkeypatch.setenv("VILLIAN_HOME", str(tmp_path / "projects"))
    probed_paths = []
    monkeypatch.setattr("app.main.probe_video", lambda path: (probed_paths.append(path) or dict(VIDEO_PROFILE, duration_seconds=2.75)))
    client = TestClient(app)
    project = client.post("/api/projects", json={"title": "Video profile"}).json()
    upload = client.post(
        f"/api/projects/{project['id']}/assets",
        data={"media_kind": "video", "category": "media"},
        files={"file": ("source.mp4", b"source bytes", "video/mp4")},
    )
    source_id = upload.json()["assets"][0]["id"]
    project_dir = tmp_path / "projects" / project["id"]
    base_path = project_dir / "renders" / "current.mp4"
    base_path.parent.mkdir(parents=True, exist_ok=True)
    base_path.write_bytes(b"current edited base")
    state = {"mode": "viralize", "source_asset_id": source_id, "output_path": "renders/current.mp4", "run_id": "current"}
    seeded = client.put(f"/api/projects/{project['id']}", json={"edit_state": state})
    assert seeded.status_code == 200

    response = client.get(f"/api/projects/{project['id']}/assets/{source_id}/profile")
    assert response.status_code == 200, response.text
    assert response.json()["profile"]["duration_seconds"] == 2.75
    assert probed_paths[0] == base_path


def test_multi_clip_timeline_route_resolves_project_assets_and_persists_state(tmp_path, monkeypatch):
    from app.schemas import ManualEditResponse

    monkeypatch.setenv("VILLIAN_HOME", str(tmp_path / "projects"))
    captured = {}
    client = TestClient(app)
    project = client.post("/api/projects", json={"title": "Timeline render"}).json()

    asset_ids = []
    for filename in ("first.mp4", "second.mp4"):
        upload = client.post(
            f"/api/projects/{project['id']}/assets",
            data={"media_kind": "video", "category": "media"},
            files={"file": (filename, b"video fixture bytes", "video/mp4")},
        )
        assert upload.status_code == 201
        asset_ids.append(upload.json()["assets"][-1]["id"])

    run_id = "b" * 32
    snapshot_id = "c" * 32
    fake_result = ManualEditResponse(
        status="ready",
        run_id=run_id,
        snapshot_id=snapshot_id,
        output_url=f"/api/projects/{project['id']}/renders/{run_id}",
        edit_state={"mode": "timeline", "run_id": run_id, "snapshot_id": snapshot_id, "timeline_clips": []},
        quality_checks={"output_decodes": True, "source_original_preserved": True},
        message="mock timeline render succeeded",
    )

    def fake_render(project_id, project_directory, current_edit_state, clips, progress_callback=None, cancel_event=None):
        captured["project_id"] = project_id
        captured["paths"] = [path for _, path, _ in clips]
        captured["clips"] = [clip.model_dump() for clip, _, _ in clips]
        if progress_callback:
            progress_callback(52.0, "rendering")
        return fake_result

    monkeypatch.setattr("app.main.render_multi_clip_timeline", fake_render)
    response = client.post(
        f"/api/projects/{project['id']}/timeline/render",
        json={"clips": [
            {"clip_id": "a" * 32, "asset_id": asset_ids[1], "start_seconds": 1.0, "end_seconds": 3.0},
            {"clip_id": "d" * 32, "asset_id": asset_ids[0], "start_seconds": 0.25, "end_seconds": 2.25},
        ]},
    )
    assert response.status_code == 202, response.text
    job_id = response.json()["job_id"]
    assert response.json()["status"] in {"queued", "running", "completed"}
    import time
    final_job = None
    for _ in range(100):
        status_response = client.get(f"/api/projects/{project['id']}/timeline/jobs/{job_id}")
        assert status_response.status_code == 200
        final_job = status_response.json()
        if final_job["status"] in {"completed", "failed", "cancelled"}:
            break
        time.sleep(0.01)
    assert final_job is not None and final_job["status"] == "completed", final_job
    assert final_job["result"]["run_id"] == run_id
    assert captured["project_id"] == project["id"]
    assert len(captured["paths"]) == 2
    assert captured["clips"][0]["asset_id"] == asset_ids[1]
    assert captured["clips"][1]["asset_id"] == asset_ids[0]
    saved = client.get(f"/api/projects/{project['id']}").json()
    assert saved["edit_state"]["mode"] == "timeline"
    assert saved["edit_state"]["snapshot_id"] == snapshot_id


def test_multi_clip_timeline_rejects_non_positive_segment_range(tmp_path, monkeypatch):
    monkeypatch.setenv("VILLIAN_HOME", str(tmp_path / "projects"))
    client = TestClient(app)
    project = client.post("/api/projects", json={"title": "Invalid timeline"}).json()
    response = client.post(
        f"/api/projects/{project['id']}/timeline/render",
        json={"clips": [{"clip_id": "a" * 32, "asset_id": "b" * 32, "start_seconds": 2.0, "end_seconds": 2.0}]},
    )
    assert response.status_code == 422


def test_multi_clip_renderer_builds_ordered_concat_and_checks_output(tmp_path, monkeypatch):
    from app.manual_edit_service import render_multi_clip_timeline
    from app.schemas import TimelineClip

    project_dir = tmp_path / "project"
    project_dir.mkdir()
    first_path = project_dir / "first.mp4"
    second_path = project_dir / "second.mp4"
    first_path.write_bytes(b"immutable first source")
    second_path.write_bytes(b"immutable second source")
    profile = dict(VIDEO_PROFILE, duration_seconds=4.0)
    rendered_profile = dict(VIDEO_PROFILE, duration_seconds=3.5)
    probe_calls = []
    monkeypatch.setattr(
        "app.manual_edit_service.probe_video",
        lambda path: (probe_calls.append(path) or rendered_profile if path.name.endswith(".tmp.mp4") else profile),
    )
    import app.manual_edit_service as manual_service
    monkeypatch.setattr(manual_service.shutil, "which", lambda name: "ffmpeg")
    command_capture = {}

    import io
    class FakeProcess:
        def __init__(self, command, **kwargs):
            self.command = command
            self.stdout = io.StringIO("out_time=00:00:03.500000\nprogress=end\n")
            self.stderr = io.StringIO("")
            self.returncode = 0
            if command[-1].endswith(".tmp.mp4"):
                command_capture["render"] = command
                Path(command[-1]).write_bytes(b"rendered mp4 fixture")
            else:
                command_capture["decode"] = command
        def poll(self):
            return self.returncode
        def wait(self, timeout=None):
            return self.returncode
        def terminate(self):
            self.returncode = -15
        def kill(self):
            self.returncode = -9

    monkeypatch.setattr(manual_service.subprocess, "Popen", FakeProcess)
    clips = [
        (TimelineClip(clip_id="a" * 32, asset_id="1" * 32, start_seconds=0.5, end_seconds=2.0), first_path, "assets/originals/first.mp4"),
        (TimelineClip(clip_id="b" * 32, asset_id="2" * 32, start_seconds=1.0, end_seconds=3.0), second_path, "assets/originals/second.mp4"),
    ]
    progress = []
    result = render_multi_clip_timeline("project-id", project_dir, {"mode": "manual-video"}, clips, progress_callback=lambda percent, stage: progress.append((percent, stage)))
    filter_graph = command_capture["render"][command_capture["render"].index("-filter_complex") + 1]
    assert "trim=start=0.500:end=2.000" in filter_graph
    assert "trim=start=1.000:end=3.000" in filter_graph
    assert "concat=n=2:v=1:a=1" in filter_graph
    assert result.quality_checks["output_decodes"] is True
    assert result.quality_checks["source_original_preserved"] is True
    assert result.quality_checks["output_duration_seconds"] == 3.5
    assert any(stage == "rendering" and percent > 5 for percent, stage in progress)
    assert any(stage == "verifying" and percent > 86 for percent, stage in progress)
    assert (project_dir / result.edit_state["output_path"]).read_bytes() == b"rendered mp4 fixture"
    assert first_path.read_bytes() == b"immutable first source"
    assert second_path.read_bytes() == b"immutable second source"


def test_multi_clip_filter_graph_synthesizes_silence_for_mixed_audio_layouts(tmp_path):
    from app.manual_edit_service import _build_multi_clip_filter_graph
    from app.schemas import TimelineClip

    first = tmp_path / "with-audio.mp4"
    second = tmp_path / "silent.mp4"
    clips = [
        (TimelineClip(clip_id="a" * 32, asset_id="1" * 32, start_seconds=0.5, end_seconds=2.0), first, "first.mp4"),
        (TimelineClip(clip_id="b" * 32, asset_id="2" * 32, start_seconds=1.0, end_seconds=3.5), second, "second.mp4"),
    ]
    profiles = [
        dict(VIDEO_PROFILE, duration_seconds=4.0, audio_present=True),
        dict(VIDEO_PROFILE, duration_seconds=4.0, audio_present=False),
    ]

    filter_graph = _build_multi_clip_filter_graph(clips, profiles, 1280, 720, 24.0, audio_present=True)

    assert "[0:a:0]atrim=start=0.500:end=2.000" in filter_graph
    assert "anullsrc=r=48000:cl=stereo:d=2.500" in filter_graph
    assert "[a1]" in filter_graph
    assert "concat=n=2:v=1:a=1[vout][aout]" in filter_graph


def test_multi_clip_renderer_rejects_segment_end_beyond_source_duration(tmp_path, monkeypatch):
    from app.manual_edit_service import render_multi_clip_timeline
    from app.schemas import TimelineClip
    import pytest

    project_dir = tmp_path / "project"
    project_dir.mkdir()
    source = project_dir / "source.mp4"
    source.write_bytes(b"source fixture")
    monkeypatch.setattr("app.manual_edit_service.probe_video", lambda path: dict(VIDEO_PROFILE, duration_seconds=4.0))
    clips = [
        (TimelineClip(clip_id="a" * 32, asset_id="1" * 32, start_seconds=0, end_seconds=4.5), source, "source.mp4"),
    ]
    with pytest.raises(ValueError, match="exceeds its source duration"):
        render_multi_clip_timeline("project-id", project_dir, {}, clips)
    assert not (project_dir / "snapshots").exists()


def test_timeline_render_job_cancellation_preserves_project_state(tmp_path, monkeypatch):
    import threading
    import time
    from app.manual_edit_service import TimelineRenderCancelled

    monkeypatch.setenv("VILLIAN_HOME", str(tmp_path / "projects"))
    client = TestClient(app)
    project = client.post("/api/projects", json={"title": "Cancel timeline"}).json()
    upload = client.post(
        f"/api/projects/{project['id']}/assets",
        data={"media_kind": "video", "category": "media"},
        files={"file": ("source.mp4", b"source bytes", "video/mp4")},
    )
    assert upload.status_code == 201
    source_id = upload.json()["assets"][-1]["id"]
    original_state = client.get(f"/api/projects/{project['id']}").json()["edit_state"]
    started = threading.Event()

    def fake_render(project_id, project_directory, current_edit_state, clips, progress_callback=None, cancel_event=None):
        started.set()
        if progress_callback:
            progress_callback(20.0, "rendering")
        assert cancel_event is not None
        cancel_event.wait(timeout=2)
        raise TimelineRenderCancelled("Timeline render cancelled by user.")

    monkeypatch.setattr("app.main.render_multi_clip_timeline", fake_render)
    response = client.post(
        f"/api/projects/{project['id']}/timeline/render",
        json={"clips": [{"clip_id": "a" * 32, "asset_id": source_id, "start_seconds": 0, "end_seconds": 1.5}]},
    )
    assert response.status_code == 202, response.text
    job_id = response.json()["job_id"]
    assert started.wait(timeout=1)
    cancel_response = client.post(f"/api/projects/{project['id']}/timeline/jobs/{job_id}/cancel")
    assert cancel_response.status_code == 200
    assert cancel_response.json()["status"] in {"cancelling", "cancelled"}

    final_job = None
    for _ in range(100):
        final_job = client.get(f"/api/projects/{project['id']}/timeline/jobs/{job_id}").json()
        if final_job["status"] in {"completed", "failed", "cancelled"}:
            break
        time.sleep(0.01)
    assert final_job is not None and final_job["status"] == "cancelled", final_job
    assert client.get(f"/api/projects/{project['id']}").json()["edit_state"] == original_state


def test_multi_clip_ffmpeg_progress_runner_cancels_and_removes_partial_output(tmp_path, monkeypatch):
    import io
    import threading
    import pytest
    import app.manual_edit_service as manual_service
    from app.manual_edit_service import TimelineRenderCancelled, render_multi_clip_timeline
    from app.schemas import TimelineClip

    project_dir = tmp_path / "project"
    project_dir.mkdir()
    source = project_dir / "source.mp4"
    source.write_bytes(b"immutable source")
    monkeypatch.setattr(manual_service, "probe_video", lambda path: dict(VIDEO_PROFILE, duration_seconds=4.0))
    monkeypatch.setattr(manual_service.shutil, "which", lambda name: "ffmpeg")
    cancel_event = threading.Event()

    class FakeProcess:
        def __init__(self, command, **kwargs):
            self.stdout = io.StringIO("out_time=00:00:00.500000\n")
            self.stderr = io.StringIO("")
            self.returncode = None
            if command[-1].endswith(".tmp.mp4"):
                Path(command[-1]).write_bytes(b"partial output")
        def poll(self):
            return self.returncode
        def wait(self, timeout=None):
            return self.returncode
        def terminate(self):
            self.returncode = -15
        def kill(self):
            self.returncode = -9

    monkeypatch.setattr(manual_service.subprocess, "Popen", FakeProcess)
    clip = TimelineClip(clip_id="a" * 32, asset_id="1" * 32, start_seconds=0.5, end_seconds=2.0)
    progress = []

    def on_progress(percent, stage):
        progress.append((percent, stage))
        if stage == "rendering" and percent > 5:
            cancel_event.set()

    with pytest.raises(TimelineRenderCancelled):
        render_multi_clip_timeline(
            "project-id",
            project_dir,
            {},
            [(clip, source, "source.mp4")],
            progress_callback=on_progress,
            cancel_event=cancel_event,
        )
    assert cancel_event.is_set()
    assert any(percent > 5 for percent, stage in progress if stage == "rendering")
    assert list((project_dir / "renders").glob("*.mp4")) == []
    assert list((project_dir / "renders").glob("*.tmp.mp4")) == []
    assert source.read_bytes() == b"immutable source"


def test_multi_clip_filter_graph_applies_clip_audio_volume_fades_and_video_fade(tmp_path):
    from app.manual_edit_service import _build_multi_clip_filter_graph
    from app.schemas import TimelineClip

    clip = TimelineClip(
        clip_id="a" * 32,
        asset_id="1" * 32,
        start_seconds=0.5,
        end_seconds=3.5,
        audio_volume_factor=0.65,
        audio_fade_in_seconds=0.4,
        audio_fade_out_seconds=0.6,
        video_fade_out_seconds=0.75,
    )
    profile = dict(VIDEO_PROFILE, duration_seconds=4.0, audio_present=True)
    graph = _build_multi_clip_filter_graph([(clip, tmp_path / "clip.mp4", "clip.mp4")], [profile], 1280, 720, 30.0, True)

    assert "volume=0.650" in graph
    assert "afade=t=in:st=0:d=0.400" in graph
    assert "afade=t=out:st=2.400:d=0.600" in graph
    assert "fade=t=out:st=2.250:d=0.750:color=black" in graph
    assert "concat=n=1:v=1:a=1" in graph


def test_timeline_clip_rejects_fade_longer_than_segment():
    import pytest
    from pydantic import ValidationError
    from app.schemas import TimelineClip

    with pytest.raises(ValidationError, match="durations cannot exceed"):
        TimelineClip(
            clip_id="a" * 32,
            asset_id="1" * 32,
            start_seconds=0,
            end_seconds=1,
            audio_fade_in_seconds=1.5,
        )


def test_multi_clip_filter_graph_builds_video_and_audio_crossfades(tmp_path):
    from app.manual_edit_service import _build_multi_clip_filter_graph
    from app.schemas import TimelineClip

    clips = [
        (TimelineClip(clip_id="a" * 32, asset_id="1" * 32, start_seconds=0, end_seconds=3, transition_out="crossfade", transition_duration_seconds=0.75), tmp_path / "one.mp4", "one.mp4"),
        (TimelineClip(clip_id="b" * 32, asset_id="2" * 32, start_seconds=0, end_seconds=2), tmp_path / "two.mp4", "two.mp4"),
    ]
    profiles = [dict(VIDEO_PROFILE, duration_seconds=3.0, audio_present=True), dict(VIDEO_PROFILE, duration_seconds=2.0, audio_present=True)]

    graph = _build_multi_clip_filter_graph(clips, profiles, 1280, 720, 30.0, True)

    assert "[v0][v1]xfade=transition=fade:duration=0.750:offset=2.250[vx1]" in graph
    assert "[a0][a1]acrossfade=d=0.750:c1=tri:c2=tri[ax1]" in graph
    assert "[vx1]null[vout]" in graph
    assert "[ax1]anull[aout]" in graph


def test_timeline_clip_crossfade_requires_positive_duration():
    import pytest
    from pydantic import ValidationError
    from app.schemas import TimelineClip

    with pytest.raises(ValidationError, match="positive duration"):
        TimelineClip(
            clip_id="a" * 32,
            asset_id="1" * 32,
            start_seconds=0,
            end_seconds=2,
            transition_out="crossfade",
        )


def test_timeline_renderer_rejects_crossfade_longer_than_next_clip(tmp_path, monkeypatch):
    import pytest
    from app.manual_edit_service import render_multi_clip_timeline
    from app.schemas import TimelineClip

    project_dir = tmp_path / "project"
    project_dir.mkdir()
    first = project_dir / "first.mp4"
    second = project_dir / "second.mp4"
    first.write_bytes(b"first fixture")
    second.write_bytes(b"second fixture")
    monkeypatch.setattr("app.manual_edit_service.probe_video", lambda path: dict(VIDEO_PROFILE, duration_seconds=4.0))
    clips = [
        (TimelineClip(clip_id="a" * 32, asset_id="1" * 32, start_seconds=0, end_seconds=3, transition_out="crossfade", transition_duration_seconds=0.75), first, "first.mp4"),
        (TimelineClip(clip_id="b" * 32, asset_id="2" * 32, start_seconds=0, end_seconds=0.5), second, "second.mp4"),
    ]

    with pytest.raises(ValueError, match="next clip's segment duration"):
        render_multi_clip_timeline("project-id", project_dir, {}, clips)
    assert not (project_dir / "snapshots").exists()
