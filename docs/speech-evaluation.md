# Speech regression checks

For a repeatable local run, follow the [worker instructions](../speech/README.md). The script uses a fictional utterance, requires a loopback origin and withdraws the test consent. No recordings are checked into the repository.

| Check | Observed in Compose |
| --- | --- |
| Meera, synthetic British English voice, 135 words per minute | All 14 reference words matched after case, contraction and punctuation normalization on a 4.65 second input. The heuristic score on this run was 0.727. |
| Intake after confirming the draft | Asked for dizziness severity on a 1–10 scale. Retained blurred vision for separate follow-ups. |
| One second of silence | Requested another attempt. The pending question stayed unchanged. |
| Speech output | Both language selections returned distinct, non-silent WAV files. The severity questions lasted 6.42 seconds in English and 7.53 seconds in Hindi. |
| Synthetic Hindi input | Three recordings of “मुझे सिर दर्द हो रहा है।” at 135, 145 and 155 words per minute all requested another attempt. No incorrect draft was submitted. |
| Hindi to English | A language switch preserved the current symptom and severity field. Automated browser coverage also switches languages during text entry. |

These are selected synthetic regression cases. They cannot estimate recognition or intelligibility in a hospital. In exploratory tests another English rendering changed “dizzy” to “busy” even at high confidence, and a short synthetic Hindi headache recording was identified as Thai. The worker rejects unsupported detections. Editable drafts and text input remain essential. No live patient recordings or human listening study were used. Evaluate accent, noise, disability access, safety-critical omissions and clinician-reviewed translations before considering use outside this demo.
