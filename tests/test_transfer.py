import csv
import json
import unittest
from collections import Counter, defaultdict

from cellproof.cases import ROOT
from checks.transfer import summarize
from experiments.policies import METHODS


class Transfer(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        root = ROOT / "results"
        with (root / "campaigns.csv").open() as f:
            cls.source = {
                (r["profile"], r["project"], r["method"], r["view"]): r
                for r in csv.DictReader(f)
                if r["view"] in ("joint", "collapsed")
            }
        with (root / "transfer.csv").open() as f:
            cls.transfer = list(csv.DictReader(f))
        cls.expected = json.loads((root / "transfer.json").read_text())

    def test_witnesses(self):
        rows = self.source.copy()
        supported = Counter()
        common = defaultdict(dict)
        per_project = Counter()
        for t in self.transfer:
            v = t["view"]
            key = (t["profile"], t["project"], t["policy"], v)
            base = rows.pop(key)
            self.assertEqual(base["accepted"], t["originally_accepted"])
            if base["accepted"] == "0":
                self.assertEqual(t["retained"], "0")
                self.assertFalse(
                    any(
                        t[k]
                        for k in (
                            "edit_pass",
                            "index",
                            "signature",
                            "shifted",
                            "original_failures",
                            "edit_failures",
                        )
                    )
                )
                continue
            self.assertEqual(base["capped"], t["index"])
            self.assertTrue(t["signature"])
            self.assertEqual((t["edit_pass"], t["edit_failures"]), ("1", ""))
            retained = bool(t["original_failures"]) and t["signature"] == t["shifted"]
            self.assertEqual(int(t["retained"]), retained)
            supported[v, "accepted"] += 1
            supported[v, "original_still_fails"] += bool(t["original_failures"])
            supported[v, "retained"] += retained
            per_project[t["project"], v, "accepted"] += 1
            per_project[t["project"], v, "retained"] += retained
            common[key[:-1]][v] = retained
        self.assertFalse(rows)
        for v in ("joint", "collapsed"):
            stats = dict(jobs=672, edited_failures=0)
            for field in ("accepted", "original_still_fails", "retained"):
                stats[field] = supported[v, field]
            self.assertEqual(stats, self.expected[v])
            for project, rates in self.expected["by_project"].items():
                for field in ("accepted", "retained"):
                    self.assertEqual(rates[v][field], per_project[project, v, field])
        both = [p for p in common.values() if len(p) == 2]
        self.assertEqual(
            self.expected["common_successes"],
            {
                "jobs": len(both),
                "joint": sum(p["joint"] for p in both),
                "collapsed": sum(p["collapsed"] for p in both),
            },
        )
        self.assertEqual(
            Counter((p["joint"], p["collapsed"]) for p in both),
            {(True, True): 358, (False, False): 65, (True, False): 27, (False, True): 16},
        )

    def test_reject_incomplete_pairing(self):
        row = dict(
            view="joint",
            profile=1200,
            project="beam",
            policy="coverage",
            originally_accepted=0,
            retained=0,
            edit_pass=None,
            original_failures=None,
        )
        with self.assertRaisesRegex(ValueError, "Incomplete"):
            summarize([row], [1200], METHODS)
        with self.assertRaisesRegex(ValueError, "Duplicate"):
            summarize([row, row], [1200], METHODS)
