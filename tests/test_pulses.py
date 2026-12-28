import json
import subprocess
import sys
import unittest
from dataclasses import replace

from cellproof.cases import ROOT, Case, Fault
from cellproof.dispatch import decision
from cellproof.library import example
from cellproof.runtime import compile_st, simulate
from cellproof.screen import screen
from checks.audit import inspect
from checks.dispatch import check
from checks.pulses import control, samples
from experiments.pulses import clock, rectangles, sweep


class PulseProof(unittest.TestCase):
    def test_equivalence_definition(self):
        # Directly enumerate truth vectors for irregular read times and both edges.
        slots = [0, 4, 12, 13, 29, 35]
        points = [(s, w) for s in range(31) for w in range(1, 9)]

        def hit(s, w):
            return tuple(s <= t < s + w for t in slots)

        for at, width in points:
            expected = {q for q in points if hit(at, width) == hit(*q)}
            self.assertEqual(set(rectangles(slots, at, width, 30, 1, 8, 40)), expected)

    def test_clock_and_twin(self):
        for law in (0, 1):
            base = Case(scan=9, mismatch=law, lot="RGR", offset=4, bus=14)
            case = replace(base, faults=(Fault("glint", 129, 12),))
            tr = simulate(compile_st(example("beam").source.read_text()), case)
            self.assertEqual(list(clock(tr)), list(samples(tr)))
        self.assertEqual(control()["passed"], [True, False])
        for forbidden in ["arm", "brake", "pause", "jam", "camera", "bounce"]:
            with self.assertRaisesRegex(ValueError, "sampled"):
                sweep(Case(), "beam", forbidden, 5, 1, 6)

    def test_small_grid_with_no_read(self):
        data, groups = sweep(Case(bus=15, offset=10), "beam", "glint", 28, 1, 9)
        self.assertEqual(len(data), 29 * 9)
        self.assertEqual(sum(g["size"] for g in groups), len(data))
        self.assertEqual(len(groups), 3)
        self.assertEqual(len({r["group"] for r in data if r["sampled"] == 0}), 1)
        for row in data:
            c = Case(bus=15, offset=10, faults=(Fault("glint", row["at"], row["width"]),))
            tr = simulate(compile_st(example("beam").source.read_text()), c)
            verdict = inspect(tr)
            self.assertEqual(verdict["passed"], not bool(row["violations"]))
            self.assertEqual(verdict["limit_ms"], row["limit_ms"])

    def test_visible_and_overwritten_samples(self):
        base = Case.load(ROOT / "examples/coasting-eye.json")
        module = compile_st(example("beam").source.read_text())
        for start, at, alert in [(114, 118, None), (120, 132, "empty")]:
            tr = simulate(module, replace(base, faults=(Fault("glint", start, 15),)))
            self.assertEqual([t for t in samples(tr) if start <= t < start + 15], [at])
            f = screen(tr)
            self.assertEqual(f.code if f else None, alert)
            self.assertEqual(any(r.ms - r.age == at for r in tr.rows), bool(alert))

    def test_disambiguation(self):
        record = check()
        self.assertEqual(
            json.loads(json.dumps(record)),
            json.loads((ROOT / "evidence/optical/dispatch.json").read_text()),
        )
        c = Case.load(ROOT / "examples/coasting-eye.json")
        a = simulate(compile_st(example("beam").source.read_text()), c)
        self.assertEqual(screen(a).code, "coast")
        times = decision(a, screen(a))
        self.assertEqual(
            [times[k] for k in ("sample_ms", "seat_ms", "scan_ms", "grip_ms")], [268, 284, 285, 289]
        )
        self.assertFalse(any(r.faults for r in a.rows))
        self.assertEqual(a.rows[-1].y[5:7], [2, 1])
        self.assertEqual([a.rows[-1].good, a.rows[-1].scrap], [2, 1])
        self.assertFalse(inspect(a)["passed"])
        b = simulate(compile_st(example("beam").proposed.read_text()), c)
        self.assertTrue(inspect(b)["passed"])
        self.assertEqual(b.rows[-1].y[5:7], [1, 2])

    def test_new_incident(self):
        path = ROOT / "evidence/optical"
        record = json.loads((path / "verification/beam.json").read_text())
        # A fresh lwIP clock reproduces the archived ACK schedule regardless
        # of earlier TCP fixtures in the unittest process.
        output = ROOT / "out/tests/optical"
        subprocess.run(
            [
                sys.executable,
                "-m",
                "checks.verify",
                "--incidents",
                path,
                "--project",
                "beam",
                "--seed",
                "139531",
                "--rounds",
                "16",
                "--wire",
                "--out",
                output,
            ],
            cwd=ROOT,
            check=True,
            stdout=subprocess.PIPE,
        )
        self.assertEqual(json.loads((output / "beam.json").read_text()), record)
        self.assertEqual(record["passed"], 268)
