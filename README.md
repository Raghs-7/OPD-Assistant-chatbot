# NeuroCare · Neurology OPD

NeuroCare helps patients explain what brought them to a neurology visit. They can speak or type in Hindi and English, add earlier consultations, tests, treatments and what changed, and check the handoff before sharing it. The doctor sees a short account in the patient’s words alongside the structured symptoms and details to clarify. Staff can manage simulated appointments and see aggregate feedback.

**Use fictional details only.** This is an unvalidated demonstration. It cannot diagnose, prescribe, page a clinician or dispatch help. Seek immediate medical care in an emergency.

![NeuroCare patient kiosk with language selection and consent](docs/images/kiosk.png)

## Quick start

Install Docker with Compose v2 or later, OpenSSL and Python 3 for the smoke checks. From the repository root, run

```sh
./scripts/setup-env.sh
docker compose up --build --wait
# One-time local interview model download after reviewing the model license
docker compose exec ollama ollama pull llama3.2:3b
python3 scripts/smoke.py
# One-time download for microphone transcription
docker compose run --rm speech-download
# Optional second pass for unclear Hindi recordings
docker compose run --rm speech-download python download.py --hindi
python3 scripts/voice-smoke.py
```

Open [the patient kiosk](http://localhost:8080). The setup script creates a private, Git-ignored `.env` with random passwords for the database and three demo accounts, plus independent signing and encryption keys. It preserves existing nonempty values. Only the web server is published, bound to loopback by default. Change `OPD_PORT` in `.env` if 8080 is busy and pass the new base URL to the smoke test.

The default interview uses [Llama 3.2 3B](https://ollama.com/library/llama3.2:3b) through Ollama. Use the model selected by `OPD_OLLAMA_MODEL` if you customized it. The [model comparison](docs/model-comparison.md) and full local interview check used Qwen2.5 3B Instruct with llama.cpp. The [provider guide](docs/architecture.md#local-inference) explains how to use your own local server. Downloading a model is separate from the container health check.

For a smaller download or a machine without enough memory for the model, start only the text application and database. This limited mode accepts unfamiliar descriptions for review, but cannot reliably separate several facts in one message.

```sh
OPD_PROVIDER=rules docker compose up --build --wait backend frontend postgres
```

Use `docker compose down` to stop the services. Model files and the database volume survive this command. PostgreSQL stores encrypted reports and feedback comments. Reports expire 24 hours after consent. The active chat and sign-in sessions end on API restart. For role boundaries, deletion and key handling, see [security and compliance](docs/security.md).

## Try a screening

1. Accept the demo consent and select **Start screening**. Describe a fictional problem in your own words, for example “My head feels heavy when I wake up and sometimes the whole room seems to move. It started two months ago.”
2. Volunteer additional information in any order. Try “I went to a doctor near my house last month and he gave me some tablets.” If you remember the medicine, say what it was and how long you used it. Otherwise say “I don’t remember”.
3. Explain what changed. For example, “The spinning stopped but the heaviness was still there.” If the symptoms returned, say when. The assistant should follow the story and leave unreported details open.
4. Select **Review now** when ready. Check the original wording, particularly the medicine, timing and any links between them. Select **Edit**, then a numbered entry to correct or remove it. Confirm only when the summary is accurate. The checklist suggests bringing existing reports and prescriptions or medicine names when available. No new test or paperwork is required.
5. Try “I have been having frequent headaches and dizziness.” Enter “3 times per week”, then 7 for the headache severity. At review, type “Actually my headache is a five”. The dizziness details should stay unchanged.
6. In a fresh visit, enter “मुझे सिर दर्द हो रहा है।” and then “It's been three days now.” Verify that the onset question is in Hindi and the severity question is in English.
7. In a separate visit try “My face is drooping”. Emergency guidance should immediately replace the interview without asking for documents.

## Try speaking

Select **Read aloud** to hear the current question. Choose **Record answer**, allow microphone access, say “I have been feeling dizzy for a few days, and my vision is blurry.” Stop recording, correct the transcript if necessary and send it. Verify the first severity question and the separate follow-ups for blurred vision. If voice input fails, type the same text. The [speech guide](speech/README.md) covers local weights, audio limits and privacy. Read the [speech evaluation](docs/speech-evaluation.md) before using the demo.

## Try reception

1. Select **Reception** on the welcome screen. Explore the directions, services, simulated waiting time and opening hours without submitting health data.
2. Start a visit. Between symptom questions, ask “Where is Neurology?” or “कितनी देर इंतज़ार करना होगा?” The same pending question should follow the answer.
3. In **Reception**, choose a time, select **Reserve**, then **Confirm appointment**. All times are displayed in IST. Use the booking reference to find this visit in the staff dashboard.
4. Open **Appointments** under [Staff and admin](http://localhost:8080/staff), choose **Reschedule** and save a different slot. Reopen Reception in the patient tab to confirm the new time. Withdrawing consent removes the demo booking.

## Review a report

Open [Doctor sign-in](http://localhost:8080/doctor) in a separate tab. Use the username `doctor` and the generated `OPD_DOCTOR_PASSWORD` from your private `.env`. After a screening, select **Refresh queue**. Urgent, unreviewed visits come first. Select a patient to inspect the confirmed facts, download the PDF, or mark the visit reviewed. A report with an interruption shows the original warning phrase. Unknown values remain unrecorded.

**Sign out** after the demo. Downloaded PDFs stay on your device when the session clears. Open [Staff and admin](http://localhost:8080/staff) as `staff` with `OPD_STAFF_PASSWORD` for usage and feedback statistics. Sign in as `admin` with `OPD_ADMIN_PASSWORD` to inspect audit events or delete a fictional report by ID. These passwords bootstrap accounts on first startup.

## Run the integrated demo

Start the stack and download the base speech model first. This command uses a synthetic voice, creates a test booking, exercises silence recovery, changes language, submits feedback and verifies the doctor's report, PDF and review action. It withdraws the test consent on exit, leaving only audit metadata. Use a fresh demo instance with at least two open slots.

```sh
OPD_DOCTOR_PASSWORD="$(sed -n 's/^OPD_DOCTOR_PASSWORD=//p' .env)" python3 scripts/voice-smoke.py --full
```

To run the [model-backed prior care check](scripts/interview-smoke.py) against a local instance with weights loaded, use the command below. It requires the local model to extract specific details. It fails if the server falls back to limited mode or omits the treatment, its partial effect or recurrence. The check uses synthetic data and withdraws consent afterward.

```sh
OPD_DOCTOR_PASSWORD="$(sed -n 's/^OPD_DOCTOR_PASSWORD=//p' .env)" python3 scripts/interview-smoke.py
```

The demo runs locally by default. [Email and WhatsApp](docs/notifications.md) can send a generic notice to a configured test destination after a separate opt-in. [Hosted extraction](docs/architecture.md#optional-hosted-inference) is also opt-in. The automated demo never requests either integration.

## Architecture

```mermaid
flowchart LR
    UI[React kiosk] --> Proxy[NGINX]
    API --> Speech[Whisper, optional Hindi Vosk and eSpeak NG]
    Proxy --> API[FastAPI REST and WebSocket]
    API --> Safety[Emergency checks]
    Safety -->|Warning sign| Stop[Immediate guidance]
    Safety -->|Continue| Engine[Per-visit state machine]
    Engine --> Directory[Demo hospital directory]
    API --> Booking[Appointment calendar]
    Booking --> Staff[Staff and admin dashboard]
    Booking --> Database[(PostgreSQL)]
    Staff --> Audit[Activity and access log]
    Engine -->|Clinical narrative| Local[Local structured reader]
    Local --> Validate[Check quotations against patient input]
    Validate --> Facts[Patient account and treatment history]
    Engine -->|Explicit ratings and dates| Facts
    Facts --> Next[Prioritize relevant unanswered questions]
    Next --> Engine
    Engine --> Review[Review and correct]
    Review -->|Confirmed| Queue[Encrypted report snapshots]
    Queue --> Database
    Stop -->|Urgent| Queue
    Queue --> Doctor[Authenticated doctor dashboard]
    Doctor --> PDF[In-memory PDF]
    Queue -->|Opt-in only| Notice[Generic report-ready notification]
```

The user interface uses HTTP. Live text clients can also connect to `/api/v1/live`. See [session lifecycle, provider boundaries and safety](docs/architecture.md). See the [legacy audit](docs/legacy-audit.md) for the retired CLI, notebooks and prompt files. The public Git history still requires separate credential remediation. Never reuse a historical credential.

## Local development

Use Python 3.12, uv, Node 24 and npm. For PDF rendering, install Pango, HarfBuzz Subset and DejaVu Sans on the host or use the containers. Run `./scripts/setup-env.sh` once. Run the API and Vite in separate terminals.

```sh
cd backend
uv sync --locked
uv run --env-file ../.env uvicorn app.main:app --reload --no-access-log
```

```sh
cd frontend
npm ci
npm run dev
```

The development server proxies `/api` to port 8000. Direct API documentation is available at [localhost:8000/docs](http://localhost:8000/docs). Use one API worker. Without OPD_DATABASE_URL, local development uses transient SQLite. Compose applies Alembic migrations automatically to PostgreSQL. To use a native Ollama instance, omit `OPD_PROVIDER=rules`. The default local endpoint is `http://localhost:11434`. Keep model traffic on trusted local infrastructure.

## Checks

```sh
(cd backend && uv run --frozen ruff check && uv run --frozen ruff format --check && uv run --frozen mypy app && env -u PYTHONPATH uv run --frozen pytest)
(cd speech && uv sync --locked && uv run --frozen ruff check && uv run --frozen ruff format --check && env -u PYTHONPATH uv run --frozen pytest)
(cd frontend && npm ci && npm run lint && npm run format:check && npm test && npm run build)
# Start the Compose stack before running the browser tests.
export OPD_DOCTOR_PASSWORD=$(sed -n 's/^OPD_DOCTOR_PASSWORD=//p' .env)
export OPD_STAFF_PASSWORD=$(sed -n 's/^OPD_STAFF_PASSWORD=//p' .env)
export OPD_ADMIN_PASSWORD=$(sed -n 's/^OPD_ADMIN_PASSWORD=//p' .env)
(cd frontend && npx playwright install chromium && npm run test:e2e)
unset OPD_DOCTOR_PASSWORD OPD_STAFF_PASSWORD OPD_ADMIN_PASSWORD
```

Set `OPD_TEST_URL` to test another local origin. Set `CHROME_BIN` to use an existing Chrome executable. Push and pull request checks use synthetic data without model downloads. Running the Verify workflow manually also builds the speech worker, downloads the pinned base model and runs the combined voice demo.

See the [interview datasets](docs/data.md), [model comparison](docs/model-comparison.md), [original text baseline](docs/evaluation.md), [speech evaluation](docs/speech-evaluation.md) and [acceptance checks](docs/acceptance.md) for measured results and limitations.

## Delivery phases

| Phase | Deliverable | Status |
| --- | --- | --- |
| 1 | English text screening, corrections, safety, feedback and local model adapter | Implemented |
| 2 | Structured reports, doctor dashboard and PDF | Implemented |
| 3 | Encrypted persistence, roles, consent records and audit trail | Implemented |
| 4 | Hindi and English dialogue with language switching | Implemented |
| 5 | Local speech input, output and recognition recovery | Implemented |
| 6 | Reception, notifications, analytics and integrated evaluation | Implemented |
| 7 | Adaptive patient history, reviewable care timeline and visit preparation | Demo implemented |
