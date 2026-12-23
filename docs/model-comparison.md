# Local history extraction comparison

We compared two small Qwen2.5 Instruct models on the same messages before adding any dialogue or report safeguards. The 3B model passed one more development probe than the 1.5B model in both runs. Both models incorrectly labeled all four negative probes as current complaints when given the expanded examples. **A matching quotation alone is insufficient evidence that a patient has a symptom.** The patient may be denying it, asking about it or describing a relative. Preserve the context, allow corrections and require review before treating a suggestion as a confirmed report entry.

## Observations

Each cell is a count of matching inputs. Time is the median elapsed time per development probe, including a local model request and response validation.

| Qwen2.5 Instruct | Prompt | Positive probes | Negative probes | All probes | Median | Prior history section | Medication section |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 3B | Base | 15/20 | 0/4 | 15/24 | 0.58 s | 6/36 | 3/15 |
| 3B | Expanded | 15/20 | 0/4 | 15/24 | 0.62 s | 13/36 | 8/15 |
| 1.5B | Base | 13/20 | 1/4 | 14/24 | 0.29 s | 16/36 | 4/15 |
| 1.5B | Expanded | 14/20 | 0/4 | 14/24 | 0.31 s | 17/36 | 5/15 |

The expanded prompt improved counts on the two external sections for both models. It left the total development score unchanged and changed which cases passed. Both models failed the combined episode length and frequency check on probe 8, and missed the required test label on probe 15, in both runs. Neither configuration establishes reliable unsupervised extraction. We did not fine-tune any weights.

## Scoring

[The benchmark](../evaluation/interview.py) calls [the structured reader](../backend/app/providers/history.py) directly, with no prior conversation. The base system prompt includes one worked example. The expanded prompt adds seven [annotated MTS-Dialog training excerpts](data.md#extraction-examples) and three synthetic negative examples covering denial, a question and a request for advice. Both runs use temperature zero, a JSON schema, up to 850 generated tokens and a check that each retained quote appears in the input.

- **Development probes** comprise 24 short English, Hindi and Hinglish messages. Each receives a question topic. A positive probe passes when every required field has a quotation containing the expected substring, ignoring case. Extra facts do not lower the score. A negative probe passes only when no current complaint is extracted. The four negative cases cover family history, denied symptoms, a question about disease and a request for medication. That check does not score every possible inappropriate output.
- **External checks** use the [filtered MTS-Dialog test partitions](data.md#processing-and-split-checks). We joined patient turns per dialogue, retained inputs up to 1,000 characters and set the question topic to `symptoms`. Doctor turns, section headings and reference summaries were withheld. A history-section match requires at least one `history` fact. A medication-section match requires a `medications` or `treatment` fact. This weak proxy does not verify which medicine, who took it, the timing or the outcome. A higher count could also arise from over-labeling.
- No requests were reported unavailable. The samples are small and simulated. We made one pass per configuration on the same examples. These measures exclude speech, safety interventions, adaptive follow-ups, patient review and report quality. They provide no estimate of diagnostic performance, clinical safety or time saved in practice.

## Reproduce

The run used llama.cpp build b13378, Q4_K_M GGUF weights, full Vulkan offload on an RTX 4050 Laptop GPU, 8,192 tokens of context and one server slot. Supply the model files locally. GPU device names vary. From the repository root, run `python3 evaluation/data/prepare.py` once to [populate the test corpus](data.md#reproduce). Start a server in a separate terminal with the following command, adjusting the weights path and device as needed.

```sh
size=3
llama-server --device Vulkan1 --gpu-layers all \
  -m "qwen2.5-${size}b-instruct-q4_k_m.gguf" --alias "qwen2.5:${size}b" \
  --host 127.0.0.1 --port 18084 -c 8192 -np 1 --no-ui --offline --log-disable
```

After the server loads, run both comparisons in a second terminal from the repository root.

```sh
size=3
cd backend
PYTHONPATH=. uv run --frozen python ../evaluation/interview.py --server "18084=qwen2.5:${size}b" --baseline
PYTHONPATH=. uv run --frozen python ../evaluation/interview.py --server "18084=qwen2.5:${size}b"
```

Stop the server, change `size=3` to `size=1.5` in both commands and repeat. The script prints one-based probe misses, median elapsed time and raw section counts. Weight builds, server versions, hardware and prompt changes can alter both the outputs and timing.
