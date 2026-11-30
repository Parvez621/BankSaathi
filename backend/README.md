# BankSaathi Round 2 backend

BankSaathi prepares illustrative cash deposit slips and guides users through a simulated passbook update. Use fictional names and account numbers throughout the demo.

## Run the API

From the repository root with Python 3.12:

```sh
python -m pip install -r backend/app/requirements.txt -c backend/app/constraints.txt
python -m uvicorn app.main:app --app-dir backend --host 127.0.0.1 --port 8000 --no-access-log
```

Open [Swagger UI](http://localhost:8000/docs) or check [API health](http://localhost:8000/api/health). The development server starts with SQLite, text journeys, and PDF generation with no credentials or `.env` file. To run all tests from the repository root:

```sh
python -m pytest -o pythonpath=backend backend/app/tests
```

## Docker and React integration

```sh
docker compose up --build
```

The combined app serves BankSaathi at [localhost:3000](http://localhost:3000). The backend stays on the Compose network at `backend:8000`, with a health check and a named volume at `/data`. For a standalone Swagger session published to localhost, use this command from the repository root and open [Swagger UI](http://localhost:8000/docs):

```sh
docker compose run --build --rm --publish 127.0.0.1:8000:8000 backend
```

The frontend waits for backend health and uses relative `/api/…` URLs. Its Nginx configuration proxies those requests to the backend:

```nginx
location /api/ {
    client_max_body_size 6m;
    proxy_set_header Host backend;
    proxy_pass http://backend:8000;
}
```

For separate local origins, set `CORS_ORIGINS=["http://localhost:3000"]` (or the React dev server's exact origin). For the same-origin Nginx setup, leave the CORS list empty. See [Docker Compose networking](https://docs.docker.com/compose/how-tos/networking/) and [startup order](https://docs.docker.com/compose/how-tos/startup-order/).

## API contract

Use `Content-Type: application/json` for JSON requests. Session creation returns a UUID `session_id` and a secret `session_token`. Retain the pair in the client for the intended resume period. Send the token in `Authorization: Bearer <session_token>` for every session read, update, review, or PDF request. Keep the capability out of URLs, logs, analytics, and spoken read-backs. Swagger's **Authorize** control can apply the bearer to the protected session and form operations.

| Endpoint | Request | Success |
| --- | --- | --- |
| `GET /api/health` | None | `200` with `status` and `service` |
| `GET /api/workflows?include_simulations=true` | Optional query flag | `200` with `workflows` and `total`. The default lists only verified workflows |
| `POST /api/sessions` | `language` (`hi` or `en`), plus `workflow_id`, `message`, or both | `201` session response plus `session_token` |
| `GET /api/sessions/{session_id}` | Bearer | `200` current session |
| `POST /api/sessions/{session_id}/message` | Bearer and `{"message":"…"}` | `200` session after a reply or recognized command |
| `POST /api/sessions/{session_id}/action` | Bearer and a typed action | `200` session after the action |
| `GET /api/sessions/{session_id}/review` | Bearer | `200` with the complete synthetic `account_number` for an explicit review |
| `POST /api/forms/{session_id}/generate` | Bearer and empty body | `200 application/pdf` attachment for a confirmed deposit session |
| `POST /api/intents` | `message`, optional `language`, optional `use_ai` | `200` intent, command, advisory suggestion, or clarification |
| `GET /api/speech/capabilities` | None | `200` with `available`, `simulated`, `languages`, and `auth` |
| `POST /api/speech/transcribe` | Bearer, `X-Session-ID`, and multipart audio | `200` transcript metadata when configured |

Use `deposit-slip-demo` for collection, correction, confirmation and PDF generation. Use `passbook-update-demo` for a simulated practice journey with `NEXT`, `BACK`, `REPEAT`, `MACHINE_ERROR`, and `CANCEL`. On `staff_help`, `BACK` restores the prior practice step and `CANCEL` ends the session. `debit-card-demo` is a catalog and intent preview with a staff referral, `REPEAT`, and `CANCEL`.

Use the integer `review_revision` from the displayed session for confirmation, e.g. `{"action":"CONFIRM","review_revision":4}`. A confirmation message carries the same field. After HTTP 409 with `detail.code=review_changed`, fetch the current session and require a new confirmation. Deposit correction uses `{"action":"CORRECT","field":"amount","value":"6000"}`. Omit `value` to reopen that field. Deposit `BACK` reopens the previous field. Cancellation clears collected fields. Completed and cancelled sessions allow read and repeat until expiration. Messages accept up to 500 characters. Action values accept up to 120.

An opening request may provide just the language and message:

```json
{"language":"hi","message":"Mujhe paanch hazaar rupaye jama karne hain."}
```

The server selects the deposit simulation and returns this response shape. Explicit workflow creation without a message begins in `CREATED`:

```json
{
  "session_id": "2ddffcb3-f24b-4b88-b95c-6ce99c90dfae",
  "workflow_id": "deposit-slip-demo",
  "state": "COLLECTING",
  "language": "hi",
  "current_step": "account_holder",
  "assistant_message": "Kalpanik khata dharak ka naam batayein.",
  "fields": {"amount":"5000.00","account_holder":null,"account_number":null},
  "missing_fields": ["account_holder","account_number"],
  "review_revision": 0,
  "requires_confirmation": false,
  "simulation": true,
  "session_token": "<returned only on creation>"
}
```

Send `My name is Asha Demo`, `9999001234`, and then `Amount paanch hazaar nahi, chhe hazaar hai.` as separate messages on the same session. Show the confirmation summary when `requires_confirmation` becomes true. Keep amounts as fixed-point strings throughout the client flow. Ordinary responses show only the account's final four digits. After explicit confirmation, fetch the form with the bearer, check the response status, and save its body as a Blob using the filename from `Content-Disposition`. The server generates the PDF in memory for each authorized request. It includes the full synthetic number and is labeled as an illustrative prototype.

For `POST /api/intents`, the response has nullable `workflow_id`, `action`, `field`, `suggestion`, and `assistant_message`, plus `source` and `requires_clarification`. An optional Gemini suggestion requires `use_ai: true`, an existing session's bearer and `X-Session-ID`, configured credentials, and a qualifying generic banking request. Present a suggestion for the user to choose. Gemini sees only utterances that pass the banking-vocabulary allowlist and never receives form fields or transcripts with account numbers or labeled secrets. Deterministic routing and validation cover all required journeys. See [Gemini structured output](https://ai.google.dev/gemini-api/docs/structured-output).

### Errors

Route errors use `{"detail":"Session unavailable"}` or the same shape with the appropriate message. Trusted-host rejection uses a plain-text response. Field ambiguity and suspected secret sharing return a safe prompt in the session response so the conversation can continue.

| Status | Typical causes |
| --- | --- |
| `400` | Malformed multipart data or rejected Host |
| `401` | Missing or malformed bearer, missing required header, or invalid legacy mock key |
| `404` | Unknown, expired, or foreign session for an otherwise well-formed bearer |
| `408` | Request body timeout |
| `409` | Invalid transition, unconfirmed form, or account review before entry |
| `413` | JSON exceeds 4 KiB, audio exceeds 5 MiB, or multipart request exceeds the audio limit plus 64 KiB |
| `415` | Speech upload without multipart encoding |
| `422` | Invalid input shape, UUID, or audio, oversized field, no recognizable speech, or ambiguous opening intent |
| `429` | Session capacity, proxy creation rate, or speech limiter reached. For speech, use the `Retry-After` header |
| `502`, `503`, `504` | Speech provider failure, unavailable capability or database, or provider timeout |

### Microphone and playback

Check `GET /api/speech/capabilities` before showing the server microphone flow. For live speech, start a session for the selected workflow to obtain its capability. Send `Authorization: Bearer <token>` and `X-Session-ID: <uuid>` when posting the recording. For a voice-driven journey picker, start a deposit demo session to obtain the speech capability, then route the reviewed transcript. Reuse that session for a deposit or create the selected passbook session and cancel the starter.

Submit browser `FormData` with exactly one `file` part and one `language` part (`hi` or `en`). Let the browser generate the multipart boundary. Use a RIFF/WAVE container with uncompressed, little-endian, 16-bit signed PCM, one channel, and a 16,000 Hz sample rate. A standard WAV header uses format code 1, byte rate 32,000 and block alignment 2. Cap capture at 30 seconds (480,000 samples). For browser capture, downmix and resample to mono 16 kHz. Clamp samples to [-1, 1], multiply negative samples by 32,768 and nonnegative ones by 32,767, and write the rounded integers as little-endian PCM16. The upload tests verify this container and sample format. A browser's default WebM/Opus recording must be decoded and converted client-side before upload.

The response includes `transcript`, `language`, `requires_confirmation: true`, and `simulated`. Let the user review or edit a transcript before posting it as a session message. Speak the next `assistant_message` using the user's chosen language. Show the text fallback when speech is unavailable or fails. Ask users to speak only fictional details before cloud upload. Azure receives the recording to perform recognition, so the backend can screen the resulting text for labeled secrets only after transcription. Azure uses `hi-IN` or `en-IN`. Mixed-language accuracy depends on the selected recognizer and should be verified with the actual demo utterances. See [Azure short-audio REST API](https://learn.microsoft.com/en-us/azure/ai-services/speech-service/rest-speech-to-text-short) and [language support](https://learn.microsoft.com/en-us/azure/ai-services/speech-service/language-support?tabs=stt).

## Configuration and storage

All settings have keyless defaults. Copy the root `.env.example` if optional overrides are needed. Local Uvicorn reads `.env` from its working directory. Compose supplies the optional provider values from the host environment or the root `.env`.

| Variable | Default or use |
| --- | --- |
| `APP_ENV` | `development`. Set `production` to disable Swagger and the legacy mock |
| `ALLOWED_HOSTS`, `CORS_ORIGINS` | JSON arrays of trusted host names and explicit origins. Compose trusts `backend`, `localhost`, and `127.0.0.1` |
| `DATABASE_PATH` | `banksaathi.sqlite3` locally, `/data/banksaathi.sqlite3` in Compose |
| `SESSION_TTL_SECONDS` | `86400`, measured from creation. Expired rows are inaccessible immediately and deleted at startup or on the next session creation |
| `DEMO_ACCOUNT_PREFIX`, `DEMO_ACCOUNT_MIN_LENGTH`, `DEMO_ACCOUNT_MAX_LENGTH` | `9999`, `10`, `12`. These define the fictional template's namespace |
| `AZURE_SPEECH_RESOURCE`, `AZURE_SPEECH_KEY` | Azure Speech resource's custom subdomain name and server-side resource key. Set both for live transcription |
| `GEMINI_API_KEY`, `GEMINI_MODEL` | Optional server-side key and an available Gemini model ID supporting structured `generateContent` |
| `SPEECH_API_KEY` | Optional development-only legacy mock gate, passed as `X-API-Key` to exercise the previous API contract. The capability reports `available: false` and `simulated: true` |

SQLite stores one `workflow_sessions` row per session with progress, validated synthetic fields, expiration, and a SHA-256 token verifier. Session writes use transactions and serialize concurrent changes. The app creates the table at startup. It keeps no audio files, full transcripts, or generated documents. Only use this prototype with synthetic details. Provider limits are per API process. The amount parser accepts a bounded vocabulary and supported numeric formats, with clarification when it cannot decide.
