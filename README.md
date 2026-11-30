# BankSaathi

BankSaathi helps people practice everyday banking in Hindi or English. It guides users through preparing an illustrative cash deposit slip and practicing a passbook update. Use fictional details throughout the demo.

## Start the combined app

```sh
docker compose up --build
```

Open [BankSaathi on localhost:3000](http://localhost:3000). No `.env`, Gemini key, or Azure key is required. The React app uses same-origin requests through Nginx. FastAPI listens on the internal Compose network and stores sessions in a named SQLite volume.

## Try a deposit slip

1. On the home screen, choose the deposit service or say “मुझे पाँच हज़ार रुपये जमा करने हैं।” Review the recognized text before sending it. The keyboard option accepts the same opening message.
2. Supply a fictional account-holder name such as `Asha Demo` and a demo account number such as `9999001234`.
3. At review, choose **सुधार करें** (Correct details) and change the deposit amount to `6000`.
4. Verify the review shows ₹6,000 and a masked account number. Choose **पुष्टि करें** (Confirm), then download the PDF. The PDF includes the confirmed details and an illustrative-prototype notice.

For passbook practice, try “आगे”, “मशीन खराब है”, and “पीछे”. BankSaathi shows the simulated machine error and directs the user to branch staff. The third home card opens the supported debit-card guidance preview.

## Voice and privacy

BankSaathi uses browser speech recognition with Hindi (`hi-IN`) or Indian English (`en-IN`) when Azure Speech is unconfigured. Browser recognition needs a compatible browser and microphone permission, and the browser may use an online recognition service. The keyboard stays available when recognition fails. The app reads the assistant’s replies after voice input and provides a replay button. Speech synthesis depends on the browser and installed voices. [Web Speech API guidance](https://developer.mozilla.org/en-US/docs/Web/API/Web_Speech_API/Using_the_Web_Speech_API)

With a configured Azure provider, the frontend records, downmixes, and resamples audio before uploading mono 16 kHz PCM WAV. The browser holds transcripts and bearer tokens in memory. A refresh clears the client session. The language menu switches the interface and the recognition locale immediately. An existing session keeps the reply language chosen when it began. For a public deployment, serve the frontend over HTTPS.

Optional server settings are documented in [`.env.example`](.env.example) and the [backend guide](backend/README.md).

## Demo device check

Use fictional information throughout. BankSaathi has no connection to a bank and performs no real transactions. On the demo phone, open localhost or a secure HTTPS origin in a supported browser.

1. Select Hindi, tap the microphone and grant access. Say “Mujhe paanch hazaar rupaye jama karne hain.” Check the transcript before sending it.
2. Speak a fictional name and the digits of a demo account starting with 9999. Listen to each reply and try Replay. Verify the masked number and ₹5,000 on the review screen.
3. Say “5000 nahi, 6000.” Verify ₹6,000 and the amount in words. Say “Haan, sahi hai”, check the transcript, send it and download the illustrative PDF. Compare the PDF with the final review.
4. Repeat in English using “Five thousand rupees” and “Yes, confirm”. Record the device, browser, recognition errors and any turns that required typing. Deny microphone permission once and check that typing still works.

If server recognition fails, the app offers browser recognition where supported. Tapping the microphone starts a new recording. Previous audio is never replayed to the fallback provider. Cloud providers may receive audio before sensitive text can be detected. Never enter or dictate real account details or credentials.

Confirmations use the displayed review revision. If details change, review the updated fields before confirming again. Nginx limits new sessions by the network peer address to ten per minute with a burst of ten. People sharing an address also share this allowance. Direct backend access skips the proxy limit. SQLite independently caps unexpired session records at 5,000 across workers, including completed and cancelled records until expiry. Expired records are cleaned at startup and on creation. Existing sessions remain accessible at capacity.

## Local development and tests

Start FastAPI from the repository root with Python 3.12:

```sh
python -m pip install -r backend/app/requirements.txt -c backend/app/constraints.txt
python -m uvicorn app.main:app --app-dir backend --host 127.0.0.1 --port 8000 --no-access-log
```

In a second terminal, run the frontend with Node.js 22.12+ or 24:

```sh
cd frontend
npm ci
npm run dev
```

For tests, stop any development server on port 8000. The end-to-end suite starts its own keyless FastAPI instance and tests the compiled app. From `frontend/`:

```sh
npx playwright install chromium
npm test
npm run build
npm run test:e2e
```

Set `BANKSAATHI_PYTHON` to the Python executable with the backend dependencies if it differs from `python`. Set `BANKSAATHI_E2E_ORIGIN=http://localhost:3000` to run the browser integration tests against the Compose stack. From the repository root, run backend tests with `python -m pytest -o pythonpath=backend backend/app/tests`.
