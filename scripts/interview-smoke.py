"""Synthetic interview through the local model, encrypted queue and doctor PDF."""

import json
import os
import re
import sys
from http.client import HTTPConnection
from urllib.parse import urlsplit
from uuid import uuid4

ORIGIN = (sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8080").rstrip("/")
if not re.fullmatch(r"http://(localhost|127\.0\.0\.1)(:\d+)?", ORIGIN):
    raise SystemExit("Use a local demonstration server.")
url = urlsplit(ORIGIN)


def call(route, body=None, token=None, method="GET"):
    http = HTTPConnection(url.hostname, url.port, timeout=55)
    try:
        headers = {"Content-Type": "application/json"}
        if token:
            headers["Authorization"] = f"Bearer {token}"
        http.request(
            "POST" if body is not None else method,
            "/api/v1/" + route,
            json.dumps(body) if body is not None else None,
            headers,
        )
        response = http.getresponse()
        if response.status >= 300:
            raise RuntimeError(f"{route} returned {response.status}")
        data = response.read()
        if route.endswith("/pdf"):
            return data
        return json.loads(data) if data else None
    finally:
        http.close()


def exercise():
    password = os.environ["OPD_DOCTOR_PASSWORD"]
    patient = call("sessions", {"consent": True})["token"]
    doctor = None

    def say(answer):
        prompt = call("turns", {"turn_id": str(uuid4()), "text": answer}, patient)
        assert prompt["interview"] and not prompt["limited"], "Check your local model and timeout."
        if prompt["field"] != "review":
            print(prompt["text"], flush=True)
        return prompt

    try:
        say(
            "Whenever I wake up my head feels really heavy and sometimes I feel like the whole room is moving. This has been happening for almost two months."
        )
        say("I went to a doctor near my house last month and he gave me some tablets.")
        say("I think it was Vertin 16. I took it for a week.")
        say("The spinning stopped but the heaviness was still there.")
        say("After four or five days the spinning started again.")
        review = say("Review now")
        assert review["preparation"] and "Vertin 16" in review["text"]
        doctor = call("auth/login", {"username": "doctor", "password": password})["access_token"]
        existing = {r["id"] for r in call("reports", token=doctor)}
        assert say("Confirm")["complete"]
        added = [r for r in call("reports", token=doctor) if r["id"] not in existing]
        assert len(added) == 1
        path = "reports/" + added[0]["id"]
        report = call(path, token=doctor)
        assert not {"diagnosis", "advice", "prescription"} & report.keys()
        for kind, phrase in [
            ("description", "heavy"),
            ("visit", "doctor"),
            ("treatment", "Vertin 16"),
            ("response", "heaviness"),
            ("recurrence", "four or five days"),
        ]:
            assert any(o["kind"] == kind and phrase in o["text"] for o in report["observations"]), (
                kind
            )
        assert call(path + "/pdf", token=doctor).startswith(b"%PDF")
        print(
            "Prior care, uncertain medicine, partial relief, recurrence, preparation and PDF verified."
        )
    finally:
        call("consent", token=patient, method="DELETE")
        if doctor:
            call("auth/logout", {}, doctor)


if __name__ == "__main__":
    exercise()
