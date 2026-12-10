from fastapi.testclient import TestClient

from app.main import app


def test_video_generation_capabilities_endpoint_reports_placeholder_truthfully():
    response = TestClient(app).get("/api/video-generation/capabilities")

    assert response.status_code == 200
    payload = response.json()
    assert payload["provider_id"] == "placeholder"
    assert payload["configured"] is False
    assert payload["supports_video_to_video"] is False
    assert any("No video is generated" in note for note in payload["notes"])
