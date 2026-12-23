"""Offline fixture tests, independent of the public dataset cache."""

import hashlib
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import prepare
import topics


class DatasetTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        (self.root / "raw").mkdir()
        root = patch.object(prepare, "ROOT", self.root)
        root.start()
        self.addCleanup(root.stop)

    def test_integrity_check_includes_cached_input(self):
        (self.root / "raw/train.csv").write_bytes(b"changed")
        with self.assertRaisesRegex(ValueError, "SHA-256"):
            prepare.read_csv("aci", "train", "0" * 64, True)

    def test_unknown_speaker_excludes_entire_encounter(self):
        self.assertIsNone(prepare.parse_dialogue("Doctor: A?\nPatient: B\nGuest_Family: C"))
        self.assertIsNone(prepare.parse_dialogue("[doctor] A?\nNo speaker label\n[patient] B"))
        self.assertIsNone(prepare.parse_dialogue("Patient: Only one role"))

    def test_held_out_duplicates_and_diagnosis_sections_removed(self):
        inputs = {
            "mts": "ID,section_header,section_text,dialogue\n"
            '1,GENHX,example,"Doctor: A?\nPatient: TWO days."\n'
            '2,DIAGNOSIS,exclude,"Doctor: B?\nPatient: Three days."\n',
            "aci": "encounter_id,dialogue,note\n"
            '1,"[doctor] C?\n[patient] two days!",exclude\n'
            '2,"[doctor] D?\n[patient] four days",exclude\n',
        }
        files = []
        for source, data in inputs.items():
            name = "train" if source == "mts" else "test"
            raw = data.encode()
            (self.root / f"raw/{name}.csv").write_bytes(raw)
            files.append((source, name, name, hashlib.sha256(raw).hexdigest()))
        with patch.object(prepare, "FILES", files), patch.object(prepare, "verify_examples"):
            stats = prepare.prepare(offline=True)
        self.assertEqual(stats["empty_or_duplicate"], 1)
        self.assertEqual(stats["outside_intake"], 1)
        self.assertEqual(
            json.loads((self.root / "train.jsonl").read_text())["reference"], "example"
        )
        test = json.loads((self.root / "test.jsonl").read_text())
        self.assertIsNone(test["reference"])
        self.assertEqual(test["turns"][-1], {"role": "patient", "text": "four days"})

    def test_questions_deduplicated_and_references_hidden(self):
        turns = prepare.parse_dialogue("Doctor: When?\nPatient: Yesterday.\nDoctor: Thanks.")
        row = {"source": "mts", "topic": "GENHX", "reference": "hidden", "turns": turns}
        seen = set()
        (sample,) = topics.samples([row], seen)
        self.assertEqual(sample["both"], "when yesterday")
        self.assertEqual(list(topics.samples([row], seen)), [])

    def test_topic_baseline_uses_only_requested_view(self):
        train = [
            {"question": "medicines", "topic": "MEDICATIONS"},
            {"question": "tablets", "topic": "MEDICATIONS"},
            {"question": "allergies", "topic": "ALLERGY"},
        ]
        predict = topics.fit(train, "question")
        self.assertEqual(predict("allergies"), "ALLERGY")
        self.assertEqual(predict("unseen"), "MEDICATIONS")
