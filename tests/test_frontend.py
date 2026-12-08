"""Check that the web interface is delivered alongside the REST API."""

from fastapi.testclient import TestClient

from studypilot.api import create_app


def test_homepage_serves_studypilot(tmp_path):
    with TestClient(create_app(f"sqlite:///{tmp_path / 'web.db'}")) as client:
        response = client.get("/")
        assert response.status_code == 200
        assert "text/html" in response.headers["content-type"]
        assert 'id="task-form"' in response.text
        assert 'id="generate-plan"' in response.text
        assert '/assets/app.js' in response.text


def test_frontend_assets_are_accessible(tmp_path):
    with TestClient(create_app(f"sqlite:///{tmp_path / 'web.db'}")) as client:
        css = client.get("/assets/style.css")
        script = client.get("/assets/app.js")
        assert css.status_code == 200
        assert "text/css" in css.headers["content-type"]
        assert script.status_code == 200
        assert "javascript" in script.headers["content-type"]
        assert "/api/plan" in script.text
        assert client.get("/assets/missing.js").status_code == 404


def test_frontend_does_not_replace_api(tmp_path):
    with TestClient(create_app(f"sqlite:///{tmp_path / 'web.db'}")) as client:
        assert client.get("/api/health").json()["status"] == "ok"
        assert "/api/plan" in client.get("/openapi.json").json()["paths"]
        assert client.get("/docs").status_code == 200
