from fastapi.testclient import TestClient

from app.main import app


def test_tauri_macos_origin_is_allowed_for_local_api_preflight():
    client = TestClient(app)
    response = client.options(
        "/api/projects",
        headers={
            "Origin": "tauri://localhost",
            "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": "content-type",
        },
    )
    assert response.status_code == 200
    assert response.headers["access-control-allow-origin"] == "tauri://localhost"


def test_untrusted_origin_is_not_allowed_by_local_api_cors():
    client = TestClient(app)
    response = client.options(
        "/api/projects",
        headers={
            "Origin": "https://untrusted.example",
            "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": "content-type",
        },
    )
    assert response.status_code == 400
    assert "access-control-allow-origin" not in response.headers


def test_nextjs_local_web_origins_are_allowed_for_api_preflight():
    client = TestClient(app)
    for origin in ("http://localhost:3000", "http://127.0.0.1:3000", "http://localhost:3010", "http://127.0.0.1:3010"):
        response = client.options(
            "/api/projects",
            headers={
                "Origin": origin,
                "Access-Control-Request-Method": "POST",
                "Access-Control-Request-Headers": "content-type",
            },
        )
        assert response.status_code == 200
        assert response.headers["access-control-allow-origin"] == origin
