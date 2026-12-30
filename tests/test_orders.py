"""Check the late-credit witnesses, inconclusive histories and altered screen logs."""

import unittest
from copy import deepcopy
from dataclasses import replace

from cellproof.adapter import compile_mapped
from cellproof.cases import Case
from cellproof.runtime import canonical, simulate
from cellproof.wire import modbus_run
from checks import dropin, grades, orders
from checks.order_results import EDITS, EVIDENCE, INPUT, RESULTS, WIRING, read, replay_edit, summary
from checks.packets import audit_pcap


class OrderChecks(unittest.TestCase):
    def test_reported_comparisons(self):
        data = summary()
        self.assertEqual(data["pause"]["passed"]["narrow"], 56)
        self.assertEqual(data["link"]["passed"]["narrow"], 88)

    def test_matching_release_and_all_orders(self):
        board = read(WIRING)
        code = INPUT.read_bytes().decode()
        for kind in ("pause", "link"):
            with self.subTest(kind=kind):
                d = EVIDENCE / kind
                doc = read(d / "record.json")
                log = read(d / "order-search.json")
                checked = orders.verify(code, board, log, doc)
                self.assertEqual(checked, read(RESULTS / (kind + "-screen.json")))
                c = Case.from_dict(doc["job"])
                m = compile_mapped(code, board, c.scan)
                result = grades.context(
                    m,
                    c,
                    simulate(m, replace(c, faults=())),
                    simulate(m, c),
                    doc["signature"],
                    dropin.failure,
                )
                self.assertEqual(canonical(result), canonical(read(d / "grade-context.json")))
                self.assertEqual(result["baseline"]["releases"], result["exposure"]["releases"])

    def test_warm_process_does_not_change_archived_wire_verdict(self):
        # Reproduce the six preceding connections that exposed the problem.
        case = Case.from_dict(read(EVIDENCE / "pause/record.json")["job"])
        module = compile_mapped(INPUT.read_bytes().decode(), read(WIRING), case.scan)
        for _ in range(6):
            trace, packets = modbus_run(module, case)
            self.assertEqual(audit_pcap(packets, trace)["transactions"], 1768)
        report = replay_edit("link", "narrow", EDITS["narrow"])
        self.assertFalse(report["accepted"])
        self.assertEqual(report["grades"]["passed"], 88)
        self.assertEqual(report, read(RESULTS / "link-narrow.json.gz"))

    def test_false_completion_and_tied_patterns(self):
        rows = [dict(lot=s, outcome="same" if "G" in s[:2] else "pass") for s in grades.words(3)]
        p = grades.patterns("GGG", rows)
        self.assertEqual(p["supports"], ["*G*", "G**"])
        self.assertFalse(p["exact"])
        # An unavailable or retimed order cannot support a generalization.
        altered = deepcopy(rows)
        for r in altered:
            if r["lot"] in ("RGG", "GRG"):
                r["outcome"] = "shifted"
        limited = grades.patterns("GGG", altered)
        self.assertEqual(limited["supports"], ["GG*"])
        self.assertEqual(limited["other"], 2)
        self.assertFalse(limited["exact"])
        with self.assertRaisesRegex(ValueError, "Incomplete"):
            grades.patterns("GGG", rows[:-1])
        with self.assertRaisesRegex(ValueError, "did not reproduce"):
            grades.patterns("RRG", rows)

    def test_altered_or_missing_order_is_rejected(self):
        d = EVIDENCE / "pause"
        src = INPUT.read_bytes().decode()
        log = read(d / "order-search.json")
        log["orders"][0]["tests"][0]["span"] += 1
        with self.assertRaisesRegex(ValueError, "Different control"):
            orders.verify(src, read(WIRING), log)
