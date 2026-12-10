from fastapi.testclient import TestClient
from app.main import app

def test_local_project_routes(tmp_path, monkeypatch):
    monkeypatch.setenv("VILLIAN_HOME", str(tmp_path / "local-projects"))
    client = TestClient(app)
    response = client.post("/api/projects", json={"title": "Portrait test"})
    assert response.status_code == 201
    project_id = response.json()["id"]
    assert client.get("/api/projects").json()[0]["title"] == "Portrait test"
    updated = client.put(f"/api/projects/{project_id}", json={"edit_state": {"zoom": 1.2}})
    assert updated.status_code == 200
    assert updated.json()["edit_state"]["zoom"] == 1.2
    assert client.delete(f"/api/projects/{project_id}").status_code == 204
