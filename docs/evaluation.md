# English text baseline

Reproduce from `backend/` with `PYTHONPATH=. uv run --frozen python ../evaluation/evaluate.py`.

This development set contains 21 synthetic first messages, including two complete reference dialogues. Extraction compares sets of canonical symptom labels per message. Alert checks are reported separately. Report checks compare specific reference fields exactly, including deliberately unknown values.

| Measure | Observed |
| --- | --- |
| Symptom micro-F1 | 0.980 |
| Correct / extra / missed symptom labels | 24 / 0 / 1 |
| Required emergency interruptions | 6/6 |
| Unwanted interruptions | 0/15 |
| Exact reference fields in completed reports | 15/15 |

## Differences

- Case 15 expected ['dizziness'], produced [], urgent=False.

Only the deterministic English text path was measured. The set includes familiar acceptance examples, so this is regression evidence. It does not estimate clinical sensitivity, speech accuracy, or model performance on new patients.
