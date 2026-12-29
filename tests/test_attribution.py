"""The discrete oracle must reject both missing alternatives and invented success."""

import gzip
import json
import unittest
from copy import deepcopy

from cellproof.cases import ROOT
from checks.state_challenge import check, program
from tools.attribution_data import cases


class AttributionStudy(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with gzip.open(ROOT / "results/state/variants.jsonl.gz", "rt") as raw:
            cls.records = list(map(json.loads, raw))

    def test_complete_synthetic_family(self):
        self.assertEqual(len(self.records), 64)
        sizes, directions = cases()
        self.assertEqual(dict(sizes), {1: 37, 2: 19, 3: 8})
        self.assertEqual(sum(directions.values()), 450)
        for k, v in enumerate(self.records):
            self.assertEqual(v["source"], program(k))
            self.assertEqual(v["expected"], check(k, v["matched"]))

    def test_same_trace_different_causes(self):
        for k, n, ties in [(1, 1, 1), (4, 2, 1), (0, 3, 1), (3, 1, 2)]:
            doc = self.records[k]
            self.assertEqual(len(doc["expected"]), ties)
            self.assertEqual(len(doc["expected"][0]), n)
            self.assertEqual(
                (ROOT / f"examples/independent/equal-io/logic-{k:02d}.st").read_text(), doc["source"]
            )

    def test_incomplete_or_changed_exchange(self):
        for mode in ("missing", "other", "fake", "tie"):
            with self.subTest(mode=mode):
                x = deepcopy(self.records[3]["matched"])
                if mode == "missing":
                    x["tests"].pop()
                if mode == "other":
                    x["tests"][0]["introduce"]["other_outputs"] = False
                if mode == "fake":
                    x["tests"][0]["restore"]["all_ids"] = True
                if mode == "tie":
                    one = next(v for v in x["tests"] if v["bidirectional"])
                    one["bidirectional"] = False
                with self.assertRaises(ValueError):
                    check(3, x)
