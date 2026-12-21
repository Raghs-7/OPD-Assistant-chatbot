# Speech regression checks

For a repeatable local run, follow the [worker instructions](../speech/README.md). The script uses a fictional utterance, requires a loopback origin and withdraws the test consent. No recordings are checked into the repository.

| Check | Observed in Compose |
| --- | --- |
| Meera, synthetic British English voice, 135 words per minute | All 14 reference words matched after case, contraction and punctuation normalization on a 4.65 second input. The heuristic score on this run was 0.727. |
| Intake after confirming the draft | Asked for dizziness severity on a 1–10 scale. Retained blurred vision for separate follow-ups. |
| One second of silence | Requested another attempt. The pending question stayed unchanged. |
| Speech output | Both language selections returned distinct, non-silent WAV files. The severity questions lasted 6.42 seconds in English and 7.53 seconds in Hindi. |
| Whisper-only Hindi input | Three recordings of “मुझे सिर दर्द हो रहा है।” at 135, 145 and 155 words per minute all requested another attempt. No incorrect draft was submitted. |
| Hindi to English | A language switch preserved the current symptom and severity field. Automated browser coverage also switches languages during text entry. |

These are selected synthetic regression cases. They cannot estimate recognition or intelligibility in a hospital. In exploratory tests another English rendering changed “dizzy” to “busy” even at high confidence, and a short synthetic Hindi headache recording was identified as Thai. The worker rejects unsupported detections. Editable drafts and text input remain essential. No live patient recordings or human listening study were used. Evaluate accent, noise, disability access, safety-critical omissions and clinician-reviewed translations before considering use outside this demo.

## Optional Hindi second pass

We ran the local speech worker with multilingual Whisper base, Vosk small Hindi 0.22 and Hindi selected. A separate set of ten synthetic Hindi utterances used the Piper `hi_IN-pratham-medium` voice for testing only. We removed terminal punctuation when comparing text. Five drafts matched exactly, five requested a repeat and no incorrect draft was accepted on this small set. These results use different voices and examples from the Whisper-only check above, so they cannot establish an improvement rate.

| Input | Worker outcome |
| --- | --- |
| मुझे सिर दर्द हो रहा है। | Repeat |
| मुझे चक्कर आ रहे हैं। | Repeat |
| मुझे धुंधला दिखाई दे रहा है। | Exact |
| तीन दिन से। | Exact |
| सात। | Repeat |
| आज सुबह से। | Exact |
| मुझे अचानक सिर में तेज दर्द हुआ। | Exact |
| मुझे हाथों में झुनझुनी हो रही है। | Exact |
| मुझे सिर दर्द नहीं है। | Repeat |
| मुझे दो हफ्ते से चक्कर आ रहे हैं। | Repeat |

We replayed four of these clips through the Compose kiosk API. The headache prompted a repeat, the blurred-vision draft prompted a duration question after submission, the three-day answer advanced to severity, and the sudden severe headache triggered a warning on the draft and an urgent report after submission.

The course headache example passes as text. Spoken Hindi remains experimental. Always offer keyboard entry and immediate staff assistance, particularly when an urgent symptom could be missed. No Piper model or generated recording is distributed with the application.
