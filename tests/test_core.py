import json
import unittest
from dataclasses import replace
from pathlib import Path
from unittest.mock import patch

from cellproof.cases import KINDS, ROOT, Case, Fault
from cellproof.diagnose import PROJECTS
from cellproof.repair import propose, reductions
from cellproof.runtime import Controller, compile_st, project, simulate
from cellproof.screen import screen
from cellproof.wire import adu, decode, modbus_run, transact
from checks.audit import contract, inspect
from checks.packets import audit_pcap

FOLDERS = ROOT / "evidence/incidents"
CASE = Case.load(ROOT / "examples/interruption.json")
PROPOSAL = (FOLDERS / "restart/proposed.st").read_text()


class Commissioning(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.raw = compile_st(project("restart"))
        cls.fixed = compile_st(PROPOSAL)

    def test_nominal(self):
        for lot in ("GRG", "RG", "GGGG", "R"):
            trace = simulate(self.raw, Case(lot=lot))
            self.assertTrue(inspect(trace)["passed"])
            self.assertEqual(trace.rows[-1].y[5:8], [lot.count("G"), lot.count("R"), len(lot)])

    def test_ticket_history(self):
        original = simulate(self.raw, CASE)
        fixed = simulate(self.fixed, CASE)
        self.assertEqual(screen(original).ms, 1070)
        self.assertEqual(original.rows[-1].y[5:8], [3, 1, 3])
        self.assertEqual(fixed.rows[-1].y[5:8], [2, 1, 3])
        self.assertEqual(inspect(original)["failures"]["A04"]["ms"], 1000)
        self.assertEqual([r.x[:] for r in original.rows], [r.x[:] for r in fixed.rows])
        self.assertEqual(inspect(original)["deposits"], inspect(fixed)["deposits"])
        self.assertEqual([e.record() for e in original.events], [e.record() for e in fixed.events])
        self.assertTrue(inspect(fixed)["passed"])

    def test_open_loop_unchanged_receipt(self):
        with Controller(self.raw) as a, Controller(self.fixed) as b:
            rows = [
                [permit, 1, 0, 0, 0, 0, 0, 1, 0, 1, busy, 0, 2, receipt]
                for permit, receipt, busy in [(1, 0, 0), (1, 1, 0), (0, 1, 1), (1, 1, 1)]
            ]
            self.assertEqual([a.scan(x)[5] for x in rows], [0, 1, 1, 2])
            self.assertEqual([b.scan(x)[5] for x in rows], [0, 1, 1, 1])

    def test_minimal_replays_and_edits(self):
        for name in PROJECTS:
            with self.subTest(name=name):
                folder = FOLDERS / name
                src = project(name)
                m = compile_st(src)
                d = json.loads((folder / "diagnosis.json").read_text())
                case = Case.load(folder / "minimal.json")
                incident = simulate(m, case)
                signature = d["failure"]["code"]
                self.assertEqual(screen(incident).code, signature)
                self.assertFalse(inspect(incident)["passed"])
                for neighbor in reductions(case):
                    found = screen(simulate(m, neighbor))
                    self.assertFalse(found and found.code == signature)
                edit, _ = propose(src, case)
                self.assertEqual(edit.source, (folder / "proposed.st").read_text())
                self.assertTrue(inspect(simulate(compile_st(edit.source), case))["passed"])

    def test_no_progress_is_failure(self):
        idle = PROPOSAL.replace(
            "Conveyor := DriveOK AND NOT JamTrip AND NOT Seated;", "Conveyor := FALSE;"
        )
        result = inspect(simulate(compile_st(idle), CASE))
        self.assertIn("A05", result["failures"])
        self.assertIn("A01", result["failures"])

    def test_late_credit_is_not_an_accepted_repair(self):
        trace = simulate(self.fixed, CASE)
        credited = next(r for r in trace.rows if r.y[5] == 1)
        credited.y[5] = 0
        credited.y[7] = 0
        self.assertIsNone(screen(trace))
        self.assertIn("A04", inspect(trace)["failures"])

    def test_false_credit_and_blind_sort_rejected(self):
        for bad in [
            PROPOSAL.replace("Good := Good + 1;", "Good := Good + 2;"),
            PROPOSAL.replace("Divert := ImageReject;", "Divert := FALSE;"),
        ]:
            self.assertFalse(inspect(simulate(compile_st(bad), CASE))["passed"])

    def test_reject_weakening_and_truncation(self):
        with patch.object(Path, "read_bytes", return_value=b'{"require":[]}'):
            with self.assertRaises(ValueError):
                contract()
        t = simulate(self.fixed, CASE)
        t.rows = t.rows[:300]
        self.assertIn("A07", inspect(t)["failures"])

    def test_mismatch_and_reordering(self):
        c = replace(CASE, mismatch=1)
        self.assertIsNone(screen(simulate(self.raw, c)))
        changed = simulate(self.fixed, Case((Fault("reorder", 51, 355),), bus=4))
        self.assertTrue(any(e.code == 10 for e in changed.events))
        self.assertTrue(inspect(changed)["passed"])

    def test_fault_channels(self):
        for kind in KINDS:
            with self.subTest(kind=kind):
                trace = simulate(self.fixed, Case((Fault(kind, 232, 185),)))
                self.assertTrue(any(r.faults & (1 << KINDS.index(kind)) for r in trace.rows))
                self.assertTrue(inspect(trace)["passed"])

    def test_case_bounds(self):
        for kwargs in [
            dict(scan=0),
            dict(lot=""),
            dict(tx=30),
            dict(bus=True),
            dict(lot="W"),
            dict(faults=(Fault("jam", 4900, 150),)),
        ]:
            with self.assertRaises(ValueError):
                Case(**kwargs)
        with self.assertRaises(ValueError):
            Fault("undefined", 0, 2)

    def test_transport_exceptions(self):
        with self.assertRaises(ValueError):
            decode(adu(2, b"\x03"), 1)
        with Controller(self.raw) as plc:
            self.assertEqual(transact(plc, b"\x10", []), bytes([144, 3]))
            self.assertEqual(transact(plc, b"\x03", []), bytes([131, 2]))
            self.assertEqual(transact(plc, b"\x04", []), bytes([132, 1]))

    @unittest.skipUnless((ROOT / "build/loopback.so").is_file(), "run make tcp")
    def test_packet_capture(self):
        for m in (self.raw, self.fixed):
            trace, data = modbus_run(m, CASE)
            self.assertEqual(trace.fingerprint(), simulate(m, CASE).fingerprint())
            self.assertEqual(audit_pcap(data, trace)["transactions"], 992)
            bad = bytearray(data)
            bad[len(data) // 2 + 3] ^= 1
            with self.assertRaises(ValueError):
                audit_pcap(bad, trace)

    def test_invalid_st_never_runs(self):
        with self.assertRaises(RuntimeError):
            compile_st("FUNCTION_BLOCK SortCell\nfoobar := ;\nEND_FUNCTION_BLOCK")
