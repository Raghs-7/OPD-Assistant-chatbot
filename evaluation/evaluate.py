"""Reproducible text-only baseline. Run from backend with uv and PYTHONPATH=."""

import json
from pathlib import Path

from app.services.conversation import Intake, advance
from app.services.reports import build_report
from app.services.safety import emergency_message
from app.services.screening import extract_symptoms

ROOT = Path(__file__).resolve().parent


def main():
    cases = json.loads((ROOT / "cases.json").read_text())
    true = extra = missed = alerts = negatives = false_alerts = caught = correct = fields = 0
    failures = []
    for index, case in enumerate(cases, 1):
        text = case["first"]
        expected = set(case["labels"])
        actual = set(extract_symptoms(text))
        true += len(actual & expected)
        extra += len(actual - expected)
        missed += len(expected - actual)
        urgent = bool(emergency_message(text))
        if case.get("urgent"):
            alerts += 1
            caught += urgent
        else:
            negatives += 1
            false_alerts += urgent
        if actual != expected or urgent != case.get("urgent", False):
            failures.append(
                f"- Case {index} expected {sorted(expected)}, produced {sorted(actual)}, urgent={urgent}."
            )
        if "answers" not in case:
            continue
        state = Intake()
        for message in [text, *case["answers"]]:
            prompt = advance(state, message, [])
        assert prompt.complete, f"Case {index} did not complete"
        report = build_report(state).model_dump()
        for key, value in case["expected"].items():
            item = report
            for part in key.split("."):
                item = item[int(part) if part.isnumeric() else part]
            fields += 1
            correct += item == value
            if item != value:
                failures.append(f"- Case {index} field {key} differs from the reference.")
    result = f"""# English text baseline

Reproduce from `backend/` with `PYTHONPATH=. uv run --frozen python ../evaluation/evaluate.py`.

This development set contains {len(cases)} synthetic first messages, including two complete reference dialogues. Extraction compares sets of canonical symptom labels per message. Alert checks are reported separately. Report checks compare specific reference fields exactly, including deliberately unknown values.

| Measure | Observed |
| --- | --- |
| Symptom micro-F1 | {2 * true / (2 * true + extra + missed):.3f} |
| Correct / extra / missed symptom labels | {true} / {extra} / {missed} |
| Required emergency interruptions | {caught}/{alerts} |
| Unwanted interruptions | {false_alerts}/{negatives} |
| Exact reference fields in completed reports | {correct}/{fields} |

## Differences

{chr(10).join(failures) or "No differences on these examples."}

Only the deterministic English text path was measured. The set includes familiar acceptance examples, so this is regression evidence. It does not estimate clinical sensitivity, speech accuracy, or model performance on new patients.
"""
    (ROOT.parent / "docs/evaluation.md").write_text(result)
    print(result)


if __name__ == "__main__":
    main()
