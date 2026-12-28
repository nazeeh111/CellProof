import copy
import gzip
import json
import unittest
from dataclasses import replace

from cellproof.cases import ROOT, Case, Fault
from cellproof.inspection import DESIGNS, RULES, first_verdict, guard, intervals, observe, source
from cellproof.inspection_demo import discover, tape
from cellproof.runtime import compile_st, simulate
from checks.audit import inspect
from checks.camera_bound import align, gaps
from checks.camera_minima import check_links, smaller
from checks.camera_record import verify
from checks.inspection import replay, required
from checks.inspection_demo import interface
from checks.receipts import reconcile


class Inspection(unittest.TestCase):
    def setUp(self):
        self.job = Case(lot="R", scan=5, bus=20, rx=0, tx=1)

    def test_observation_equality_and_active_separation(self):
        for design in DESIGNS:
            at, attempts, original = discover(design, self.job)
            self.assertEqual((at, attempts), (280, 1))
            self.assertFalse(inspect(original)["passed"])
            clean = simulate(compile_st(source(design)), self.job)
            self.assertEqual(first_verdict(clean), (280, 280))
            self.assertTrue(inspect(clean)["passed"])
            for rule in RULES:
                faulty = observe(design, self.job, at, 1, rule)
                other = observe(design, replace(self.job, lot="G"), rule=rule)
                self.assertEqual(interface(faulty) == interface(other), rule in ("immediate", "two"))
                self.assertEqual(inspect(faulty)["passed"], rule in ("timed", "uniform"))
                if rule == "two":
                    scans = [(r.ms, r.ms - r.age) for r in faulty.rows if 280 <= r.ms <= 285]
                    self.assertEqual(scans, [(280, 280), (285, 280)])
                if rule == "timed":
                    self.assertEqual(
                        next(
                            a.ms
                            for a, b in zip(faulty.rows, other.rows, strict=True)
                            if a.x[:] != b.x[:]
                        ),
                        300,
                    )
                    self.assertEqual(next(r.ms for r in faulty.rows if r.y[2]), 350)

    def test_persistent_inversion_remains_a_failure(self):
        for design in DESIGNS:
            persistent = observe(design, self.job, 0, self.job.deadline)
            other = observe(design, replace(self.job, lot="G"))
            self.assertEqual(interface(persistent), interface(other))
            self.assertIn("A02", inspect(persistent)["failures"])
            self.assertTrue(inspect(other)["passed"])

    def test_period_and_age_boundary(self):
        offsets = gaps()
        self.assertEqual(max(offsets), 49)
        for p in range(4, 26):
            n = intervals(p)
            self.assertEqual(n, required(p))
            self.assertIn((n - 1) * p, offsets)
            self.assertNotIn(n * p, offsets)
            self.assertTrue(align(p)[1] % p == 0)
        for period in (0, 3, 26, 5.5, True):
            with self.assertRaises(ValueError):
                intervals(period)
        job = Case((Fault("link", 288, 61),), lot="R", scan=7, bus=7, rx=0, tx=0)
        good = observe("restart", job, 280, 8)
        self.assertTrue(inspect(good)["passed"])
        r = good.rows[47]
        self.assertEqual((r.ms, r.age, r.x[1], r.x[6], r.y[2]), (329, 42, 1, 0, 0))
        self.assertEqual(good.rows[48].x[1], 0)

    def test_command_tape_closes_and_rejects_tampering(self):
        current = observe("restart", self.job, 280, 1, "two")
        program = compile_st(guard("restart", 1))
        cmds = tape(current)
        self.assertEqual(replay(program, self.job, 280, 1, cmds, 1).fingerprint(), current.fingerprint())
        with self.assertRaisesRegex(ValueError, "Controller mismatch"):
            replay(program, self.job, 281, 1, cmds, 1)
        with self.assertRaisesRegex(ValueError, "Initial command"):
            replay(program, self.job, 280, 1, cmds[1:], 1)
        with self.assertRaisesRegex(ValueError, "Wrong command time"):
            replay(program, self.job, 280, 1, cmds * 2, 1)
        with self.assertRaisesRegex(ValueError, "Insufficient evidence"):
            replay(program, self.job, 280, 1, cmds, 10)

    def test_productivity_control(self):
        job = Case(
            scan=25,
            bus=12,
            rx=7,
            tx=2,
            brake=27,
            offset=3,
            dwell=31,
            speed=800,
            cycle=465,
            mismatch=1,
            lot="RG",
        )
        slow = observe("restart", job, rule="uniform")
        corrected = observe("restart", job)
        late = inspect(slow)
        self.assertEqual((late["home_ms"], late["limit_ms"]), (2560, 2550))
        self.assertEqual(set(late["failures"]), {"A05"})
        self.assertEqual(slow.rows[-1].y[5:7], [1, 1])
        self.assertEqual(inspect(corrected)["home_ms"], 2010)
        self.assertTrue(inspect(corrected)["passed"])

    def test_actual_vs_required_disposition(self):
        bad = observe("restart", self.job, 280, 1, "immediate")
        self.assertFalse(inspect(bad)["passed"])
        self.assertEqual(reconcile(bad), dict(scans=391, deposits=1, misrouted=[1], first_mismatch={}))
        delivered = next(r for r in bad.rows if r.x[13])
        delivered.x[11] ^= 1
        self.assertEqual(reconcile(bad)["first_mismatch"], {"receipt": delivered.ms})
        delivered.x[11] ^= 1
        bad.rows[-1].y[5] += 1
        self.assertEqual(reconcile(bad)["first_mismatch"], {"credit": bad.rows[-1].ms})
        bad.rows[-1].good += 1
        self.assertIn("physical", reconcile(bad)["first_mismatch"])

    def test_actual_ledger_detects_original_counter_defects(self):
        from cellproof.library import example

        for design in DESIGNS:
            item = example(design)
            case = Case.from_dict(item.record()["case"])
            log = reconcile(simulate(compile_st(item.source.read_text()), case))
            self.assertIn("credit", log["first_mismatch"])
            self.assertEqual(log["misrouted"], [])
            good = reconcile(simulate(compile_st(item.proposed.read_text()), case))
            self.assertEqual(good["first_mismatch"], {})

    def test_every_reduction_is_linked(self):
        data = json.loads(gzip.decompress((ROOT / "results/camera-minima.json.gz").read_bytes()))
        self.assertEqual(check_links(data, ROOT / "results/inspection"), {"route": 715, "late": 38})
        data["index"].pop(next(iter(data["index"])))
        with self.assertRaises(ValueError):
            check_links(data, ROOT / "results/inspection")
        self.assertEqual(list(smaller(self.job, 280, 1)), [(self.job, 0, 0)])

    def test_camera_export(self):
        doc = json.loads((ROOT / "examples/cellproof-camera.json").read_text())
        self.assertEqual(
            json.loads(json.dumps(verify(doc))),
            json.loads((ROOT / "evidence/camera-record.json").read_text()),
        )
        for field in ["home", "wait", "wrong"]:
            bad = copy.deepcopy(doc)
            bad["runs"]["timed"][field] += 1
            with self.assertRaises(ValueError):
                verify(bad)
        wrong = copy.deepcopy(doc)
        wrong["runs"]["two"]["commands"][0][2] ^= 1
        with self.assertRaises(ValueError):
            verify(wrong)
        with self.assertRaises(ValueError):
            verify({**doc, "scenario": {**doc["scenario"], "lot": "G"}})
