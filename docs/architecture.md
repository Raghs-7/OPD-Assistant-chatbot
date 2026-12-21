# Screening and reception architecture

## Session lifecycle

The React kiosk requests a new visit only after explicit consent. The server records consent time, issues a visit-scoped JWT and indexes the visit by the token digest. The browser keeps the token in component memory. Use a bearer header on all visit operations. The API accepts no patient identifier in the URL.

| Operation | Endpoint | Contract |
| --- | --- | --- |
| Begin | POST `/api/v1/sessions` | Boolean consent and optional language, then token and first prompt |
| Switch language | POST `/api/v1/language` | Set `language` to `en` or `hi`, redisplay the pending question without answering it |
| Respond | POST `/api/v1/turns` | UUID turn ID and 1–1,000 characters of text |
| Rate | POST `/api/v1/feedback` | Rating 1–5, optional comment of up to 500 characters |
| Clear | DELETE `/api/v1/sessions` | Immediately invalidate the bearer and discard its visit |
| Withdraw | DELETE `/api/v1/consent` | Delete the active consent, booking, report and feedback, then invalidate the bearer |
| Live text | WebSocket `/api/v1/live` | First frame `{"type":"authenticate","token":"…"}`, wait for ready, then send the same JSON as the HTTP turns |
| Health | GET `/api/health` | Process liveness and selected configuration. Model availability is independent. |

Each session serializes updates and handles network retries using a turn UUID. Reusing an ID with different content returns a conflict. Visits become inaccessible after 15 minutes without accepted turns. A periodic task removes expired entries. Limit one worker and 128 simultaneous visits by default. The browser clears the displayed conversation on end or idle timeout. Free text in notes or history can be sensitive even if a name was skipped. Never use real patient details in this demo.

## Clinical boundaries

The emergency check runs before routine extraction on every text turn. It examines the current answer and active symptom, including answers such as “it started suddenly”. An urgent match returns an immediate warning and ends routine intake. This demo has no active staff paging. Rules cover a limited English and Hindi vocabulary and may miss indirect expressions or flag benign statements. A lack of alerts gives no assurance of safety.

