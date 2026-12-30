"""Target the assumptions that make compact return windows possible."""

import ctypes as c
import gzip
import json
import unittest
from dataclasses import replace

from cellproof.adapter import compile_mapped
from cellproof.cases import KINDS, ROOT, Case, Fault
from cellproof.runtime import Controller, Event, Int, Row, simulate
from checks import grade_return, window
from checks.audit import inspect
from checks.order_results import EVIDENCE, STATION, read


def task(doc, source):
    return compile_mapped(source, doc["mapping"], doc["job"]["scan"])


def fast(old, new, controller, bounds):
    """Call the batch reader directly on two independently captured native traces."""
    job = old.case
    params, limits = grade_return.arguments(job, bounds)
    (f,) = job.faults
    raw = (Int * 3)(KINDS.index(f.kind), f.at, f.span)
    if len(old.events) != len(new.events) or len(old.rows) != len(new.rows):
        return False
    with Controller(controller) as tape:
        return bool(
            grade_return.reader().cp_accepted(
                params,
                raw,
                limits,
                old.rows,
                new.rows,
                len(old.rows),
                old.events,
                new.events,
                len(old.events),
                tape.ptr,
                controller.cp_scan,
            )
        )


class ReturnWindow(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        d = read(EVIDENCE / "pause/record.json")
        cls.original = task(d, d["source"])
        cls.fixed = task(d, (STATION / "engineer.st").read_text())
        cls.shifted = task(d, (ROOT / "tests/fixtures/shifted-fix.st").read_text())
        cls.c = Case.from_dict(d["job"])
        cls.control = simulate(cls.original, cls.c.without(0))
        cls.b = window.limits(cls.c, cls.control, 5)

    def test_physical_bounds_and_complete_cover(self):
        self.assertEqual(c.sizeof(Row), 33 * c.sizeof(Int))
        self.assertEqual(c.sizeof(Event), 4 * c.sizeof(Int))
        self.assertEqual(
            self.b, dict(kind="pause", ticket=5, release_ms=3807, eligible_ms=3825, end_ms=3935)
        )
        expected = {(start, end) for end in range(3809, 3936) for start in range(3808, min(end, 3826))}
        trials = list(window.placements(self.b))
        self.assertEqual(len(trials), len(expected))
        self.assertEqual(len(trials), 2133)
        self.assertEqual({(f.at, f.at + f.span) for f in trials}, expected)
        self.assertEqual(grade_return.count(self.b), len(trials))
        with self.assertRaises(ValueError):
            window.summarize(self.c, self.b, [])

    def test_pause_can_delay_home_without_blocking_one_scan(self):
        times = []
        for width in (1, 8):
            q = replace(self.c, faults=(Fault("pause", 3808, width),))
            t = simulate(self.fixed, q)
            self.assertTrue(all(r.x[0] for r in t.rows))
            times.append(inspect(t)["home_ms"])
        self.assertEqual(times, [3936, 3943])

    def test_deadline_changes_verdict_on_identical_scans(self):
        c = Case(lot="GG", speed=550, dwell=150, cycle=655)
        root = ROOT / "evidence/imported/ParcelStation"
        m = compile_mapped((root / "proposed.st").read_text(), read(root / "signals.json"), 10)
        control = simulate(m, c)
        self.assertTrue(inspect(control)["passed"])
        rows = []
        keys = []
        for width in [9, 10]:
            f = Fault("pause", 2360, width)
            job = replace(c, faults=(f,))
            b = window.limits(job, control, 2)
            t = simulate(m, job)
            verdict = inspect(t)
            self.assertEqual(2560, verdict["home_ms"])
            self.assertEqual(2550 + width, verdict["limit_ms"])
            self.assertEqual(verdict["passed"], width == 10)
            self.assertEqual(fast(t, t, m, b), verdict["passed"])
            rows.append(bytes(t.rows))
            keys.append(window.observation(t, f, 2, verdict["limit_ms"]))
        self.assertEqual(rows[0], rows[1])
        self.assertNotEqual(keys[0], keys[1])

    def test_native_batch_catches_every_boundary(self):
        for kind, start, width in (("pause", 3825, 55), ("link", 3819, 77)):
            for delta in (-1, 0, 1):
                with self.subTest(kind=kind, delta=delta):
                    job = replace(self.c, faults=(Fault(kind, start, width + delta),))
                    a = simulate(self.original, job)
                    b = simulate(self.shifted, job)
                    fixed = simulate(self.fixed, job)
                    self.assertEqual(fast(a, b, self.shifted, self.b), delta < 0)
                    self.assertEqual(fast(a, b, self.shifted, self.b), inspect(b)["passed"])
                    self.assertTrue(fast(a, fixed, self.fixed, self.b))
                    self.assertFalse(fast(a, fixed, self.original, self.b))
                    self.assertEqual(b.rows[-1].y[5:8], [4, 1, 5])

    def test_batch_motion_and_obligation_tampering(self):
        a = simulate(self.original, self.c)
        for field in (
            "phase",
            "position",
            "age",
            "motion",
            "command",
            "credit",
            "release",
            "permit",
            "bin",
            "idle",
            "later",
        ):
            b = simulate(self.fixed, self.c)
            with self.subTest(field=field):
                r = b.rows[432]
                if field == "phase":
                    r.y[8] += 1
                elif field == "position":
                    r.position += 1
                elif field == "age":
                    r.age += 1
                elif field == "motion":
                    r.motion += 1
                elif field == "command":
                    r.y[2] ^= 1
                elif field == "credit":
                    r.y[7] -= 1
                elif field == "release":
                    next(e for e in b.events if e.code == 4).ms += 1
                elif field == "permit":
                    r.x[0] ^= 1
                elif field == "bin":
                    r.y[5] += 1
                elif field == "idle":
                    b.rows[-1].y[8] = 0
                elif field == "later":
                    b.rows[-1].y[6] += 1
                self.assertFalse(fast(a, b, self.fixed, self.b))
                self.assertFalse(fast(b, b, self.fixed, self.b) and not inspect(b)["passed"])

    def test_hidden_failure_returns_to_passing_at_longer_width(self):
        d = ROOT / "results/return-window"
        raw = gzip.decompress((d / "pause-isolated.jsonl.gz").read_bytes())
        rows = [json.loads(s) for s in raw.splitlines()]
        run = [v for v in rows if v["at"] == 3825]
        self.assertEqual([x["span"] for x in run if x["edit"] == "wrong"], list(range(37, 46)))
        self.assertEqual(run[35]["edit"], "pass")
        self.assertEqual(run[45]["edit"], "pass")
        self.assertEqual(run[36]["at_ms"], 3870)
        self.assertEqual(run[36]["final"], run[36]["physical"])
