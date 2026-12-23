"""Test how well the topic of a simulated intake can be inferred from each side."""

import json
import math
from collections import Counter, defaultdict
from itertools import pairwise

from prepare import ROOT, SECTIONS, SPLITS, fingerprint


def samples(rows, seen_questions):
    """Only score matched examples with a patient reply and a novel question context."""
    for row in rows:
        if row["source"] != "mts":
            continue
        questions = [t for t in row["turns"] if "?" in t["text"]]
        question = fingerprint(questions, "doctor")
        if not question or question in seen_questions:
            continue
        seen_questions.add(question)
        reply = fingerprint(row["turns"], "patient")
        yield {
            "question": question,
            "reply": reply,
            "both": question + " " + reply,
            "topic": row["topic"],
        }


def features(text):
    words = text.split()
    return Counter(words + [a + " " + b for a, b in pairwise(words)])


def fit(train, view):
    """Nearest-centroid classifier with TF-IDF weights estimated on training data only."""
    df = Counter(term for row in train for term in features(row[view]))
    idf = {term: 1 + math.log(len(train) / count) for term, count in df.items()}

    def normalized(vector):
        length = math.sqrt(sum(value * value for value in vector.values()))
        return {term: value / length for term, value in vector.items()}

    def vector(text):
        return normalized({t: n * idf[t] for t, n in features(text).items() if t in idf})

    totals = defaultdict(Counter)
    for row in train:
        totals[row["topic"]].update(vector(row[view]))
    models = {topic: normalized(total) for topic, total in totals.items()}

    majority = Counter(row["topic"] for row in train).most_common(1)[0][0]

    def predict(text):
        terms = vector(text)
        if not terms:
            return majority
        return max(models, key=lambda k: sum(models[k].get(t, 0) * v for t, v in terms.items()))

    return predict


def score(actual, guesses):
    matches = Counter(a for a, b in zip(actual, guesses, strict=True) if a == b)
    totals = Counter(actual) + Counter(guesses)
    f1 = {topic: 2 * matches[topic] / max(1, totals[topic]) for topic in sorted(SECTIONS)}
    return {
        "count": len(actual),
        "accuracy": round(sum(matches.values()) / len(actual), 3),
        "macro_f1": round(sum(f1.values()) / len(f1), 3),
        "f1": {k: round(v, 3) for k, v in f1.items()},
    }


def main():
    seen_questions = set()
    splits = {}
    for split in SPLITS:
        with (ROOT / f"{split}.jsonl").open(encoding="utf-8") as f:
            splits[split] = list(samples(map(json.loads, f), seen_questions))
    train = splits.pop("train")
    majority = Counter(row["topic"] for row in train).most_common(1)[0][0]
    print(json.dumps({"training_size": len(train), "majority": majority}))
    for view in ("majority", "reply", "question", "both"):
        predict = fit(train, view) if view != "majority" else None
        for split, rows in splits.items():
            actual = [row["topic"] for row in rows]
            guesses = [predict(row[view]) if predict else majority for row in rows]
            print(json.dumps({"view": view, "split": split, **score(actual, guesses)}))


if __name__ == "__main__":
    main()
