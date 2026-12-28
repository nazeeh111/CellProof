"""Contrast sensor-origin and brake-origin coasting picks in the compiled cell."""

import json
from dataclasses import replace

from cellproof.cases import ROOT, Case, Fault
from cellproof.dispatch import decision, propose_location
from cellproof.library import example
from cellproof.repair import minimize, propose
from cellproof.runtime import compile_st, digest, save, simulate
from cellproof.screen import screen

from .audit import inspect
from .verify import require


def check():
    index = json.loads((ROOT / "results/pulses/photoeye.json").read_text())
    subject = example("beam")
    raw = subject.source.read_text()
    old = compile_st(raw)
    comparisons = []
    # The old grammar and the extension receive the same single failing run.
    for group in index["classes"]:
        if group["original"]["signature"] != "coast":
            continue
        t, w = group["representative"]
        case = replace(Case.from_dict(index["base"]), faults=(Fault("glint", t, w),))
        run = simulate(old, case)
        hit = screen(run)
        require(
            hit and hit.code == "coast" and run.fingerprint() == group["original"]["hash"], "Wrong class"
        )
        mini, _ = minimize(old, case, hit.code)
        original, _ = propose(raw, case, run)
        link = decision(run, hit)
        require(
            link and link["sample_ms"] < link["scan_ms"] <= link["grip_ms"], "Missing command provenance"
        )
        row = next(r for r in run.rows if r.ms == link["scan_ms"])
        require(
            row.age == row.ms - link["sample_ms"]
            and row.x[2]
            and not row.x[3]
            and row.y[2]
            and row.y[4] == link["ticket"]
            and row.ms + case.tx <= hit.ms < row.ms + case.tx + case.scan,
            "Command was not active",
        )
        require(t <= link["sample_ms"] < t + w, "Eye was not active at sample")
        # Removing the optical interval and replacing just the picking branch
        # are two distinct interventions. Both must resolve this case.
        require(inspect(simulate(old, case.without(0)))["passed"], "Independent failure")
        result, _ = propose_location(raw, run, hit, mini)
        require(original is None and result is not None, "Different proposal behavior")
        fixed = compile_st(result.source)
        require(
            result.source == subject.proposed.read_text()
            and inspect(simulate(fixed, case))["passed"]
            and inspect(simulate(fixed, mini))["passed"]
            and not inspect(simulate(old, mini))["passed"],
            "Different repair",
        )
        comparisons.append(
            dict(
                start=t,
                width=w,
                cases=group["size"],
                evidence=link,
                reduced=mini.to_dict(),
                frozen_grammar="abstained",
                new_source=digest(result.source),
            )
        )
    # A real brake override has the same first symptom but a seated input.
    control = example("brake")
    scenario = Case.from_dict(control.record()["case"])
    original = control.source.read_text()
    tr = simulate(compile_st(original), scenario)
    reason = screen(tr)
    require(
        reason and reason.code == "coast" and decision(tr, reason) is None,
        "A brake timeout was attributed to the eye",
    )
    timer, _ = propose(original, scenario, tr)
    require(timer and timer.source == control.proposed.read_text(), "Brake control lost")
    require(
        len(comparisons) == 6 and sum(t["cases"] for t in comparisons) == 526, "Missing pulse classes"
    )
    return dict(
        optical=comparisons,
        brake_control=dict(
            code=reason.code, operation=timer.operation, flagged_unseated=False, trace=tr.fingerprint()
        ),
    )


if __name__ == "__main__":
    result = check()
    save(ROOT / "out/dispatch.json", result)
    print("All six optical groups resolved. Distinct brake intervention preserved.")
