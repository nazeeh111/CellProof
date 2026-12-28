import csv
import io
import json
import sys
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

from cellproof.__main__ import main
from cellproof.cases import ROOT, Case, Fault
from cellproof.commission import choose, development, transition_cases, unbooked_transition
from cellproof.runtime import compile_st, simulate
from cellproof.screen import screen
from cellproof.wire import modbus_run
from checks.audit import inspect
from checks.job import check_job
from checks.packets import audit_pcap

SOURCE = ROOT / "examples/edge.st"
EVIDENCE = ROOT / "evidence/edge"


class IncomingReceipt(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.raw = compile_st(SOURCE.read_text())
        cls.fixed = compile_st((EVIDENCE / "proposed.st").read_text())
        cls.report = json.loads((EVIDENCE / "job.json").read_text())
        cls.case = Case.from_dict(cls.report["steps"][0]["case"])

    def test_discover_and_regenerate(self):
        probes = list(transition_cases(simulate(self.raw, Case())))
        self.assertEqual(len(probes), 49)
        self.assertIn(self.case, probes)
        self.assertNotIn(self.case, list(development()))
        self.assertEqual(self.report["transition_probes"], len(probes))
        stock = list(development())
        self.assertEqual(len(stock), 58)
        self.assertTrue(all(inspect(simulate(self.raw, c))["passed"] for c in stock))
        trials = list(dict.fromkeys(stock + probes))
        self.assertEqual(trials, [Case.from_dict(c) for c in self.report["development"]])
        # Simulate in order and regenerate the proposal from the first alert.
        prior = []
        for c in trials:
            run = simulate(self.raw, c)
            error = screen(run)
            if error:
                break
            prior.append(c)
        self.assertEqual(c, self.case)
        self.assertEqual(error.code, "tally")
        mini = Case.load(EVIDENCE / "step-01/minimal.json")
        candidate, attempts = choose(SOURCE.read_text(), error, run, prior, mini)
        self.assertEqual(candidate.source, (EVIDENCE / "proposed.st").read_text())
        self.assertEqual(attempts, self.report["steps"][0]["attempts"])

    def test_cannot_drop_witness(self):
        # Change only the in-memory job manifest, preserving the archived inputs.
        log = EVIDENCE / "job.json"
        altered = json.loads(log.read_text())
        altered["development"].remove(altered["steps"][0]["case"])
        read = Path.read_text
        with patch.object(Path, "read_text", lambda p: json.dumps(altered) if p == log else read(p)):
            with self.assertRaisesRegex(ValueError, "original failing job"):
                check_job(EVIDENCE, 0, SOURCE)

    def test_reduced_replay_and_wire(self):
        mini = Case.load(EVIDENCE / "step-01/minimal.json")
        self.assertEqual(mini, Case((Fault("pause", 580, 1),), lot="G"))
        self.assertTrue(inspect(simulate(self.raw, mini.without(0)))["passed"])
        self.assertEqual(screen(simulate(self.raw, mini)).code, "tally")
        self.assertTrue(inspect(simulate(self.fixed, mini))["passed"])
        before, after = (simulate(m, self.case) for m in (self.raw, self.fixed))
        hit, resumed = unbooked_transition(before)
        self.assertEqual((hit.ms, hit.x[13], resumed.ms, resumed.y[7]), (580, 1, 590, 0))
        self.assertIsNone(unbooked_transition(after))
        self.assertEqual(before.rows[-1].y[5:7], [1, 1])
        self.assertEqual(after.rows[-1].y[5:7], [2, 1])
        self.assertEqual(bytes(before.events), bytes(after.events))
        for module, reference in ((self.raw, before), (self.fixed, after)):
            streamed, packets = modbus_run(module, self.case)
            self.assertEqual(streamed.fingerprint(), reference.fingerprint())
            self.assertEqual(audit_pcap(packets, reference)["transactions"], 992)

    def test_frozen_verdict(self):
        verdict = json.loads((ROOT / "evidence/edge-verdict.json").read_text())
        result = check_job(EVIDENCE, verdict["seed"], SOURCE)
        self.assertEqual(json.loads(json.dumps(result)), verdict)
        self.assertTrue(result["accepted"])
        self.assertEqual(len(result["tests"]), 184)

    def test_replay_export_and_reject_drift(self):
        step = EVIDENCE / "step-01"
        doc = dict(
            project="edge",
            scenario=self.case.to_dict(),
            original=json.loads((step / "original.json").read_text()),
            proposed=json.loads((step / "repaired.json").read_text()),
        )
        path = Path("example-studio-export.json")
        read = Path.read_text
        printed = io.StringIO()
        with (
            patch.object(Path, "read_text", lambda p: json.dumps(doc) if p == path else read(p)),
            patch.object(sys, "argv", ["cellproof", "replay", "--case", str(path)]),
            redirect_stdout(printed),
        ):
            main()
            self.assertIn("Both exported traces match", printed.getvalue())
            doc["proposed"]["rows"][59][29] += 1
            with self.assertRaisesRegex(SystemExit, "differs from the exported trace"):
                main()

    def test_adjacent_scans(self):
        with (ROOT / "results/receipt-edges.csv").open() as f:
            rows = list(csv.DictReader(f))
        expected = {
            (p, law, t, d)
            for p in range(1200, 1224)
            for law in (0, 1)
            for t in range(1, 4)
            for d in (-1, 0, 1)
        }
        for r in rows:
            d = int(r["offset_scans"])
            ticket = int(r["ticket"])
            expected.remove((int(r["profile"]), int(r["alternate"]), ticket, d))
            self.assertEqual(int(r["pause_ms"]), int(r["sample_scan_ms"]) + d * int(r["scan_ms"]))
            self.assertEqual(r["original_failures"], "A04,A05" if not d else "")
            self.assertEqual(r["edited_failures"], "")
            for label, bin_id in [("good", "G"), ("reject", "R")]:
                n = r["lot"].count(bin_id)
                self.assertEqual(int(r["edited_" + label]), n)
                self.assertEqual(
                    int(r["original_" + label]), n - int(not d and r["lot"][ticket - 1] == bin_id)
                )
        self.assertFalse(expected)
