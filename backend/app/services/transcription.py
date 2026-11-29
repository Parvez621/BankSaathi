
import asyncio
from dataclasses import dataclass
from typing import Protocol

import httpx

from app.schemas.session import Language
from app.services.audio_validation import AudioMetadata


@dataclass(frozen=True)
class TranscriptionResult:
    transcript: str
    language: Language
    simulated: bool


class SpeechProvider(Protocol):
    async def transcribe(
        self,
        audio: bytes,
        language: Language,
        metadata: AudioMetadata,
    ) -> TranscriptionResult:
        ...


class MockSpeechProvider:
    """Development-only provider. Performs no real transcription."""

    async def transcribe(
        self,
        audio: bytes,
        language: Language,
        metadata: AudioMetadata,
    ) -> TranscriptionResult:
        return TranscriptionResult(
            transcript="[MOCK] Transcription not performed",
            language=language,
            simulated=True,
        )


class SpeechProviderError(Exception):
    pass


class SpeechTimedOut(SpeechProviderError):
    pass


class SpeechNotRecognized(SpeechProviderError):
    pass


class AzureSpeechProvider:
    def __init__(self, resource: str, key: str, transport: httpx.AsyncBaseTransport | None = None):
        self.url = (
            f"https://{resource}.cognitiveservices.azure.com/"
            "stt/speech/recognition/conversation/cognitiveservices/v1"
        )
        self.key = key
        self.transport = transport

    async def transcribe(
        self, audio: bytes, language: Language, metadata: AudioMetadata,
    ) -> TranscriptionResult:
        try:
            async with asyncio.timeout(12), httpx.AsyncClient(
                timeout=10, transport=self.transport, follow_redirects=False
            ) as client:
                response = await client.post(
                    self.url,
                    params={"language": {"hi": "hi-IN", "en": "en-IN"}[language], "format": "simple"},
                    headers={
                        "Ocp-Apim-Subscription-Key": self.key,
                        "Content-Type": f"audio/wav; codecs=audio/pcm; samplerate={metadata.sample_rate}",
                        "Accept": "application/json",
                    },
                    content=audio,
                )
                response.raise_for_status()
                data = response.json()
                status = data["RecognitionStatus"]
                if status in ("NoMatch", "InitialSilenceTimeout", "BabbleTimeout"):
                    raise SpeechNotRecognized
                if status != "Success":
                    raise SpeechProviderError
                transcript = data.get("DisplayText")
                if not isinstance(transcript, str) or not transcript.strip() or len(transcript) > 4000:
                    raise SpeechProviderError
                return TranscriptionResult(transcript=transcript.strip(), language=language, simulated=False)
        except (TimeoutError, httpx.TimeoutException):
            raise SpeechTimedOut from None
        except (httpx.HTTPError, ValueError, TypeError, KeyError):
            raise SpeechProviderError from None
