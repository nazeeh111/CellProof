import csv
import json
import unittest
from dataclasses import replace

from cellproof.cases import ROOT, Case, Fault
from cellproof.credit import probe, rollback
from cellproof.diagnose import diagnose
from cellproof.library import example
from cellproof.repair import reductions
from cellproof.runtime import compile_st, digest, simulate
from cellproof.screen import screen
from checks.audit import EXPECTED, inspect
from checks.recovery import anchors, job, orders, pair, plan
from checks.verify import validate


class RepeatedInterruption(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        entry = example("restart")
        cls.original = compile_st(entry.source.read_text())
        cls.edited = compile_st(entry.proposed.read_text())
        cls.simple = Case.load(ROOT / "examples/receipt-reset.json")

    def test_transient_credit_error(self):
        a, b = (simulate(m, self.simple) for m in (self.original, self.edited))
        self.assertIsNone(screen(a))
        self.assertEqual(probe(a).code, "rollback")
        self.assertEqual([r.y[7] for r in a.rows[122:125]], [1, 0, 2])
        self.assertEqual([r.y[7] for r in b.rows[122:125]], [1, 1, 2])
        self.assertEqual(a.rows[-1].record(), b.rows[-1].record())
        self.assertEqual([r.y[5:7] for r in a.rows], [r.y[5:7] for r in b.rows])
        self.assertEqual(set(inspect(a)["failures"]), {"A04"})
        self.assertTrue(inspect(b)["passed"])
        self.assertIsNone(rollback(b))
        for c in reductions(self.simple):
            self.assertTrue(inspect(simulate(self.original, c))["passed"])
        fast = replace(self.simple, rx=0, tx=0)
        self.assertEqual(probe(simulate(self.original, fast)).code, "overcount")

    def test_diagnose_and_replay(self):
        folder = ROOT / "build/recovery-test/restart"
        report = diagnose("restart", folder, self.simple)
        self.assertEqual(report["failure"]["code"], "rollback")
        self.assertEqual(report["case"], report["minimized"])
        self.assertEqual(
            (folder / "controller.patch").read_bytes(), example("restart").patch.read_bytes()
        )
        result = validate(folder, [])
        self.assertEqual(result["changed_outputs"], 1)
        self.assertEqual(result["first_changed_scan"], 123)

    def test_reschedule_and_reject_wrong_placement(self):
        full = plan(self.original, 1, "receipt")
        profile = job(full, "RGG")
        self.assertEqual(len(profile.faults), 5)
        stats = pair(self.original, self.edited, profile, "receipt")
        self.assertEqual(stats["probe"], "rollback")
        self.assertEqual(stats["screen"], "")
        self.assertEqual(stats["final_totals_match"], 1)
        gap = profile.faults[-1].at
        off = replace(profile, faults=profile.faults[:-1] + (Fault("pause", gap + profile.scan, 1),))
        with self.assertRaisesRegex(ValueError, "Pause missed"):
            pair(self.original, self.edited, off, "receipt")
        with self.assertRaisesRegex(ValueError, "Failed edit"):
            pair(self.original, self.original, profile, "receipt")
        with self.assertRaises(ValueError):
            anchors(simulate(self.original, profile), "unexpected")

    def test_frozen_grid(self):
        folder = ROOT / "results/recovery"
        summary = json.loads((folder / "summary.json").read_text())
        self.assertEqual(summary["contract"], EXPECTED)
        self.assertEqual(summary["jobs_sha256"], digest((folder / "jobs.csv").read_bytes()))
        with (folder / "jobs.csv").open(newline="") as f:
            rows = list(csv.DictReader(f))
        self.assertEqual(len(rows), 1512)
        self.assertEqual(len(set(orders())), 126)
        seen = set()
        for r in rows:
            lot = r["lot"]
            seen.add((r["design"], r["alternate"], r["window"], lot))
            # Predict the original endpoint from the order without the twin.
            # A carrying reset repeats the previous ticket. An inhibited edge
            # consumes each new receipt without issuing a credit.
            credited = lot
            if r["design"] == "restart" and r["window"] == "carry":
                credited += lot[:-1]
            if r["design"] == "edge" and r["window"] == "receipt":
                credited = ""
            self.assertEqual(int(r["original_good"]), credited.count("G"))
            self.assertEqual(int(r["original_reject"]), credited.count("R"))
            self.assertLessEqual(int(r["home_ms"]), int(r["limit_ms"]))
            self.assertEqual(int(r["edited_booked"]), len(lot))
            self.assertEqual(int(r["edited_good"]), lot.count("G"))
            self.assertEqual(int(r["edited_reject"]), lot.count("R"))
            self.assertEqual(int(r["edited_pass"]), 1)
            self.assertFalse(r["edited_probe"])
            self.assertEqual(bool(r["probe"]), bool(r["original_rules"]))
        expected = {
            (k, str(law), w, lot)
            for k in ("restart", "edge")
            for law in (0, 1)
            for w in ("control", "carry", "receipt")
            for lot in orders()
        }
        self.assertEqual(seen, expected)
        self.assertEqual(sum(bool(r["original_rules"]) and not r["screen"] for r in rows), 248)
