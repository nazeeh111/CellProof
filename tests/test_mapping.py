"""An alternative observation changes the verdict while the program is untouched."""

import json
import unittest
from copy import deepcopy

from cellproof.runtime import ROOT
from checks.mapping import minimum_questions, split
from tools.attribution_data import mapping_rows


class TerminalQuestions(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.controller = (ROOT / "examples/independent/SortLane.st").read_text()
        cls.record = json.loads((ROOT / "evidence/imported/SortLane/record.json").read_bytes())
        cls.report = json.loads((ROOT / "results/mapping/SortLane.json").read_bytes())

    def test_default_questions_reach_the_independent_bound(self):
        for name, g in (("SortLane", 2), ("ParcelStation", 2), ("Weiche", 3)):
            with self.subTest(name=name):
                archive = json.loads((ROOT / "results/mapping" / (name + ".json")).read_bytes())
                m = archive["inference"]
                self.assertEqual(archive["optimum"], minimum_questions(m))
                self.assertEqual(archive["optimum"]["worst_case"], g + 4)
                self.assertEqual(m["default_questions"], {str(g + 4): g * (g - 1) * 72})
                doc = json.loads((ROOT / "evidence/imported" / name / "record.json").read_bytes())
                mapping_rows(name, name, doc)

    def test_question_bound_needs_the_joint_candidates(self):
        for mode in ("missing", "duplicate", "relabel", "invented", "lost answer"):
            with self.subTest(mode=mode):
                probe = deepcopy(self.report["inference"])
                rows = probe["joint"]["rows"]
                if mode == "missing":
                    rows.pop()
                elif mode == "duplicate":
                    rows[-1] = rows[0]
                elif mode == "relabel":
                    probe["joint"]["roles"][0] = "absent"
                elif mode == "invented":
                    rows[0][0] = 999
                else:
                    probe["uncertain"]["booked"].append({"name": "Extra", "invert": False})
                with self.assertRaises(ValueError):
                    minimum_questions(probe)

    def test_alternatives_must_agree_on_every_other_output(self):
        result = split(self.controller, self.record["mapping"], self.report["inference"])
        self.assertEqual(result, self.report["split"])
        self.assertTrue(result["verdicts"]["cursor"]["passed"])
        self.assertFalse(result["verdicts"]["nLastPosted"]["passed"])

    def test_independent_replay_rejects_edited_evidence(self):
        for k in ("prior", "time", "bin", "removed"):
            with self.subTest(k=k):
                probe = deepcopy(self.report["inference"])
                witness = probe["review"]["comparison"]
                if k == "prior":
                    witness["fields"][0]["before"] += 1
                elif k == "time":
                    witness["at"] += 10
                elif k == "bin":
                    witness["bin"] = "G"
                else:
                    witness["fields"].pop()
                with self.assertRaises(ValueError):
                    split(self.controller, self.record["mapping"], probe)
