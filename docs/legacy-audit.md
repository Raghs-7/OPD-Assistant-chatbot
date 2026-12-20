# Legacy repository audit

Scope covers all 14 tracked files at `6e10476` and a separate check of historical credential exposure. This was a source review. No legacy credential was tested, no live patient database was opened, and no messages were sent.

| File | What the implementation shows |
| --- | --- |
| `README.md` | A desktop Python setup with manual edits to connection settings. No automated deployment or acceptance suite. |
| `main_patient.py` | CLI intake with duration, severity and frequency validation, local PDF generation, MongoDB writes, microphone recording, Google speech recognition, language selection, Google translation and gTTS playback. Name and contact are encrypted before insert, other demographics and clinical answers remain exposed. Audio files and a predictable PDF filename create residual-data and overwrite risks. |
| `Module1.ipynb` | Exploratory rule-based extraction and examples. Useful regression ideas, with no tested API contract. |
| `symptoms.py` | Local Ollama chat calls, vocabulary loading and model-output repair. Model-derived data can reach Python `eval`. This is an unsafe trust boundary. Preserve local inference and replace parsing with schema validation and explicit confirmation. |
| `Symptom.csv`, `neurological_symptoms.csv` | Terminology lists combined by the extractor. Vocabulary alone cannot establish a diagnosis or determine emergency routing. |
| `example.txt`, `example1.txt`, `example2.txt` | Prompt examples, with the latter two referenced by the inference script. These examples do not measure accuracy. |
| `admin.py` | Account creation, login, record search, reports and deletion including bulk operations. Security depends on local menu flow and reversible credential handling. |
| `doctor.py` | Separate sign-in, password changes and patient queries. No shared access policy or enforceable assignment boundary across applications. |
| `mail3.py` | SMTP multipart mail and attachments. An exposed mail credential and unprotected document delivery put reports at risk. |
| `user_experience.py` | WhatsApp browser and desktop automation. Depends on a logged-in session, focus and timing. It cannot reliably enforce recipient verification or consent. |
| `requirement.txt` | Unpinned and incomplete, including missing dependencies for HTTP requests, data processing and desktop automation. |

## Risk priorities

1. Treat historically published Atlas and Gmail credentials as compromised. Revoke or rotate them, check access and sending logs, restrict the replacement account and never reuse old key material. Coordinate any history rewrite separately. This branch does not rewrite history.
2. Avoid executing the original scripts against live services. Eliminate execution of generated text, global database connections, recoverable user passwords and unattended messaging.
3. Keep transcripts, microphone input, exported files and sensitive logs off shared disks. Avoid sending patient input to third-party speech or translation services without an approved data flow.
4. Verify consent, role checks, auditability, language switching, failure recovery and emergency interruption across the entire patient-to-doctor workflow. A selected language and a speech function do not establish reliable turn-by-turn language switching or low-confidence recovery.

The old tree had no web UI, HTTP service, appointment workflow, CI, repeatable synthetic evaluation or container deployment. The new architecture retains the per-symptom questions, report content and local model boundary. The credentials and retired scripts remain outside the active application.
