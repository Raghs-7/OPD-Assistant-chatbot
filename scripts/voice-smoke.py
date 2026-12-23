"""Exercise Meera's synthetic voice intake through the local kiosk proxy."""

import argparse
import io
import json
import os
import re
import subprocess
import wave
from contextlib import closing
from http.client import HTTPConnection
from pathlib import Path
from time import perf_counter
from urllib.parse import urlsplit
from uuid import uuid4

MEERA = "I have been feeling dizzy for a few days, and my vision is blurry."


def check(condition, message):
    if not condition:
        raise SystemExit(message)


def wav(pcm):
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as audio:
        audio.setparams((1, 2, 16000, 0, "NONE", "PCM"))
        audio.writeframes(pcm)
    return buffer.getvalue()


def fixture():
    # Reuse the worker's resampler and voice data. No host media packages or files.
    generate = """
import io, subprocess, sys
from faster_whisper.audio import decode_audio

audio = subprocess.check_output(
    ["espeak-ng", "-v", "en-gb", "-s", "135", "--stdout", "--stdin"], input=sys.stdin.buffer.read()
)
samples = decode_audio(io.BytesIO(audio), sampling_rate=16000)
sys.stdout.buffer.write((samples * 32768).clip(-32768, 32767).astype("<i2").tobytes())
"""
    pcm = subprocess.check_output(
        ["docker", "compose", "exec", "-T", "speech", "python", "-c", generate],
        cwd=Path(__file__).resolve().parents[1],
        input=MEERA.encode(),
        timeout=30,
    )
    return wav(pcm)


def seconds(audio):
    with wave.open(io.BytesIO(audio), "rb") as stream:
        frames = stream.getnframes()
        data = stream.readframes(frames)
        size = frames * stream.getsampwidth() * stream.getnchannels()
        check(len(data) == size and any(data), "Missing, truncated or silent WAV audio")
        return frames / stream.getframerate()


def words(text):
    return re.findall(r"[a-z]+", text.lower().replace("’", "'").replace("i've", "i have"))


