import csv
import json
import unittest
from collections import Counter

from cellproof.cases import ROOT
from checks.replication import compare
from checks.study import laws
from experiments.policies import METHODS, VIEWS, profile, view
from experiments.report import contrast, load, paired_laws
from experiments.study import source_id


class Study(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.info, cls.rows, cls.raw = load(ROOT / "results/raw")
        cls.report = json.loads((ROOT / "results/comparison.json").read_text())

    def test_inputs(self):
        self.assertEqual(self.info["model"], source_id())
        self.assertEqual(len(self.rows), 3360)
        for s in self.info["seeds"]:
            for v in VIEWS:
                self.assertEqual(view(profile(s), v), laws(profile(s), v))
        self.assertEqual(
            Counter((x["view"], x["method"]) for x in self.rows),
            Counter({(v, m): 168 for m in METHODS for v in VIEWS}),
        )

    def test_pairing(self):
        self.assertEqual(contrast(self.rows), self.report["primary"])
        self.assertEqual(paired_laws(self.raw), self.report["laws"])
        self.assertEqual(self.report["all"]["accepted"], sum(row["accepted"] for row in self.rows))
        with (ROOT / "results/campaigns.csv").open() as stream:
            rows = list(csv.DictReader(stream))
        self.assertEqual([{k: str(v) for k, v in r.items()} for r in self.rows], rows)

    def test_no_adaptation_credit(self):
        a = [r for r in self.rows if r["method"] == "adaptive" and r["view"] == "joint"]
        self.assertEqual(len(a), 168)
        self.assertTrue(all(x["accepted"] and x["first_alert"] <= 7 for x in a))
        self.assertTrue(all(x["calls"] >= 30 or x["accepted"] for x in self.rows))

    def test_clean_repetition(self):
        folder = ROOT / "results/repeat"
        self.assertEqual(compare(folder / "raw"), json.loads((folder / "replication.json").read_text()))
        _, repeated, _ = load(folder / "raw")
        with (folder / "campaigns.csv").open() as stream:
            table = list(csv.DictReader(stream))
        self.assertEqual([{k: str(v) for k, v in row.items()} for row in repeated], table)
        hosts = {
            "calibration_ms",
            "planning_ms",
            "search_ms",
            "reference_ms",
            "prefix_ms",
            "reduction_ms",
            "drafting_ms",
            "holdout_ms",
            "closed_ms",
            "tape_ms",
            "cost_ms",
        }
        for original, duplicate in zip(self.rows, repeated, strict=True):
            self.assertEqual(original.keys(), duplicate.keys())
            self.assertTrue(all(original[k] == duplicate[k] for k in original.keys() - hosts))
        other = json.loads((folder / "comparison.json").read_text())
        for k in ("primary", "laws", "first_only", "sensitivity", "by_policy", "independent_inputs"):
            self.assertEqual(other[k], self.report[k])
