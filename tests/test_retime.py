import copy
import json
import subprocess
import sys
import unittest

from cellproof.cases import ROOT, Case, Fault
from cellproof.library import LIBRARY, example
from cellproof.runtime import compile_st, simulate
from cellproof.triggers import POLICIES, Rule, engine, learn, learn_from, play
from checks.lab import verify
from checks.retime import expected, inputs, onset, qualify
from experiments.retime_report import report


class Reactive(unittest.TestCase):
    def test_nominal_control_and_irrelevant_suffix(self):
        for name in LIBRARY:
            entry = example(name)
            src = entry.source.read_text()
            case = Case.from_dict(entry.record()["case"])
            trace = simulate(compile_st(src), case)
            d = case.faults[0]
            pre = inputs(trace)
            for method in POLICIES:
                rule = learn_from(trace, method)
                self.assertEqual(rule.to_dict(), expected(pre, d, method))
                again = play(engine(src), case.without(0), rule)
                self.assertEqual(again.onset, d.at)
                self.assertEqual(again.run.fingerprint(), trace.fingerprint())
                # Arbitrary changes on and after onset cannot affect rule selection.
                saved = copy.deepcopy(trace)
                for row in saved.rows:
                    if row.ms >= d.at:
                        row.x[:] = [0] * 14
                self.assertEqual(learn_from(saved, method), rule)

    def test_no_prescience(self):
        x = [0] * 14
        x[0] = x[1] = x[10] = 1
        x[12] = 2
        a = Fault("pause", 100, 5)
        with self.assertRaisesRegex(ValueError, "strictly before"):
            learn([(100, x)], a)
        self.assertEqual(learn([], a), Rule("pause", 5, "clock", 0, 100))
        self.assertEqual(learn([(30, x), (50, x)], a).delay, 70)
        for field in (0, 1):
            offline = x[:]
            offline[field] = 0
            self.assertEqual(learn([(80, offline)], a).milestone, "clock")
        with self.assertRaises(ValueError):
            Rule("pause", 5, "ticket", 1, 0)
        with self.assertRaises(ValueError):
            Rule("jam", 10, "busy", 0, 30)

    def test_missed_and_late_triggers(self):
        src = example("restart").source.read_text()
        c = Case(lot="G")
        baseline = simulate(compile_st(src), c)
        for rule, reason in (
            (Rule("pause", 1, "busy", 2, 30), "unobserved"),
            (Rule("pause", 1, "busy", 1, 2000), "late"),
        ):
            response = play(engine(src), c, rule)
            self.assertEqual(response.status, reason)
            self.assertEqual(response.run.fingerprint(), baseline.fingerprint())
            self.assertEqual([response.observed, None], onset(inputs(baseline), rule.to_dict(), c))
        crowded = Case((Fault("pause", 50, 20),) * 8)
        with self.assertRaises(ValueError):
            play(engine(src), crowded, Rule("pause", 1, "ticket", 1, 1))

    def test_edit_cannot_evade_trigger(self):
        self.assertEqual(
            qualify("", (10, 11), (None, None), "coast", "coast", "A02", "", True), "edit_retimed"
        )
        self.assertEqual(
            qualify("", (10, 11), (11, 12), "coast", "coast", "A02", "", True), "edit_retimed"
        )
        self.assertEqual(
            qualify("", (10, 11), (10, 11), "overcount", "overcount", "A04", "", False), "motion_changed"
        )
        self.assertEqual(
            qualify("A06", (10, 11), (10, 11), "coast", "coast", "A02", "", True), "baseline"
        )
        self.assertEqual(
            qualify("", (10, 11), (10, 11), "stall", "stall", "A05", "A05", True), "edit_failed"
        )

    def test_same_foreground_schedule_and_changed_clocks(self):
        e = example("restart")
        program = e.source.read_text()
        case = Case.from_dict(e.record()["case"])
        source = simulate(compile_st(program), case)
        self.assertEqual(learn_from(source), Rule("pause", 65, "busy", 2, 30))
        for j in [Case(mismatch=1), Case((Fault("pause", 0, 101),), scan=16, bus=11, rx=3, tx=10)]:
            for method in POLICIES:
                rule = learn_from(source, method)
                for who in [program, e.proposed.read_text()]:
                    result = play(engine(who), j, rule)
                    self.assertEqual(result.status, "fired")
                    base = simulate(compile_st(who), j)
                    self.assertEqual(
                        [result.observed, result.onset], onset(inputs(base), rule.to_dict(), j)
                    )
                    fixed = simulate(compile_st(who), result.run.case)
                    self.assertEqual(result.run.fingerprint(), fixed.fingerprint())
                    for a, b in zip(result.run.rows, base.rows, strict=True):
                        if a.ms >= result.onset:
                            break
                        self.assertEqual(a.record(), b.record())

    def test_download_and_false_results(self):
        doc = json.loads((ROOT / "examples/cellproof-restart-timing.json").read_text())
        # Match the CLI's initial transport state for exact packet counts.
        output = ROOT / "out/tests/lab.json"
        subprocess.run(
            [
                sys.executable,
                "-m",
                "checks.lab",
                "examples/cellproof-restart-timing.json",
                "--wire",
                "--require",
                "milestone",
                "--out",
                output,
            ],
            cwd=ROOT,
            check=True,
            stdout=subprocess.PIPE,
        )
        audit = json.loads(output.read_text())
        self.assertEqual(audit, json.loads((ROOT / "evidence/timing-lab.json").read_text()))
        for mode, at, status in [
            ("clock", 1000, "no_violation"),
            ("ticket", 1090, "supported"),
            ("milestone", 1130, "supported"),
        ]:
            trial = audit["comparisons"][mode]
            self.assertEqual((trial["applied_ms"], trial["verdict"]), (at, status))
            self.assertEqual(trial["modbus"]["edited"]["transactions"], 992)
        for key, value in [
            ("observed", 0),
            ("onset", 1000),
            ("original_failures", ""),
            ("ledger_history", False),
        ]:
            bad = copy.deepcopy(doc)
            bad["runs"]["milestone"][key] = value
            with self.assertRaisesRegex(ValueError, "differs"):
                verify(bad)

    def test_reusing_transport_preserves_every_transaction(self):
        from cellproof.wire import modbus_run
        from checks.packets import audit_pcap

        item = example("restart")
        case = Case.from_dict(item.record()["case"])
        m = compile_st(item.source.read_text())
        trace = simulate(m, case)
        for _ in range(3):
            replay, packets = modbus_run(m, case)
            self.assertEqual(replay.fingerprint(), trace.fingerprint())
            # The persistent stack clock can move a pure ACK over a run
            # boundary. Check the whole stream and both directions each time.
            proof = audit_pcap(packets, trace)
            self.assertEqual((proof["transactions"], proof["scans"]), (992, 496))
            self.assertEqual((proof["request_bytes"], proof["response_bytes"]), (26288, 19344))

    def test_retuned_statistics(self):
        folder = ROOT / "results/retime"
        result = report(folder)
        self.assertEqual(result, json.loads((folder / "summary.json").read_text()))
        t = result["targets"]["retuned"]["total"]
        self.assertEqual(
            [t[k] for k in ("clock", "ticket", "milestone", "gains", "losses")], [586, 626, 704, 131, 13]
        )
        self.assertAlmostEqual(result["primary"]["fraction"], 118 / 840)
        self.assertEqual(t["both"] + t["losses"] + t["gains"] + t["neither"], 840)
