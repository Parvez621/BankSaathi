import httpx
import pytest
from fastapi.testclient import TestClient

from app.main import create_app
from app.services.provider_limits import ProviderLimit
from app.services.transcription import AzureSpeechProvider
from test_sessions import client, create, settings
from test_speech_api import make_wav


def upload(client, headers=None, language="hi", audio=None):
    return client.post(
        "/api/speech/transcribe", headers=headers,
        files={"file": ("recording.wav", make_wav() if audio is None else audio, "audio/wav")},
        data={"language": language},
    )


def test_no_keys_and_production_docs(client, settings, tmp_path):
    assert client.get("/api/speech/capabilities").json()["available"] is False
    assert upload(client).status_code == 503
    production = settings.model_copy(update={"app_env": "production", "database_path": tmp_path / "prod.sqlite3"})
    with TestClient(create_app(production)) as prod:
        assert prod.get("/docs").status_code == 404
        assert prod.get("/openapi.json").status_code == 404


@pytest.mark.parametrize(("language", "locale"), [("hi", "hi-IN"), ("en", "en-IN")])
def test_real_adapter_contract_and_access(client, language, locale):
    sent = []

    def upstream(request):
        sent.append(request)
        assert request.url.host == "demoresource.cognitiveservices.azure.com"
        assert request.url.params["language"] == locale
        assert request.headers["ocp-apim-subscription-key"] == "server-test-key"
        assert request.headers["content-type"] == "audio/wav; codecs=audio/pcm; samplerate=16000"
        assert request.content == make_wav()
        return httpx.Response(200, json={"RecognitionStatus": "Success", "DisplayText": "Paanch hazaar"})

    client.app.state.speech_provider = AzureSpeechProvider("demoresource", "server-test-key", httpx.MockTransport(upstream))
    session, auth = create(client)
    _, foreign = create(client)
    auth["X-Session-ID"] = session["session_id"]
    foreign["X-Session-ID"] = session["session_id"]
    assert client.get("/api/speech/capabilities").json() == {
        "available": True, "simulated": False, "languages": ["hi", "en"], "auth": "session",
    }
    assert upload(client).status_code == 401
    assert upload(client, foreign).status_code == 404
    assert upload(client, auth, audio=b"wrong").status_code == 422
    assert not sent
    assert upload(client, auth, language=language).json() == {
        "transcript": "Paanch hazaar", "language": language,
        "simulated": False, "requires_confirmation": True,
    }
    assert len(sent) == 1
    assert client.get(f"/api/sessions/{session['session_id']}", headers=auth).json()["state"] == "CREATED"


@pytest.mark.parametrize(("mode", "expected"), [
    ("timeout", 504), ("failure", 502), ("malformed", 502), ("silence", 422), ("secret", 422),
])
def test_speech_failures_and_redaction(client, mode, expected, caplog):
    def upstream(request):
        if mode == "timeout":
            raise httpx.ReadTimeout("provider details")
        if mode == "failure":
            return httpx.Response(500, text="provider details")
        if mode == "malformed":
            return httpx.Response(200, json=[])
        if mode == "silence":
            return httpx.Response(200, json={"RecognitionStatus": "NoMatch"})
        return httpx.Response(200, json={"RecognitionStatus": "Success", "DisplayText": "My PIN is 7259"})

    client.app.state.speech_provider = AzureSpeechProvider("demoresource", "test", httpx.MockTransport(upstream))
    session, headers = create(client)
    headers["X-Session-ID"] = session["session_id"]
    response = upload(client, headers)
    assert response.json()["detail"]["code"] == {"silence": "no_speech", "secret": "sensitive_credential"}.get(mode, "provider_unavailable")
    assert response.status_code == expected
    assert "provider details" not in response.text
    assert "7259" not in response.text
    assert "7259" not in caplog.text


def test_speech_concurrency_and_quota_limits(client):
    def upstream(request):
        return httpx.Response(200, json={"RecognitionStatus": "Success", "DisplayText": "Hello"})

    client.app.state.speech_provider = AzureSpeechProvider("demoresource", "test", httpx.MockTransport(upstream))
    session, headers = create(client)
    headers["X-Session-ID"] = session["session_id"]
    limiter = ProviderLimit(concurrency=1, per_minute=3, per_owner=1)
    client.app.state.speech_limit = limiter
    with limiter.take("another-session"):
        assert upload(client, headers).status_code == 429
    assert upload(client, headers).status_code == 200
    assert upload(client, headers).status_code == 429
