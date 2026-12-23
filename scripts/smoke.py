"""Exercise public HTTP routes through the kiosk proxy with synthetic data only."""

import json
import sys
from urllib.request import Request, urlopen
from uuid import uuid4

base = (sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8080").rstrip("/")


def call(path, body=None, token=None, method="POST"):
    headers = {"Content-Type": "application/json"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    data = json.dumps(body).encode() if body is not None else None
    request = Request(f"{base}/api/{path}", data, headers, method=method)
    with urlopen(request, timeout=55) as response:
        return json.load(response) if response.status != 204 else None


def screen(answers):
    token = call("v1/sessions", {"consent": True})["token"]
    try:
        for text, expected in answers:
            prompt = call("v1/turns", {"text": text, "turn_id": str(uuid4())}, token)
            assert prompt["field"] == expected, (text, prompt)
        return prompt
    finally:
        call("v1/sessions", token=token, method="DELETE")


if __name__ == "__main__":
    assert call("health", method="GET")["status"] == "ok"
    review = screen(
        [
            ("I have been having frequent headaches and dizziness.", "frequency"),
            ("3 times per week", "severity"),
            ("7/10", "duration"),
            ("Three days", "duration"),
            ("A few days", "severity"),
            ("5", "frequency"),
            ("Occasionally", "followup"),
            ("Review now", "review"),
        ]
    )
    assert all(x in review["text"] for x in ["Headache", "3 times per week", "7/10", "Dizziness"])
    assert screen([("My face is drooping", "complete")])["urgent"]
    switched = screen(
        [("मुझे सिर दर्द हो रहा है।", "duration"), ("It's been three days now.", "severity")]
    )
    assert switched["language"] == "en" and "headache" in switched["text"]
    story = screen(
        [
            ("My palms feel as if little motors are running under my skin.", "followup"),
            ("Review now", "review"),
        ]
    )
    assert "motors" in story["text"] and story["preparation"]
    print("Health, consent, Ravi intake, review, emergency alert and Hindi to English passed.")
