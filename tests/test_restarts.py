"""Boundary correctness, fail-closed controls and evidence for task resets."""

import json
import shutil
import unittest
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory

from cellproof.cases import ROOT, Case, Fault
from cellproof.reboot import boundaries, replay
from cellproof.restart import select, snapshot
from cellproof.restart_trigger import vulnerable
from cellproof.retention import CODECS, images, prefixes, source, symbol, table
from checks.audit import inspect
from checks.restart_limits import ambiguity, distinguish
from checks.restart_panel import expand
from checks.restart_record import apply, validate
from checks.restore_matrix import writes


class RecoveryTests(unittest.TestCase):
    def test_retained_alphabets(self):
        for code, size in zip(CODECS, (28, 13, 12), strict=True):
            st = ROOT / f"controllers/restart/{code}.st"
            self.assertEqual(st.read_text(), source(code))
            mapping = table(code)
            self.assertEqual(len(mapping), size)
            self.assertEqual(max(mapping).bit_length(), (size - 1).bit_length())
            seen = {}
            for m, r in prefixes():
                v = symbol(code, m, r)
                seen[m, r] = v
                for image in images(m, r):
                    self.assertEqual(mapping[v][image[: CODECS.index(code)]], (m, r))
            edges = writes(seen)
            self.assertEqual(len(edges), 42)
            self.assertTrue(all(e["bits"] == 1 and not e["intermediate"] for e in edges))

    def test_explicit_budget(self):
        self.assertEqual(select(5, "tray", True), "blind")
        self.assertEqual(select(4, "tray", True), "number")
        self.assertIsNone(select(3, "tray", True))
        self.assertIsNone(select(4, "blind", True))
        self.assertIsNone(select(32, "tray", False))
        with self.assertRaises(ValueError):
            select(True, "tray", True)

    def test_ambiguous_recovery(self):
        histories = distinguish()
        self.assertEqual(len(histories), 13)
        same = [h for h in histories if h["inputs"][11] == 0]
        self.assertEqual(len(same), 12)
        self.assertEqual(len({tuple(h["inputs"]) for h in same}), 1)
        self.assertEqual(len({h["tray"] for h in same}), 12)
        self.assertEqual(len({tuple(h["required"]) for h in same}), 12)
        pair = ambiguity()
        self.assertEqual(len(pair), 2)
        self.assertEqual(pair[0]["image"], pair[1]["image"])
        self.assertNotEqual(pair[0]["required"], pair[1]["required"])

    def test_clock_and_trigger_premises(self):
        job = Case(lot="R")
        for cuts in ([1], [0], [20, 10], [30, 30], [1960], [False]):
            with self.assertRaises(ValueError):
                boundaries(job, cuts)
        for receipts in ([2], [1, 0], [1, 2]):
            stream = [[1, 1] + [0] * 11 + [n] for n in receipts]
            with self.assertRaises(ValueError):
                list(vulnerable(stream))
        doc = json.loads((ROOT / "examples/restart-blackout.json").read_text())
        job = Case.from_dict(doc["case"])
        base, _ = replay(job, "tray", [])
        self.assertEqual([job.scan * i for i in vulnerable(r.x for r in base.rows)], [660])

    def test_every_scan_and_tampering(self):
        c = Case((Fault("pause", 1240, 1),), lot="RR")
        result = snapshot(c, "every")
        check, _ = validate(result)
        self.assertTrue(check["control"]["passed"])
        for code in CODECS:
            self.assertTrue(check["verdicts"][code]["same_as_control"])
        for field in ("markers", "commands"):
            record = deepcopy(result)
            trace = record["modes"]["tray"][field]
            if field == "markers":
                trace[0][1] = 5
            else:
                trace[0][1][6] = 1
            with self.assertRaises(ValueError):
                validate(record)
        for points in ([[0, 0], [2, 0]], [[0, True]], [[0, 100]], [[1, 1]]):
            with self.assertRaises(ValueError):
                expand(points, 5)

    def test_reject_modified_patch(self):
        d = ROOT / "evidence/restarts/diagnoses/late"
        with TemporaryDirectory() as tmp:
            p = Path(tmp) / "edit"
            shutil.copytree(d, p)
            with (p / "change.patch").open("a") as f:
                f.write("\n")
            with self.assertRaisesRegex(ValueError, "patch"):
                apply(p, "late", "tray")

    def test_one_bad_scan_is_enough(self):
        job = Case((Fault("pause", 580, 1),), lot="G")
        late, _ = replay(job, "late", [580])
        on_time, _ = replay(job, "tray", [580])
        self.assertEqual(late.rows[-1].y[:], on_time.rows[-1].y[:])
        self.assertEqual(list(inspect(late)["failures"]), ["A04"])
        self.assertEqual(
            [r.ms for r, s in zip(late.rows, on_time.rows, strict=True) if r.y[:] != s.y[:]], [580]
        )
        self.assertTrue(inspect(on_time)["passed"])
