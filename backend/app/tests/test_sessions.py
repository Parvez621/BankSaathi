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


def ready_review(client):
    session, headers = create(client)
    base = f"/api/sessions/{session['session_id']}"
    for message in ("5000", "Asha Demo", "9999001234"):
        response = client.post(base + "/message", headers=headers, json={"message": message})
        assert response.status_code == 200
    return base, headers, response.json()["review_revision"]


@pytest.mark.parametrize("phrase", ["Haan, sahi hai", "Theek hai", "Confirm karo", "Yes, confirm", "Sab sahi hai"])
def test_spoken_confirmation_requires_current_review(client, phrase):
    base, headers, revision = ready_review(client)
    _, other = create(client)
    data = {"message": phrase, "review_revision": revision}
    assert client.post(base + "/message", headers=other, json=data).status_code == 404
    assert client.post(base + "/message", headers=headers, json={"message": phrase}).status_code == 409
    result = client.post(base + "/message", headers=headers, json=data)
    assert result.json()["state"] == "COMPLETED"


@pytest.mark.parametrize("phrase", ["I don't know", "I do not know", "Mujhe nahi pata", "Samajh nahi aaya",
                                    "Help karo", "Dobara batao", "Theek hai", "Yes, confirm"])
def test_help_and_affirmatives_do_not_fill_name(client, phrase):
    session, headers = create(client, message="deposit 500")
    base = f"/api/sessions/{session['session_id']}"
    result = client.post(base + "/message", headers=headers, json={"message": phrase}).json()
    assert result["current_step"] == "account_holder"
    assert result["fields"]["account_holder"] is None


def test_stale_confirmation_and_review(client):
    base, headers, revision = ready_review(client)
    assert client.get(base + "/review", headers=headers).json()["review_revision"] == revision
    new = client.post(base + "/message", headers=headers, json={"message": "5000 nahi, 6000."}).json()
    assert new["review_revision"] > revision
    stale = {"action": "CONFIRM", "review_revision": revision}
    _, foreign = create(client)
    assert client.post(base + "/action", headers=foreign, json=stale).status_code == 404
    for path, data in [("/action", stale), ("/action", {"action": "CONFIRM"}),
                       ("/message", {"message": "Confirm karo", "review_revision": revision})]:
        response = client.post(base + path, headers=headers, json=data)
        assert response.status_code == 409
        assert response.json()["detail"]["code"] == "review_changed"
    assert client.get(base, headers=headers).json()["state"] == "AWAITING_CONFIRMATION"


def test_racing_confirmation_and_correction(client):
    base, headers, revision = ready_review(client)
    with ThreadPoolExecutor(max_workers=2) as pool:
        confirm = pool.submit(client.post, base + "/action", headers=headers,
                              json={"action": "CONFIRM", "review_revision": revision})
        correct = pool.submit(client.post, base + "/message", headers=headers, json={"message": "5000 nahi, 6000."})
        assert sorted([confirm.result().status_code, correct.result().status_code]) == [200, 409]
    state = client.get(base, headers=headers).json()
    assert (state["state"], state["fields"]["amount"]) in [
        ("COMPLETED", "5000.00"), ("AWAITING_CONFIRMATION", "6000.00"),
    ]


def test_session_capacity_reclaims_expired_rows(client, settings, monkeypatch):
    monkeypatch.setattr("app.services.session_store.MAX_STORED_SESSIONS", 2)
    session, headers = create(client)
    create(client)
    assert client.post("/api/sessions", json={"workflow_id": "deposit-slip-demo", "language": "hi"}).status_code == 429
    assert client.get(f"/api/sessions/{session['session_id']}", headers=headers).status_code == 200
    with sqlite3.connect(settings.database_path) as db:
        db.execute("UPDATE workflow_sessions SET expires_at = 0")
    create(client)


def test_upgrade_existing_session_database(settings):
    with TestClient(create_app(settings)) as api:
        base, headers, _ = ready_review(api)
    with sqlite3.connect(settings.database_path) as db:
        # Recreate the previous release's schema in this test's disposable database.
        db.execute("ALTER TABLE workflow_sessions DROP COLUMN review_revision")
    with TestClient(create_app(settings)) as api:
        review = api.get(base, headers=headers).json()
        assert review["review_revision"] == 0
        assert review["fields"]["amount"] == "5000.00"
        assert api.post(base + "/action", headers=headers, json={"action": "CONFIRM"}).status_code == 409
        confirmed = api.post(base + "/action", headers=headers, json={"action": "CONFIRM", "review_revision": 0})
        assert confirmed.json()["state"] == "COMPLETED"
