"""Independent native checks for the signal adapter and portable regressions."""

import json
import random
import subprocess
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from cellproof.adapter import compile_mapped, declarations, generate, lexical_source
from cellproof.cases import ROOT, Case
from cellproof.runtime import Controller, simulate
from checks.audit import inspect
from checks.dropin import evaluate, read
from checks.imported import FIXTURES, NAMES, frozen, rebuild
from checks.receipts import reconcile
from checks.state_transfer import audit as transfer_state


class ImportedTest(unittest.TestCase):
    def test_generated_code_and_identity(self):
        frozen()
        for name in NAMES:
            with self.subTest(name=name):
                doc, source, proposed = rebuild(name)
                job = Case.from_dict(doc["job"])
                old = simulate(compile_mapped(source, doc["mapping"], job.scan), job)
                fixed = simulate(compile_mapped(proposed, doc["mapping"], job.scan), job)
                self.assertEqual(json.loads(json.dumps(old.export())), doc["original"])
                self.assertEqual(reconcile(old)["first_mismatch"], {"credit": doc["signature"]["at"]})
                self.assertEqual(bytes(old.events), bytes(fixed.events))
                self.assertEqual(old.rows[-1].y[5:7], fixed.rows[-1].y[5:7])
                self.assertTrue(inspect(fixed)["passed"])
                self.assertFalse(inspect(old)["passed"])

    def test_matched_private_state(self):
        for name in NAMES:
            doc, src, _ = rebuild(name)
            observation = transfer_state(doc, src)
            self.assertEqual(observation, json.loads((FIXTURES / name / "state.json").read_text()))
            self.assertEqual(sum(s["bidirectional"] for s in observation["tests"]), 1)
        doc["control"]["rows"][5][1] += 1
        with self.assertRaisesRegex(ValueError, "Reference"):
            transfer_state(doc, src)

    def test_tamper_detection(self):
        doc, source, edit = rebuild("ParcelStation")
        with self.assertRaisesRegex(ValueError, "Incorrect original"):
            evaluate(doc, source + " ", edit)
        doc["original"]["rows"][0][3] += 1
        with self.assertRaisesRegex(ValueError, "diverge"):
            evaluate(doc, source, edit)
        doc, source, edit = rebuild("SortLane")
        doc["control"]["events"][0][3] ^= 1
        with self.assertRaisesRegex(ValueError, "diverge"):
            evaluate(doc, source, edit)
        with TemporaryDirectory() as tmp:
            f = Path(tmp) / "invalid.html"
            f.write_text("<html><script>throw new Error()</script></html>")
            with self.assertRaisesRegex(ValueError, "unique fixture"):
                read(f)

    def test_exact_bytes_with_line_and_nested_comments(self):
        doc = read(FIXTURES / "SortLane/record.json")
        text = (
            "\ufeff(* https://example.invalid/abc (* état *) *)\n"
            "// (* not an open IEC comment\n"
            + doc["source"].replace("IF active THEN", "IF active THEN // Current booking")
            + "// end of file"
        ).replace("\n", "\r\n")
        native = compile_mapped(text, doc["mapping"], doc["job"]["scan"])
        work = Path(native._name).parent
        self.assertEqual((work / "controller.st").read_bytes(), text.encode())
        compiler_input = (work / "compiler-input.st").read_bytes()
        self.assertIn(b"https://example.invalid/abc", compiler_input)
        self.assertNotIn(b"Current booking", compiler_input)
        self.assertEqual(compiler_input.count(b"\n"), text.count("\n"))
        self.assertEqual(generate(text, doc["mapping"]), generate(doc["source"], doc["mapping"]))
        run = simulate(native, Case.from_dict(doc["job"]))
        self.assertEqual(json.loads(json.dumps(run.export())), doc["original"])
        with self.assertRaisesRegex(ValueError, "Unclosed"):
            lexical_source("(* https://example.invalid/")

    def test_reject_binding_changes(self):
        doc, source, _ = rebuild("Weiche")
        pic = doc["mapping"]
        for names in [{"name": "Sperre"}, {"name": "Meldung + 1"}, {"type": "DINT"}, {"invert": True}]:
            m = json.loads(json.dumps(pic))
            m["signals"]["booked"].update(names)
            with self.assertRaises(ValueError):
                generate(source, m)
        pic["constants"]["Meldung"] = 0
        with self.assertRaises(ValueError):
            generate(source, pic)
        with self.assertRaises(ValueError):
            declarations("PROGRAM T VAR a, A : BOOL; END_VAR END_PROGRAM")

    def test_standard_blocks_native_oracle(self):
        """Use real MATIEC for expected outputs, including boundaries across one second."""
        doc = read(FIXTURES / "ParcelStation/record.json")
        head = doc["source"].split("VAR\n    AccountedThrough", 1)[0]
        body = """VAR
    DelayA : TON;
    DelayB : TOF;
    DelayC : TP;
    Rising : R_TRIG;
    Falling : F_TRIG;
    LatchA : SR;
    LatchB : RS;
    Asc : CTU;
    Desc : CTD;
    j, total : INT;
END_VAR
DelayA(IN := RunEnable, PT := T#20ms);
DelayB(IN := LinkHealthy, PT := T#30ms);
DelayC(IN := PhotoCell, PT := T#40ms);
Rising(CLK := Carrying);
Falling(CLK := InMotion);
LatchA(S1 := GripRequest, R := IsBad);
LatchB(S := AxisReady, R1 := Blockage);
Asc(CU := ResultReady, R := ReleasedToReject, PV := 2);
Desc(CD := PhotoCell, LD := DriveReady, PV := 3);
GripRequest := DelayA.Q;
AxisEnable := DelayB.Q;
RejectLane := DelayC.Q;
BeltRun := (Rising.Q XOR Falling.Q) XOR (LatchA.Q1 XOR LatchB.Q1);
Accepted := Asc.CV;
Rejected := Desc.CV;
LastPosted := SEL(Asc.Q, CarrierNo, ReleaseNo);
RequestNo := 0;
IF DelayA.ET >= T#10ms THEN RequestNo := RequestNo + 1; END_IF;
IF DelayB.ET >= T#10ms THEN RequestNo := RequestNo + 2; END_IF;
IF DelayC.ET >= T#10ms THEN RequestNo := RequestNo + 4; END_IF;
total := 0;
FOR j := 1 TO 3 DO
    total := total + j;
END_FOR;
CASE CarrierNo OF
    1..3: Status := total;
    4, 5: Status := ABS(ReleaseNo - CarrierNo);
ELSE
    Status := MAX(ReleaseNo, CarrierNo) MOD 3;
END_CASE;
END_FUNCTION_BLOCK
"""
        records = []
        rng = random.Random(81941)
        for k, source in enumerate(
            (
                head + body,
                head + body.replace("20ms", "0ms").replace("30ms", "0ms").replace("40ms", "0ms"),
            )
        ):
            scan = 10 if not k else 13
            lib = compile_mapped(source, doc["mapping"], scan)
            inputs = [[0] * 14, [1] * 14]
            for _ in range(80):
                x = [rng.randrange(2) for _ in range(12)] + [rng.randrange(7) for _ in range(2)]
                inputs.extend([x] * rng.randint(1, 7))
            with Controller(lib) as plc:
                expected = [plc.scan(x) for x in inputs]
            records.append(
                dict(
                    source=source,
                    name=f"blocks-{scan}",
                    scan=scan,
                    map=doc["mapping"],
                    c=generate(source, doc["mapping"])[0],
                    inputs=inputs,
                    outputs=expected,
                )
            )
        subprocess.run(
            ["node", "tests/compiler.mjs"], cwd=ROOT, input=json.dumps(records), text=True, check=True
        )
