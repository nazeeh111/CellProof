import csv
import gzip
import json
import unittest
from collections import Counter
from dataclasses import replace

from cellproof.cases import ROOT, Case
from cellproof.library import example
from cellproof.runtime import compile_st, digest, simulate
from checks.motion import check_trace, phase_samples
from checks.motion_samples import check as check_samples
from models.motion import envelope, service_ms, specification
from tools.motion_figure import graphic


class RobotPath(unittest.TestCase):
    def test_phase_curves_and_speed_limits(self):
        self.assertEqual(phase_samples(), dict(good=1001, reject=1001))
        self.assertEqual(
            specification(),
            dict(
                y_travel=dict(limit_m_s=3, peak_mm=900, min_ms=300),
                z_extension=dict(limit_m_s=3, peak_mm=450, min_ms=150),
            ),
        )
        for n in range(1, 7):
            case = Case(cycle=240, lot="R" * n, mismatch=1)
            law = envelope(case)
            self.assertEqual(law["minimum_setting_ms"], 254 if n < 3 else 277)
            self.assertEqual(law["durations_ms"], [286, 309, 263, 286, 309, 263][:n])
            minimal = replace(case, cycle=law["minimum_setting_ms"])
            self.assertEqual(envelope(minimal)["over_limit"], [])
            self.assertTrue(envelope(replace(minimal, cycle=minimal.cycle - 1))["over_limit"])
        with self.assertRaises(ValueError):
            service_ms(Case(), 0)

    def test_invisible_overspeed(self):
        folder = ROOT / "results/motion"
        receipt = json.loads((folder / "summary.json").read_text())
        block = compile_st(example("restart").proposed.read_text())
        for name in ("witness", "control"):
            entry = receipt[name].copy()
            case = Case.from_dict(entry.pop("case"))
            trace = simulate(block, case)
            self.assertEqual(check_trace(trace, specification()), entry)
            self.assertEqual(entry["plc_pass"], 1)
        self.assertEqual(receipt["witness"]["profile_over"], 1)
        self.assertEqual(receipt["witness"]["sampled_over"], 0)
        self.assertEqual(receipt["control"]["profile_over"], 0)

    def test_quantization_control(self):
        sample = check_samples()
        self.assertEqual(sample, json.loads((ROOT / "evidence/motion-sampling.json").read_text()))
        self.assertEqual(graphic(), (ROOT / "docs/return-speed.svg").read_text())
        self.assertEqual(sample["between_scans"]["reported_peak_interval"], [525, 550])
        self.assertEqual(
            Case.load(ROOT / "examples/fast-return.json"), Case(scan=25, cycle=240, lot="G")
        )
        self.assertTrue(all(x["csv_peak"] > 3 >= x["exact_secant_peak"] for x in sample["boundary"]))

    def test_full_cartesian_grid(self):
        folder = ROOT / "results/motion"
        receipt = json.loads((folder / "summary.json").read_text())
        data = gzip.decompress((folder / "grid.csv.gz").read_bytes())
        self.assertEqual(digest(data), receipt["grid_sha256"])
        rows = list(csv.DictReader(data.decode().splitlines()))
        expected = {
            (p, b, v, k)
            for p in range(4, 26)
            for b in range(2)
            for v in range(600, 1401, 100)
            for k in range(240, 601, 30)
        }
        counts = Counter()
        for r in rows:
            key = tuple(int(r[k]) for k in ("scan", "alternate", "speed", "cycle"))
            expected.remove(key)
            p, alt, v, k = key
            self.assertEqual(int(r["profile_over"]), int(k < 300 - (23 if alt else 0)))
            counts[alt] += int(r["profile_over"] == "1" and r["sampled_over"] == "0")
        self.assertFalse(expected)
        for i, law in enumerate(["nominal", "alternate"]):
            self.assertEqual(receipt["summaries"][law]["missed"], counts[i])
