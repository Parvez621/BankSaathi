
import io
import wave
import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import create_app


TEST_KEY = "testing-secret"


@pytest.fixture(autouse=True)
def configure_mock(tmp_path, monkeypatch):
    settings = Settings(
        speech_api_key=TEST_KEY, database_path=tmp_path / "speech.sqlite3",
        azure_speech_resource=None, azure_speech_key=None,
        app_env="development", allowed_hosts=["testserver"], _env_file=None,
    )
    with TestClient(create_app(settings)) as test_client:
        monkeypatch.setitem(globals(), "client", test_client)
        yield


def make_wav():
    buffer = io.BytesIO()

    with wave.open(buffer, "wb") as wav:
        wav.setnchannels(1)
        wav.setsampwidth(2)
        wav.setframerate(16000)
        wav.writeframes(b"\x00\x00" * 16000)

    return buffer.getvalue()


def upload(audio=None, language="hi", key=TEST_KEY):
    if audio is None:
        audio = make_wav()

    return client.post(
        "/api/speech/transcribe",
        headers={"X-API-Key": key},
        files={"file": ("audio.wav", audio, "audio/wav")},
        data={"language": language},
    )


def test_valid_request():
    response = upload()

    assert response.status_code == 200
    assert response.json()["simulated"] is True
    assert response.json()["requires_confirmation"] is True
    assert response.json()["language"] == "hi"


def test_missing_key():
    assert upload(key="").status_code == 401


def test_invalid_key():
    assert upload(key="wrong").status_code == 401


def test_invalid_audio():
    response = upload(audio=b"invalid")
    assert response.status_code == 422
    assert response.json()["detail"]["code"] == "invalid_audio"


def test_unsupported_language():
    response = upload(language="fr")
    assert response.status_code == 422
    assert response.json()["detail"]["code"] == "unsupported_language"


def test_oversized_request():
    assert upload(
        audio=b"x" * (6 * 1024 * 1024)
    ).status_code == 413


def test_production_mock_disabled():
    client.app.state.settings.app_env = "production"

    assert upload().status_code == 503


def test_unexpected_form_field():
    response = client.post(
        "/api/speech/transcribe",
        headers={"X-API-Key": TEST_KEY},
        files={"file": ("audio.wav", make_wav(), "audio/wav")},
        data={"language": "hi", "extra": "unexpected"},
    )

    assert response.status_code == 422
