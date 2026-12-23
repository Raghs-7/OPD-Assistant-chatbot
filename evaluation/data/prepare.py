"""Build local research data. No database access or application imports are needed."""

from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
import re
from collections import Counter
from pathlib import Path
from urllib.request import urlopen

ROOT = Path.home() / ".cache/neurocare/history-v1"
SPLITS = ("train", "validation", "test")
SOURCES = {
    "mts": "abachaa/MTS-Dialog/3ff0801933608d6f570468c13125125fb5cabdea/Main-Dataset",
    "aci": "wyim/aci-bench/b909b2bb9cf1d19de08df15cddde7bd0179665e4/data/challenge_data",
}
FILES = [
    (
        "mts",
        "train",
        "MTS-Dialog-TrainingSet",
        "65a28681dd59fc159681ea026e44610f2af7bc64a0e7f892d763eb03d9f503dc",
    ),
    (
        "mts",
        "validation",
        "MTS-Dialog-ValidationSet",
        "227206520c4534381c0d7fba6d3f09319a9af5a6d9603a93c0341af1198e3958",
    ),
    (
        "mts",
        "test",
        "MTS-Dialog-TestSet-1-MEDIQA-Chat-2023",
        "b4d38dd2c99b2e9860099abcf653f1e0f3e9b69f9fcc45be2a2699b37a4d2f37",
    ),
    (
        "mts",
        "test",
        "MTS-Dialog-TestSet-2-MEDIQA-Sum-2023",
        "226644466ed3af82382b327a3e684aab70aa605b96cfd93b04f584f1826ab1a6",
    ),
    ("aci", "train", "train", "6c778d4ac5e6cc6f1964786f9286e8d765c210f22ed6b57f83aff8497409cea4"),
    (
        "aci",
        "validation",
        "valid",
        "6629e89e3fb409d2b3eceab60dc7b32fe1d3fb8d4e07795039284965522aa4d0",
    ),
    (
        "aci",
        "test",
        "clinicalnlp_taskB_test1",
        "5cc4008e68545f84913744a8e493a58bdf17ba7e1b7a0be46d6943d6bfca9471",
    ),
    (
        "aci",
        "test",
        "clinicalnlp_taskC_test2",
        "599e3330a14e25a0e056aee1365ffac7ebe50058f15821eae42a5513c2bb5a4f",
    ),
    (
        "aci",
        "test",
        "clef_taskC_test3",
        "d3c18362a42124ea2bd1b2b4b66ba76a11bb123dfdb416471ae3b5924d1428ec",
    ),
]
SECTIONS = {
    "GENHX",
    "CC",
    "ROS",
    "PASTMEDICALHX",
    "PASTSURGICAL",
    "MEDICATIONS",
    "ALLERGY",
    "FAM/SOCHX",
}
SPEAKER = re.compile(r"(?:\[(patient|doctor)\]|(patient|doctor)\s*:)\s*(.+)", re.I)


def read_csv(source, filename, digest, offline):
    path = ROOT / "raw" / f"{filename}.csv"
    if path.exists() or offline:
        data = path.read_bytes()
    else:
        url = f"https://raw.githubusercontent.com/{SOURCES[source]}/{path.name}"
        with urlopen(url, timeout=40) as response:
            data = response.read(2_000_000)
    if hashlib.sha256(data).hexdigest() != digest:
        raise ValueError(f"SHA-256 mismatch for {path.name}")
    if not path.exists():
        path.write_bytes(data)
    return csv.DictReader(io.StringIO(data.decode("utf-8-sig"), newline=""))


def parse_dialogue(text):
    turns = []
    for line in text.splitlines():
        if not line.strip():
            continue
        match = SPEAKER.fullmatch(line.strip())
        if not match:
            return None  # Omit the entire encounter if an attribution is unclear.
        role = (match[1] or match[2]).lower()
        turns.append({"role": role, "text": " ".join(match[3].split())})
    return turns if {t["role"] for t in turns} == {"doctor", "patient"} else None


def fingerprint(turns, role=None):
    text = " ".join(t["text"] for t in turns if not role or t["role"] == role)
    return " ".join(re.findall(r"\w+", text.casefold()))


def verify_examples(rows):
    """Check each optional prompt example against the source turns before benchmarking."""
    path = Path(__file__).resolve().parents[2] / "backend/app/providers/history_examples.json"
    train = {row["id"]: row for row in rows["train"]}
    unseen = [
        turn["text"].casefold()
        for split in ("validation", "test")
        for row in rows[split]
        for turn in row["turns"]
        if turn["role"] == "patient"
    ]
    for example in json.loads(path.read_text(encoding="utf-8")):
        key = example["source"]
        answer = example["answer"]
        if not any(t["role"] == "patient" and answer in t["text"] for t in train[key]["turns"]):
            raise ValueError(f"Example no longer matches a patient reply in {key}")
        if any(fact["text"] not in answer for fact in example["facts"]):
            raise ValueError(f"Missing evidence in {key}")
        if any(answer.casefold().rstrip(".") in line for line in unseen):
            raise ValueError(f"Example repeated in held-out text: {key}")


def prepare(offline=False):
    (ROOT / "raw").mkdir(mode=0o700, parents=True, exist_ok=True)
    ids, dialogues, patients = set(), set(), set()
    stats = Counter()
    rows = {split: [] for split in SPLITS}
    for source, split, filename, digest in FILES:
        for row in read_csv(source, filename, digest, offline):
            stats["input"] += 1
            topic = row.get("section_header")
            if source == "mts" and topic not in SECTIONS:
                stats["outside_intake"] += 1
                continue
            turns = parse_dialogue(row["dialogue"])
            if turns is None:
                stats["speaker_exclusions"] += 1
                continue
            key = f"mts:{filename}:{row['ID']}" if source == "mts" else f"aci:{row['encounter_id']}"
            if key in ids:
                raise ValueError(f"Repeated encounter ID: {key}")
            ids.add(key)
            dialogue = fingerprint(turns)
            patient = fingerprint(turns, "patient")
            if not patient or dialogue in dialogues or patient in patients:
                stats["empty_or_duplicate"] += 1
                continue
            dialogues.add(dialogue)
            patients.add(patient)
            rows[split].append(
                {
                    "id": key,
                    "source": source,
                    "topic": topic,
                    "turns": turns,
                    "reference": row.get("section_text"),
                }
            )
            stats[f"{source}_{split}"] += 1

    verify_examples(rows)
    for split, records in rows.items():
        with (ROOT / f"{split}.jsonl").open("w", encoding="utf-8") as out:
            for record in records:
                print(json.dumps(record, ensure_ascii=False), file=out)
    return dict(stats)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--offline", action="store_true", help="Require cached source CSVs.")
    print(json.dumps(prepare(parser.parse_args().offline), indent=2))
