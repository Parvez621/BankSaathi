import hashlib
import sqlite3
from concurrent.futures import ThreadPoolExecutor

import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import create_app


@pytest.fixture
def settings(tmp_path):
    return Settings(
        database_path=tmp_path / "test.sqlite3", _env_file=None,
        app_env="development", allowed_hosts=["testserver"],
        azure_speech_resource=None, azure_speech_key=None,
        gemini_model=None, gemini_api_key=None, speech_api_key=None,
        demo_account_prefix="9999", demo_account_min_length=10, demo_account_max_length=12,
    )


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
        assert client.post(f"{url}/message", headers=headers, json={"message": "Do hazaar"}).status_code == 200
    with TestClient(create_app(settings)) as client:
        assert client.get(url).status_code == 401
        assert client.get(url, headers=other_headers).status_code == 404
        assert client.get("/api/sessions/invalid", headers=headers).status_code == 422
        result = client.get(url, headers=headers)
        assert result.status_code == 200
        assert "session_token" not in result.json()
        assert result.json()["session_id"] == session["session_id"]
        assert result.json()["fields"]["amount"] == "2000.00"
        assert result.json()["current_step"] == "account_holder"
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


def test_expired_sessions_cannot_be_read_and_are_cleaned_up(client, settings):
    session, headers = create(client)
    with sqlite3.connect(settings.database_path) as db:
        db.execute("UPDATE workflow_sessions SET expires_at = 0 WHERE id = ?", (session["session_id"],))
    assert client.get(f"/api/sessions/{session['session_id']}", headers=headers).status_code == 404
    create(client)
    with sqlite3.connect(settings.database_path) as db:
        assert db.execute("SELECT COUNT(*) FROM workflow_sessions").fetchone() == (1,)


def test_cors_only_allows_explicit_origins(settings):
    settings = settings.model_copy(update={"cors_origins": ["http://localhost:3000"]})
    with TestClient(create_app(settings)) as api:
        path = "/api/health"
        assert api.get(path, headers={"Origin": "http://localhost:3000"}).headers["access-control-allow-origin"] == "http://localhost:3000"
        assert "access-control-allow-origin" not in api.get(path, headers={"Origin": "http://example.test"}).headers
    with pytest.raises(ValueError):
        Settings(cors_origins=["*"])


def test_parallel_corrections_preserve_both_updates(client):
    session, headers = create(client)
    base = f"/api/sessions/{session['session_id']}"

    def correct(field, value):
        return client.post(
            f"{base}/action", headers=headers,
            json={"action": "CORRECT", "field": field, "value": value},
        ).status_code

    with ThreadPoolExecutor(max_workers=2) as workers:
        first = workers.submit(correct, "amount", "5000")
        second = workers.submit(correct, "account_holder", "Asha Demo")
        assert first.result() == second.result() == 200
    assert client.get(base, headers=headers).json()["fields"] == {
        "amount": "5000.00", "account_holder": "Asha Demo", "account_number": None,
    }
