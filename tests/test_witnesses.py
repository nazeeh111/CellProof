import json
import unittest
from dataclasses import replace

from cellproof.cases import ROOT, Case, Fault
from checks.audit import EXPECTED
from checks.witnesses import compatible, extract, profile, smaller, verify_minimum


class ArchivedWitnesses(unittest.TestCase):
    def test_counts(self):
        summary = json.loads((ROOT / "results/minima.json").read_text())
        self.assertEqual(summary["requirements"], EXPECTED)
        for key, field, expected in [
            ("campaigns", "campaigns", 2469),
            ("distinct", "minima", 1184),
            ("neighbors", "neighbors", 2409),
        ]:
            self.assertEqual(summary[key], sum(t[field] for t in summary["projects"].values()))
            self.assertEqual(summary[key], expected)

    def test_no_edit_for_a_miss(self):
        with self.assertRaisesRegex(ValueError, "No accepted proposal"):
            extract(1200, "brake", "coverage", "fixed_scan", ROOT / "out/unaccepted")

    def test_replay_calibration_and_later_match(self):
        for seed, method, view, index in [
            (1221, "adaptive", "joint", 0),
            (1200, "conventional", "collapsed", 8),
        ]:
            (hit,) = [record for record in profile(seed) if record[0] == ("vision", method, view)]
            _, case, mini, code, proof = hit
            self.assertEqual(proof["index"], index)
            self.assertEqual(len(case.faults), int(index > 0))
            compatible(case, mini)
            verify_minimum("vision", mini, code)

    def test_reject_moved_or_larger_cases(self):
        case = Case((Fault("pause", 1000, 65),))
        self.assertEqual(len(list(smaller(case))), 4)
        with self.assertRaisesRegex(ValueError, "Moved disturbance"):
            compatible(case, replace(case, faults=(Fault("pause", 999, 1),)))
        with self.assertRaisesRegex(ValueError, "changed clocks"):
            compatible(case, replace(case, bus=3))
        with self.assertRaisesRegex(ValueError, "Further elementary reduction"):
            verify_minimum("restart", case, "overcount")