def exercise(origin, clip, full=False):
    # Direct HTTP connections ignore HTTP_PROXY and never follow redirects with a token.
    host = "127.0.0.1" if origin.hostname == "localhost" else origin.hostname
    token = None

    def call(path, body=None, method="POST", *, bearer=None):
        headers = {}
        if bearer is None:
            bearer = token
        if bearer:
            headers["Authorization"] = f"Bearer {bearer}"
        if isinstance(body, bytes):
            headers["Content-Type"] = "audio/wav"
        elif body is not None:
            headers["Content-Type"] = "application/json"
            body = json.dumps(body).encode()
        with closing(HTTPConnection(host, origin.port, timeout=55)) as conn:
            conn.request(method, f"/api/v1/{path}", body, headers)
            response = conn.getresponse()
            check(
                response.status in (200, 201, 204),
                f"{path} returned HTTP {response.status}",
            )
            if response.status == 204:
                return None
            if path.endswith("/pdf"):
                return response.read()
            if method == "DELETE":
                check(response.status == 204, "Consent withdrawal failed")
                return
            if path == "speech/synthesize":
                check(
                    response.headers.get_content_type() == "audio/wav",
                    "Expected WAV output",
                )
                return response.read()
            return json.load(response)

    def turn(text):
        return call("turns", {"text": text, "turn_id": str(uuid4())})

    def login(role):
        key = f"OPD_{role.upper()}_PASSWORD"
        password = os.environ.get(key)
        check(password, f"Set {key} from the local demo environment.")
        return call("auth/login", {"username": role, "password": password}, bearer="")[
            "access_token"
        ]

    def complete_visit():
        directions = turn("न्यूरोलॉजी विभाग कहाँ है?")
        check(
            "204" in directions["text"] and directions["field"] == "duration",
            "Reception lost intake progress",
        )
        slots = call("appointments", method="GET")["slots"]
        check(len(slots) >= 2, "This test needs two available demo slots.")
        # Use the last slots to avoid crossing a half-hour boundary during this check.
        reservation = call("appointments", {"starts_at": slots[-1]})["appointment"]
        moved = call(
            "appointments/reschedule",
            {"starts_at": slots[-2], "previous": reservation["starts_at"]},
        )["appointment"]
        confirmed = call("appointments/confirm", {"starts_at": moved["starts_at"]})["appointment"]
        check(
            confirmed["confirmed"] and confirmed["id"] == reservation["id"],
            "Appointment confirmation failed",
        )
        check(turn("one week")["field"] == "severity", "Expected blurred vision severity")
        check(turn("4")["field"] == "frequency", "Expected blurred vision frequency")
        review = turn("Rarely")
        # History questions depend on previous answers. Follow the actual prompt so
        # declining optional details can never put a name into the wrong field.
        profile = {"name": "Meera", "age": "35", "gender": "Female"}
        for _ in range(14):
            field = review["field"]
            if field == "review":
                break
            check(field in {*profile, "followup"}, f"Unexpected interview field {field}")
            review = turn(profile.get(field, "Skip"))
        check(review["field"] == "review" and "Meera" in review["text"], "Incomplete review")
        doctor = login("doctor")
        try:

            def reports():
                return call("reports", method="GET", bearer=doctor)

            existing = {row["id"] for row in reports()}
            check(turn("Confirm")["complete"], "Confirmation failed")
            call("feedback", {"rating": 5, "comment": "Synthetic demonstration"})
            new = [
                row["id"]
                for row in reports()
                if row["name"] == "Meera" and row["id"] not in existing
            ]
            check(len(new) == 1, "Expected one confirmed report")
            path = f"reports/{new[0]}"
            report = call(path, method="GET", bearer=doctor)
            check(
                [(s["name"], s["severity"]) for s in report["symptoms"]]
                == [("dizziness", 7), ("blurred vision", 4)],
                "Report symptom mismatch",
            )
            check(
                call(path + "/pdf", method="GET", bearer=doctor).startswith(b"%PDF-"),
                "Expected PDF",
            )
            check(call(path + "/review", bearer=doctor)["reviewed_at"], "Review failed")
            print(
                "Reception, rescheduling, consented report, feedback, doctor review and PDF passed."
            )
        finally:
            call("auth/logout", bearer=doctor)

    session = call("sessions", {"consent": True, "language": "en"})
    token = session["token"]
    try:
        start = perf_counter()
        draft = call("speech/transcribe", clip)
        elapsed = perf_counter() - start
        check(not draft["repeat"] and draft["language"] == "en", "Meera needs a repeat")
        check(
            words(draft["text"]) == words(MEERA),
            "Meera's normalized words did not match",
        )
        check(
            call("language", {"language": "en"}) == session["prompt"],
            "Draft advanced intake",
        )
        print(
            f"ASR matched all {len(words(MEERA))} words in {seconds(clip):.2f}s of synthetic audio. "
            f"Request took {elapsed:.2f}s, confidence score {draft['confidence']:.3f}."
        )

        prompt = turn(draft["text"])
        check(
            prompt["field"] == "severity"
            and "dizziness" in prompt["text"]
            and "1 to 10" in prompt["text"]
            and prompt["choices"] == [str(n) for n in range(1, 11)],
            "Expected the dizziness severity question and scale",
        )
        silence = call("speech/transcribe", wav(bytes(16000 * 2)))
        check(silence["repeat"] and not silence["text"], "Silence should request a repeat")
        check(
            call("language", {"language": "en"}) == prompt,
            "Silence changed the question",
        )

        english = call("speech/synthesize")
        hindi = call("language", {"language": "hi"})
        check(
            hindi["field"] == "severity" and "चक्कर" in hindi["text"],
            "Hindi lost context",
        )
        translated = call("speech/synthesize")
        check(english != translated, "English and Hindi recordings were identical")
        print(
            f"Spoken severity prompts lasted {seconds(english):.2f}s (en), {seconds(translated):.2f}s (hi)."
        )

        check(turn("7")["field"] == "frequency", "Severity was not retained")
        second = turn("Occasionally")
        check(
            second["field"] == "duration" and "blurred vision" in second["text"],
            "Blurred vision did not survive the follow-ups",
        )
        if full:
            complete_visit()
    finally:
        call("consent", method="DELETE")
    print("Meera, silence fallback, language switching and consent withdrawal passed.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("origin", nargs="?", default="http://127.0.0.1:8080")
    parser.add_argument(
        "wav",
        nargs="?",
        type=Path,
        help="Synthetic Meera WAV, otherwise generated in Compose",
    )
    parser.add_argument(
        "--full",
        action="store_true",
        help="Include reception, appointment, feedback and doctor review. Requires OPD_DOCTOR_PASSWORD.",
    )
    args = parser.parse_args()
    check(
        re.fullmatch(r"http://(?:127\.0\.0\.1|localhost|\[::1\])(?::[0-9]{1,5})?/?", args.origin),
        "Use a local HTTP kiosk origin",
    )
    exercise(urlsplit(args.origin), args.wav.read_bytes() if args.wav else fixture(), args.full)
