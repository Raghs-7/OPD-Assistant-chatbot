# Interview data and question context

How much does the preceding question matter when a patient gives a short answer? We trained a lightweight classifier to identify the history section discussed in an English dialogue and compared the two sides of the conversation. A patient saying “twice” might be describing appointments, episodes or medicine use. A useful intake assistant needs the question as context and must keep the evidence for its answer.

## Reproduce

Use Python 3.10 or later from the repository root. The scripts use only the standard library. The first command downloads nine CSV files totaling about 3.3 MiB. Git revisions and SHA-256 checksums are pinned in [prepare.py](../evaluation/data/prepare.py).

```sh
python3 evaluation/data/prepare.py
python3 evaluation/data/prepare.py --offline
python3 evaluation/data/topics.py
python3 -m unittest discover -s evaluation/data
```

The importer checks cached files on every run. If a checksum fails, inspect the local file and upstream revision before replacing the cached copy. The offline tests run on small fixtures without downloading anything. These tools have no connection to the intake database. Data and models from this experiment stay outside the deployed application.

## Sources and use

Both sources contain simulated English conversations. Their authors provide the data under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Keep the credits, source links, license and transformation details with any redistributed adaptation.

- [MTS-Dialog](https://github.com/abachaa/MTS-Dialog/tree/3ff0801933608d6f570468c13125125fb5cabdea), Asma Ben Abacha, Wen-wai Yim, Yadan Fan and Thomas Lin. [Paper](https://aclanthology.org/2023.eacl-main.168/) and [license](https://github.com/abachaa/MTS-Dialog/blob/3ff0801933608d6f570468c13125125fb5cabdea/LICENSE.txt). This provides short conversations paired with clinical section labels and summaries. We use the labels for the experiment below.
- [ACI-Bench](https://github.com/wyim/aci-bench/tree/b909b2bb9cf1d19de08df15cddde7bd0179665e4), Wen-wai Yim, Yujuan Fu, Asma Ben Abacha, Neal Snider, Thomas Lin and Meliha Yetisgen. [Paper](https://pmc.ncbi.nlm.nih.gov/articles/PMC10482860/) and [license](https://github.com/wyim/aci-bench/blob/b909b2bb9cf1d19de08df15cddde7bd0179665e4/README.md#license). These longer visits are available for separate research on conversation context. We exclude the full clinical note. Transcripts can contain clinician opinions, advice and swapped speaker tags. Never replay a doctor's words as patient facts or send them to patients as guidance.

MediTOD has useful annotations. We left it out because the [published repository](https://github.com/dair-iitd/MediTOD) did not clearly establish reuse terms for those annotations. Neither imported source tests Hindi, Hinglish or the full range of neurology complaints.

## Processing and split checks

The importer writes ordered JSON lines to `~/.cache/neurocare/history-v1/{train,validation,test}.jsonl`. A row contains `id`, `source` (`mts` or `aci`), `topic`, `turns` (role and text) and `reference`. Only MTS-Dialog has topic and reference values. A reference summary may contain material the patient never said. Keep it separate from model input and check claims against patient turns.

| Source | Input dialogues | Train | Validation | Test |
| --- | ---: | ---: | ---: | ---: |
| MTS-Dialog | 1,701 | 873 | 61 | 265 |
| ACI-Bench | 207 | 62 | 17 | 112 |
| Both sources | 1,908 | 935 | 78 | 377 |

We retained 1,390 dialogues. We preserved the published partitions and combined the separate test files within each source. We normalized spacing, standardized speaker labels and applied these exclusions in order.

1. Exclude 223 MTS conversations outside the eight intake sections. Keep chief complaint, present illness, symptom review, prior medical history, surgery, medication, allergies and family or social history.
2. Exclude 232 dialogues with missing roles, ambiguous lines or extra speakers. This sacrifices some useful family context to avoid assigning another person's words to the patient.
3. Exclude 63 records with an empty or duplicate patient text or duplicate full dialogue. Compare case-folded sequences of words across all splits. Reject duplicate encounter IDs within their source namespace. This can discard legitimate repeated answers such as “yes”. It cannot detect every paraphrase or guarantee unrelated underlying cases.

## Section classification results

[topics.py](../evaluation/data/topics.py) keeps MTS dialogues with at least one doctor turn containing a question mark. It removes repeated normalized doctor question sequences across and within splits. All variants use the same 833 training, 57 validation and 255 test conversations. We fit a nearest-centroid classifier on TF-IDF word unigrams and bigrams using training data alone. Unseen vocabulary falls back to the most frequent training class.

| Model input | Validation macro F1 | Test macro F1 | Test accuracy |
| --- | ---: | ---: | ---: |
| Always choose family or social history | 0.057 | 0.060 | 31.8% |
| All patient replies | 0.524 | 0.517 | 62.4% |
| Doctor turns containing questions | 0.678 | 0.758 | 76.5% |
| Questions and replies | 0.771 | 0.767 | 78.0% |

Including questions improved test F1 for the medication section from 0.571 to 0.880 across 12 positive cases. For past medical history it rose from 0.426 to 0.677 across 35 positive cases. Question wording already reveals much of the topic. The experiment uses whole short conversations, so it cannot measure the benefit of any one preceding question. It also cannot measure extraction of symptom details, medicines, dosage, response or recurrence. Use direct, independent checks for those fields before relying on them in a handoff.

## Extraction examples

The [optional English extraction examples](../backend/app/providers/history_examples.json) use short excerpts from the patient turns of [MTS-Dialog training rows](https://github.com/abachaa/MTS-Dialog/blob/3ff0801933608d6f570468c13125125fb5cabdea/Main-Dataset/MTS-Dialog-TrainingSet.csv) 113, 613, 452, 245, 912, 671 and 807. Credit to Asma Ben Abacha, Wen-wai Yim, Yadan Fan and Thomas Lin, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). We shortened the replies and added our own fact labels and evidence spans after inspecting each surrounding exchange. Patient names and personal identifiers are absent. These examples illustrate reported history, family context, regular medication, treatment tried, response, and single or multiple complaints. No example comes from validation or test data. No clinician has reviewed the new annotations.
