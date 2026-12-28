"""Stress both sides of a newly sampled receipt in the second controller design.

Retain every line profile and lot used in the timing experiment. For each
motion law, independently observe when each ticket first reaches the input
register. Remove permission for one millisecond on that scan, one scan before,
and one scan after. This is a separate targeted check after the edit is frozen.
"""

import csv
import json
from collections import Counter
from dataclasses import replace

from cellproof.cases import ROOT, Case, Fault
from cellproof.runtime import compile_st, simulate
from checks.audit import inspect
from checks.study import codes
from checks.verify import require
from experiments.report import read


def run():
    trials = ROOT / "results/raw"
    old = compile_st((ROOT / "examples/edge.st").read_text())
    fixed = compile_st((ROOT / "evidence/edge/proposed.st").read_text())
    for seed in json.loads(read(trials, "environment.json"))["seeds"]:
        base = Case.from_dict(json.loads(read(trials, f"discovery/{seed}.json"))["reference"])
        for law in (0, 1):
            profile = replace(base, mismatch=law)
            plain = simulate(old, profile)
            require(inspect(plain)["passed"], "Nominal reference failed")
            first = {}
            for r in plain.rows:
                if r.x[13]:
                    first.setdefault(r.x[13], r.ms)
            require(list(first) == list(range(1, len(profile.lot) + 1)), "Receipt missing")
            for ticket, at in first.items():
                for offset in (-1, 0, 1):
                    pause = at + offset * profile.scan
                    case = replace(profile, faults=(Fault("pause", pause, 1),))
                    a, b = simulate(old, case), simulate(fixed, case)
                    left, right = inspect(a), inspect(b)
                    # An accounting correction must preserve every event, plant
                    # observation and output other than the ledger registers.
                    require(
                        bytes(a.events) == bytes(b.events)
                        and all(
                            x.record()[:29] == y.record()[:29] and x.y[8] == y.y[8]
                            for x, y in zip(a.rows, b.rows, strict=True)
                        ),
                        "Physical or command histories changed",
                    )
                    require(right["passed"], f"Failed repair {seed}, {law}, {ticket}, {pause}")
                    yield dict(
                        profile=seed,
                        alternate=law,
                        lot=case.lot,
                        ticket=ticket,
                        scan_ms=case.scan,
                        sample_scan_ms=at,
                        offset_scans=offset,
                        pause_ms=pause,
                        original_failures=codes(left),
                        original_good=a.rows[-1].y[5],
                        original_reject=a.rows[-1].y[6],
                        edited_failures=codes(right),
                        edited_good=b.rows[-1].y[5],
                        edited_reject=b.rows[-1].y[6],
                        home_ms=right["home_ms"],
                    )


if __name__ == "__main__":
    rows = list(run())
    out = ROOT / "out/receipt-edges.csv"
    out.parent.mkdir(exist_ok=True)
    with out.open("w", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=rows[0], lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    print(len(rows), "repaired jobs passed with unchanged motion")
    print(
        "Original failures by scan offset",
        dict(Counter(q["offset_scans"] for q in rows if q["original_failures"])),
    )
