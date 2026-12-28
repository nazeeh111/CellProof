import csv
import json
import unittest
from xml.etree import ElementTree as ET

from cellproof.cases import ROOT
from cellproof.runtime import digest
from checks.electrical import CIRCUIT, evaluate
from models.design import MECH, assembly, scad, step
from models.robot import ASSETS, track, trajectory, urdf, world


class Engineering(unittest.TestCase):
    def test_cad_sources(self):
        solids = assembly()
        self.assertEqual(len({s.name for s in solids}), 69)
        self.assertEqual(step(solids), (MECH / "sorter.step").read_text())
        self.assertEqual(scad(solids), (MECH / "sorter.scad").read_text())
        for p in solids:
            self.assertGreater(min(p.size), 0)

    def test_robot_description(self):
        u, s = urdf()
        self.assertEqual(u, (ASSETS / "sorter.urdf").read_text())
        self.assertEqual(s, (ASSETS / "sorter.srdf").read_text())
        self.assertEqual(world(), (ASSETS / "cell.sdf").read_text())
        root = ET.fromstring(u)
        self.assertEqual({j.get("name") for j in root.findall("joint")}, {"y_travel", "z_extension"})
        self.assertEqual(len(root.findall(".//collision")), len(assembly()))
        sdf = ET.fromstring(world())
        self.assertEqual(
            {model.get("name") for model in sdf.findall(".//model")},
            {"base", "slide", "tool", "carrier"},
        )
        self.assertEqual(len(sdf.findall(".//visual")), len(assembly()) + 1)
        self.assertTrue(all(m.findtext("static") == "true" for m in sdf.findall(".//model")))

    def test_replayed_geometry(self):
        t = json.loads((ROOT / "evidence/incidents/restart/repaired.json").read_text())
        self.assertEqual(trajectory(t), (ASSETS / "trajectory.csv").read_text())
        frames = list(track(t))
        self.assertEqual(len(frames), 496)
        self.assertEqual(frames[-1][-2:], (2, 1))
        self.assertEqual((min(f[1] for f in frames), max(f[1] for f in frames)), (-0.108, 0.108))
        # The interruption freezes both axes, including the carried ticket.
        held = [f[1:7] for f in frames if 1000 <= f[0] < 1065]
        self.assertEqual(len(set(held)), 1)
        for f in frames:
            y, z = f[1:3]
            self.assertTrue(-0.108 <= y <= 0.108 and 0 <= z <= 0.036)
            if 0.001 < abs(y) < 0.107:
                self.assertEqual(z, 0)
        for p, q in zip(frames, frames[1:]):
            self.assertLessEqual(max(abs(p[j] - q[j]) for j in (1, 2)), 0.03)

    def test_netlist(self):
        record = json.loads((ROOT / "evidence/electrical/measurements.json").read_text())
        self.assertEqual(record["circuit_sha256"], digest(CIRCUIT.read_bytes()))
        measured = {k: v["observed"] for k, v in record["measurements"].items()}
        self.assertEqual(evaluate(measured), record["measurements"])
        measured["arm_90"] += 0.001
        with self.assertRaises(ValueError):
            evaluate(measured)
        with (ROOT / "models/electrical/io.csv").open() as f:
            regs = list(csv.DictReader(f))
        self.assertEqual([int(r["register"]) for r in regs], list(range(14)) + list(range(100, 109)))
