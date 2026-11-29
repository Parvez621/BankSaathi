import hashlib
import sqlite3

import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import create_app


@pytest.fixture
def settings(tmp_path):
    return Settings(database_path=tmp_path / "test.sqlite3", _env_file=None)


@pytest.fixture
def client(settings):
    with TestClient(create_app(settings)) as test_client:
        yield test_client


def create(client, workflow_id="deposit-slip-demo", language="hi", **extra):
    response = client.post(
        "/api/sessions", json={"workflow_id": workflow_id, "language": language, **extra}
    )
    assert response.status_code == 201, response.text
    body = response.json()
    return body, {"Authorization": f"Bearer {body['session_token']}"}


def test_ownership_and_restart(settings):
    with TestClient(create_app(settings)) as client:
        session, headers = create(client)
        _, other_headers = create(client)
    url = f"/api/sessions/{session['session_id']}"
    with TestClient(create_app(settings)) as client:
        assert client.get(url).status_code == 401
        assert client.get(url, headers=other_headers).status_code == 404
        assert client.get("/api/sessions/invalid", headers=headers).status_code == 422
        result = client.get(url, headers=headers)
        assert result.status_code == 200
        assert "session_token" not in result.json()
        assert result.json()["session_id"] == session["session_id"]
    with sqlite3.connect(settings.database_path) as db:
        digest, = db.execute(
            "SELECT token_hash FROM workflow_sessions WHERE id = ?", (session["session_id"],)
        ).fetchone()
    assert digest == hashlib.sha256(session["session_token"].encode()).hexdigest()


def test_cancel_and_guard_transition(client):
    session, headers = create(client)
    url = f"/api/sessions/{session['session_id']}/action"
    assert client.post(url, headers=headers, json={"action": "CONFIRM"}).status_code == 409
    assert client.post(url, headers=headers, json={"action": "CANCEL"}).json()["state"] == "CANCELLED"
    assert client.post(url, headers=headers, json={"action": "BACK"}).status_code == 409


def test_request_validation_and_size(client):
    response = client.post("/api/sessions", json={"unexpected-secret": "example-value"})
    assert response.status_code == 422
    assert "example-value" not in response.text
    assert "unexpected-secret" not in response.text
    assert client.post("/api/sessions", content=b"x" * 4097).status_code == 413
