# Text screening architecture

## Session lifecycle

The React kiosk requests a new visit only after explicit consent. The server records consent time, issues a visit-scoped JWT and indexes the visit by the token digest. The browser keeps the token in component memory. Use a bearer header on all visit operations. The API accepts no patient identifier in the URL.

| Operation | Endpoint | Contract |
| --- | --- | --- |
| Begin | POST `/api/v1/sessions` | Boolean consent and optional language, then token and first prompt |
| Switch language | POST `/api/v1/language` | Set `language` to `en` or `hi`, redisplay the pending question without answering it |
| Respond | POST `/api/v1/turns` | UUID turn ID and 1–1,000 characters of text |
| Rate | POST `/api/v1/feedback` | Rating 1–5, optional comment of up to 500 characters |
| Clear | DELETE `/api/v1/sessions` | Immediately invalidate the bearer and discard its visit |
| Withdraw | DELETE `/api/v1/consent` | Delete the active consent, report and feedback, then invalidate the bearer |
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

## Report lifecycle

Successful review confirmation produces a snapshot of the patient's answers. Urgent interruptions produce an immediate partial snapshot with a verbatim warning phrase. An unfinished session creates no report. The snapshot excludes the raw transcript, pending questions and model suggestions. Replaying the same final turn cannot create duplicates.

The doctor dashboard reads summary metadata and fetches the details for one selected report. The same Pydantic snapshot drives the web view and the escaped, offline HTML-to-PDF renderer. The API regenerates each PDF in memory. Neither its filename nor its URL contains a patient name.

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
