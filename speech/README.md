# Local speech worker

The kiosk proxy forwards voice requests to the authenticated FastAPI service. The internal speech worker runs on CPU and has no published port. [faster-whisper](https://github.com/SYSTRAN/faster-whisper) runs the multilingual base model in int8. [eSpeak NG](https://github.com/espeak-ng/espeak-ng) supplies offline English and Hindi voices. The voices sound synthetic. Recognition models load on first use. See `app/engines.py` for the recognizer and synthesizer interfaces.

## Setup

Run the following from the repository root after generating the private environment.

```sh
docker compose build speech
docker compose run --rm speech-download
docker compose up -d --build --wait backend frontend postgres speech
python3 scripts/voice-smoke.py
```

The download command fetches four model files from a pinned [Systran faster-whisper-base revision](https://huggingface.co/Systran/faster-whisper-base/tree/ebe41f70d5b6dfa9166e2c581c45c9c0cfc57b66). It checks each SHA-256 digest before replacing a file. The running worker mounts the volume read-only and never requests weights. Without a model, synthesis and typing still work. A missing model yields a recoverable transcription error. To inspect readiness, run

```sh
docker compose exec speech python -c "from urllib.request import urlopen; print(urlopen('http://localhost:8001/health').read())"
```

For local development set `SPEECH_MODEL_DIR` to a writable model directory, install eSpeak NG and libgomp, then use Python 3.12 and uv from this directory.

```sh
uv sync --locked
uv run python download.py
uv run uvicorn app.main:app --port 8001 --no-access-log
uv run --frozen pytest -q
```

## Optional second pass for Hindi

Install the base model first. To add [Vosk small Hindi 0.22](https://alphacephei.com/vosk/models), run this command from the repository root.

```sh
docker compose run --rm speech-download python download.py --hindi
```

The installer checks the archive digest, extracts only the expected files, checks each file and places the result in `/models/hi` on the shared model volume. It refuses to replace an existing unverified directory. For development outside Docker, set `SPEECH_HINDI_DIR` to an unused directory under a writable parent, run `uv run python download.py --hindi` from `speech/`, and keep that environment variable set when starting the worker. The health endpoint reports the availability of the base model only.

Select **हिन्दी** in the kiosk before recording. The worker keeps confident English turns so the patient can switch languages. For an unclear recording in Hindi mode, it can retry with Vosk. A Vosk draft must contain only Devanagari text, digits or spaces, match the decoder's word list and score at least 0.90 on every word. If the checks fail, repeat the answer or type it. Verify all drafts, especially numbers and negations. Neither engine provides a calibrated probability of correctness.

## Boundaries

- A consented visit can post up to 30 seconds of mono 16-bit PCM sampled at 16 kHz to `/api/v1/speech/transcribe`. Both services check the exact WAV header and length. Only the recording and language hint reach the worker. The proxy disables request and response buffering on voice routes. Use localhost or a trusted HTTPS origin for microphone access.
- Whisper detects a language per recording and can use the selected language for short ambiguous replies. The API uses a threshold of 0.55 for Whisper drafts, based on the minimum of language confidence and segment estimates for speech presence and transcription quality. Silence, unsupported output or low scores prompt a retry when no acceptable draft is available. The patient always reviews and sends a transcript as a separate turn.
- An urgent phrase in a returned draft triggers visible guidance before confirmation. Only a submitted turn can create the urgent report. No message is dispatched and no clinician is paged.
- `/api/v1/speech/synthesize` accepts a session bearer and reads the current prompt. It skips private answer lines at review. Read-aloud is opt-in. The application does not save audio. Use headphones in shared spaces and never test with real patient data.
