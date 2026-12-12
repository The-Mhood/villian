from io import BytesIO

from PIL import Image
import pytest
from fastapi.testclient import TestClient

from app.main import app


def test_reference_photo_analysis_is_saved(tmp_path, monkeypatch):
    monkeypatch.setenv("VILLIAN_HOME", str(tmp_path / "local-projects"))
    client = TestClient(app)
    project = client.post("/api/projects", json={"title": "Reference analysis"}).json()

    image_bytes = BytesIO()
    Image.new("RGB", (640, 960), (120, 80, 40)).save(image_bytes, format="JPEG")
    upload = client.post(
        f"/api/projects/{project['id']}/assets",
        data={"media_kind": "photo", "category": "reference"},
        files={"file": ("reference.jpg", image_bytes.getvalue(), "image/jpeg")},
    )
    assert upload.status_code == 201
    asset_id = upload.json()["assets"][0]["id"]

    analyzed = client.post(f"/api/projects/{project['id']}/references/{asset_id}/analyze")
    assert analyzed.status_code == 200
    payload = analyzed.json()
    assert payload["status"] == "ready"
    assert payload["media_kind"] == "photo"
    assert payload["blueprint"]["composition"].startswith("portrait orientation")
    assert payload["blueprint"]["confidence"] == "low"
    assert payload["blueprint"]["limitations"]

    reopened = client.get(f"/api/projects/{project['id']}").json()
    saved_reference = next(item for item in reopened["references"] if item["asset_id"] == asset_id)
    assert saved_reference["blueprint"]["composition"] == payload["blueprint"]["composition"]


def test_reference_analysis_rejects_non_reference_asset(tmp_path, monkeypatch):
    monkeypatch.setenv("VILLIAN_HOME", str(tmp_path / "local-projects"))
    client = TestClient(app)
    project = client.post("/api/projects", json={"title": "Not a reference"}).json()
    upload = client.post(
        f"/api/projects/{project['id']}/assets",
        data={"media_kind": "photo", "category": "media"},
        files={"file": ("photo.jpg", b"not decoded here", "image/jpeg")},
    )
    asset_id = upload.json()["assets"][0]["id"]
    response = client.post(f"/api/projects/{project['id']}/references/{asset_id}/analyze")
    assert response.status_code == 404


def test_remote_vision_requires_explicit_opt_in_and_records_provider(tmp_path, monkeypatch):
    monkeypatch.setenv("VILLIAN_HOME", str(tmp_path / "local-projects"))
    monkeypatch.setattr("app.main.is_configured", lambda: True)
    from app.schemas import PhotoBlueprint, Confidence

    monkeypatch.setattr(
        "app.main.analyze_photo_with_vision",
        lambda path: PhotoBlueprint(
            composition="centered subject with negative space",
            confidence=Confidence.HIGH,
            limitations=["Focal length is visually estimated."],
        ),
    )
    client = TestClient(app)
    project = client.post("/api/projects", json={"title": "Consent flow"}).json()
    image_bytes = BytesIO()
    Image.new("RGB", (480, 640), (100, 110, 120)).save(image_bytes, format="JPEG")
    upload = client.post(
        f"/api/projects/{project['id']}/assets",
        data={"media_kind": "photo", "category": "reference"},
        files={"file": ("ref.jpg", image_bytes.getvalue(), "image/jpeg")},
    )
    asset_id = upload.json()["assets"][0]["id"]

    local_only = client.post(f"/api/projects/{project['id']}/references/{asset_id}/analyze", json={"remote_ai_consent": False})
    assert local_only.status_code == 200
    assert local_only.json()["provider"] == "local-measurements"

    opted_in = client.post(f"/api/projects/{project['id']}/references/{asset_id}/analyze", json={"remote_ai_consent": True})
    assert opted_in.status_code == 200
    assert opted_in.json()["provider"] == "openai-vision"
    assert opted_in.json()["blueprint"]["confidence"] == "high"
    saved = client.get(f"/api/projects/{project['id']}").json()["references"]
    item = next(reference for reference in saved if reference["asset_id"] == asset_id)
    assert item["provider"] == "openai-vision"



def test_video_metadata_normalizes_aspect_and_frame_rate(tmp_path, monkeypatch):
    import json
    from types import SimpleNamespace
    from app.reference_analysis import analyze_video

    video_path = tmp_path / "reference.mp4"
    video_path.write_bytes(b"placeholder")
    monkeypatch.setattr("app.reference_analysis.shutil.which", lambda name: "ffprobe" if name == "ffprobe" else None)
    monkeypatch.setattr(
        "app.reference_analysis.subprocess.run",
        lambda *args, **kwargs: SimpleNamespace(stdout=json.dumps({
            "format": {"duration": "12.5"},
            "streams": [{"width": 1920, "height": 1080, "avg_frame_rate": "30000/1001", "r_frame_rate": "30000/1001"}],
        })),
    )
    blueprint = analyze_video(video_path)
    assert blueprint.aspect_ratio == "16:9"
    assert blueprint.source_frame_rate_fps == pytest.approx(29.97, abs=0.01)
    assert blueprint.target_duration_seconds == 12.5
    assert blueprint.cut_timestamps_seconds == []
    assert blueprint.cut_density is None


def test_video_analysis_extracts_scene_cut_timestamps_when_ffmpeg_available(tmp_path, monkeypatch):
    import json
    from types import SimpleNamespace
    from app.reference_analysis import analyze_video

    video_path = tmp_path / "reference.mp4"
    video_path.write_bytes(b"placeholder")
    monkeypatch.setattr(
        "app.reference_analysis.shutil.which",
        lambda name: "/usr/bin/ffprobe" if name == "ffprobe" else "/usr/bin/ffmpeg" if name == "ffmpeg" else None,
    )

    def fake_run(command, **kwargs):
        if command[0].endswith("ffprobe"):
            return SimpleNamespace(stdout=json.dumps({
                "format": {"duration": "10.0"},
                "streams": [{"width": 1920, "height": 1080, "avg_frame_rate": "30/1"}],
            }), stderr="", returncode=0)
        return SimpleNamespace(
            stdout="",
            stderr="[Parsed_showinfo] pts_time:1.200\\n[Parsed_showinfo] pts_time:4.400\\n[Parsed_showinfo] pts_time:10.000",
            returncode=0,
        )

    monkeypatch.setattr("app.reference_analysis.subprocess.run", fake_run)
    blueprint = analyze_video(video_path)
    assert blueprint.cut_timestamps_seconds == [1.2, 4.4]
    assert blueprint.cut_density == pytest.approx(0.2)

