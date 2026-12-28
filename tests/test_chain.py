import json
import unittest

from cellproof.cases import ROOT, Case, Fault
from cellproof.repair import reductions
from cellproof.runtime import compile_st, simulate
from cellproof.screen import screen
from checks.audit import inspect
from checks.candidate import evaluate
from checks.controls import controls
from checks.job import check_job
from checks.replication import semantic


class ControllerReview(unittest.TestCase):
    def test_all_chain_minima(self):
        root = ROOT / "evidence/compound"
        source = (root / "original.st").read_text()
        job = json.loads((root / "job.json").read_text())
        self.assertEqual(len(job["steps"]), 4)
        for step in job["steps"]:
            module = compile_st(source)
            folder = root / step["directory"]
            case = Case.load(folder / "minimal.json")
            signature = step["finding"]["code"]
            self.assertEqual(screen(simulate(module, case)).code, signature)
            for c in reductions(case):
                f = screen(simulate(module, c))
                self.assertTrue(f is None or f.code != signature)
            source = (folder / "proposed.st").read_text()
        self.assertEqual((root / "proposed.st").read_text(), source)

    def test_proof_chain(self):
        record = json.loads((ROOT / "evidence/compound-verdict.json").read_text())
        replay = check_job(ROOT / "evidence/compound", record["seed"], ROOT / "examples/compound.st")
        self.assertTrue(replay["accepted"])
        self.assertEqual(json.loads(json.dumps(replay)), record)

    def test_specific_patch_rejected(self):
        code = controls()["memorized_pause"]
        r = evaluate("restart", code, 517901)
        self.assertTrue(r["tests"][0]["passed"])
        self.assertFalse(r["accepted"])
        self.assertEqual(sum(not q["passed"] for q in r["tests"][2:]), 2)

    def test_permanent_outage_is_no_recovery(self):
        c = Case(tuple(Fault("arm", t, min(1500, 4950 - t)) for t in (350, 1850, 3350, 4850)))
        m = compile_st((ROOT / "evidence/compound/proposed.st").read_text())
        t = simulate(m, c)
        self.assertFalse(inspect(t)["passed"])
        self.assertEqual(t.rows[-1].y[5:7], [0, 0])
        self.assertFalse(t.rows[-1].y[1])

    def test_replication_ignores_only_overhead(self):
        x = {"cost_ns": 3, "t": [{"ns": 55, "ms": 17, "hash": "a"}]}
        self.assertEqual(semantic(x), {"t": [{"ms": 17, "hash": "a"}]})


if __name__ == "__main__":
    unittest.main()