The warning-sign tests are based on the project brief and informed by [CDC stroke signs](https://www.cdc.gov/stroke/signs-symptoms/index.html), [NHS guidance on sudden severe headaches](https://www.nhs.uk/conditions/subarachnoid-haemorrhage/) and [MedlinePlus information on loss of consciousness](https://medlineplus.gov/ency/article/000022.htm). A clinical team must review rules and local emergency routing before any deployment.

A queue of unanswered fields tracks each symptom independently. Precise rates and broad categories occupy separate fields. Optional skipped fields remain unset. An edit can change or remove an observation during review. Patient responses are displayed as text.

## Local inference

The vocabulary and feature rules handle recognized input without waiting for inference. Only unresolved symptom descriptions are eligible for a local model request. Profile answers, the full transcript and patient state are excluded. Pattern-based exclusions are not a de-identification guarantee.

The Ollama adapter requests structured JSON, checks that each supporting phrase exists in the input and restricts labels to recognized symptoms. Only the patient can accept a suggested label. Raw generated prose is never displayed or executed. A malformed response gets one retry within a shared time budget. Unavailable models, timeouts and invalid replies lead to a clarification prompt. `OPD_PROVIDER=rules` disables inference entirely.

The development port should stay local. Do not share the container network or expose the API externally.

## Optional hosted inference

Local Ollama is the default. The alternatives are rules alone and an HTTPS chat-completions adapter that requests a strict JSON schema. For the hosted adapter, set `OPD_PROVIDER=hosted`, `OPD_HOSTED_ENDPOINT` (the full HTTPS endpoint), `OPD_HOSTED_MODEL` and `OPD_HOSTED_TOKEN` in the private environment. Rebuild both backend and frontend. Vite receives only the provider name at build time. For local Vite development set `VITE_OPD_PROVIDER=hosted` as well.

With this configuration the patient sees a second, unchecked consent box. The server requires `hosted_consent: true` when the visit begins. Declining it keeps screening on deterministic rules. An opted-in visit uses notice version `demo-v2-hosted`. Only unrecognized English symptom turns are eligible, after safety and directory handling. The adapter sends that turn and extraction instructions in one request, rejects unsupported or ungrounded labels, and asks patients to confirm suggestions. It never gets the report, the full history or audio. The turn itself may contain sensitive information. Never use real patient data. Evaluate provider safeguards, contracts, costs and retention before enabling this integration. Automated checks use a mock transport.

## Reception and scheduling

`GET /api/v1/reception?language=hi` or `en` returns only public questions and answers. [The seeded directory](../backend/app/services/reception/hospital.json) is fictional. Waiting times are static demo estimates. Typed and confirmed speech turns use the same keyword lookup after emergency checks and before extraction. A matched request returns the published answer with the same pending question. No reception answer is inserted into clinical notes. Unrecognized wording can still be misclassified. Always review the report.

| Operation | Patient | Staff and administrator |
| --- | --- | --- |
| View current appointments and available times | GET `/api/v1/appointments` | GET `/api/v1/operations/appointments` |
| Reserve an available slot | POST `/api/v1/appointments` | Patient action |
| Confirm | POST `/api/v1/appointments/confirm` | POST `/api/v1/operations/appointments/{id}/confirm` |
| Change time | POST `/api/v1/appointments/reschedule` | POST `/api/v1/operations/appointments/{id}/reschedule` |

A single demo room has 30-minute slots from 09:00 to 17:00 IST every day, within 24 hours of consent. The API uses timezone-aware timestamps. A change supplies both `previous` and `starts_at`, resets confirmation and rejects stale writes with HTTP 409. Row locks and unique constraints prevent duplicate patient bookings and competing reservations for one slot. A patient can act only on their active visit. Staff see booking references and times. A reference never authenticates a patient. Calendar updates require an explicit action in the UI.

## Report lifecycle

Successful review confirmation produces a snapshot of the patient's answers. Urgent interruptions produce an immediate partial snapshot with a verbatim warning phrase. An unfinished session creates no report. The snapshot excludes the raw transcript, pending questions and model suggestions. Replaying the same final turn cannot create duplicates.

The doctor dashboard reads summary metadata and fetches the details for one selected report. Report generation deterministically assembles confirmed fields into Pydantic JSON. This avoids adding unreported symptoms or medical advice through generated prose. The same snapshot drives the web view and the escaped, offline HTML-to-PDF renderer. The API regenerates each PDF in memory. Neither its filename nor its URL contains a patient name.

| Endpoint | Action |
| --- | --- |
| POST `/api/v1/auth/login` | Verify local team credentials and issue a 15-minute, memory-only session |
| GET `/api/v1/reports` | Read the queue, urgent and unreviewed first |
| GET `/api/v1/reports/{id}` | Read a single report |
| POST `/api/v1/reports/{id}/review` | Record the first review timestamp |
| GET `/api/v1/reports/{id}/pdf` | Download an A4 PDF |
| POST `/api/v1/auth/logout` | Revoke a token |

See [security and compliance](security.md) for retention and data boundaries. Alembic manages the PostgreSQL schema. Operations routes under `/api/v1/operations` expose aggregate `GET /usage` to staff and administrators. Only administrators can inspect `GET /audit` or erase a record with `DELETE /reports/{id}`.

## Multilingual turns

The service detects Devanagari and Latin letters per turn. Numeric answers keep the previous language. The language menu also refreshes the pending question without changing the intake. Known symptom labels, frequency categories, units, numbers and control words map to the same canonical fields in both languages. Free-form notes, names and warning quotes retain the original wording. The local model only receives eligible unresolved English symptom text.

This is a bounded vocabulary. A script cannot identify every language and the rules can miss negation, transliterated Hindi, accents, mixed-language phrases or urgent descriptions. Ask for clarification on an unsupported response. Never infer that no alert means the person is safe.

To prepare another locale such as Tamil or Bengali, add a validated pack alongside `backend/app/services/languages/hi.json` with a script matcher, numeral map, symptom and alert patterns, labels, review units and prompts. Add matching kiosk copy, menu metadata, fonts and speech coverage. Review grammar and safety with native speakers and a clinical team, then run the switch, denial, emergency and PDF tests for that language before enabling it.

## Speech

Microphone input creates an editable draft. The normal text endpoint alone advances intake, keeping retry and correction semantics identical. The backend verifies the visit before and after asynchronous voice processing and rejects a result if the question changed. Audio is processed in memory, with bounded uploads and no audio columns. See [worker setup and protocol](../speech/README.md) and [synthetic voice results](speech-evaluation.md).
