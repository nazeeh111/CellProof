"""Find a one-sample misroute and produce a reviewable, non-deploying ST edit."""

import argparse
from dataclasses import replace
from pathlib import Path

from cellproof.cases import ROOT, Case, Fault
from cellproof.inspection import (
    DESIGNS,
    RULES,
    first_verdict,
    guard,
    intervals,
    observe,
    observed_block,
    patch,
    run,
    source,
)
from cellproof.runtime import compile_st, digest, save, simulate


def discover(design, case):
    """Search distinct reported inspection samples without seeing future target runs."""
    base = simulate(compile_st(source(design)), case)
    if any(e.code == 9 for e in base.events):
        raise ValueError("The starting work order already misroutes")
    tried = set()
    for r in base.rows:
        at = r.ms - r.age
        if r.age < 0 or not r.x[5] or at in tried or at >= case.deadline:
            continue
        tried.add(at)
        bad = observe(design, case, at, 1, "immediate")
        if any(e.code == 9 for e in bad.events):
            return at, len(tried), bad
    raise ValueError("No single-sample misroute found")


def tape(trace):
    compressed = []
    for r in trace.rows:
        if not compressed or compressed[-1][1:] != r.y[:]:
            compressed.append([r.ms, *r.y])
    return compressed


def observation(tr):
    return digest(b"".join(bytes(r.x) + bytes(r.y) for r in tr.rows))


def incident(design, out):
    case = Case(scan=5, bus=20, rx=0, tx=1, lot="R")
    at, tried, bad = discover(design, case)
    wait = intervals(case.scan)
    folder = out / design
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "controller.patch").write_text(patch(design, wait))
    (folder / "proposed.st").write_text(guard(design, wait))
    witness = dict(design=design, case=case.to_dict(), sample_start=at, width=1)
    save(folder / "minimal.json", witness)
    results = {}

    def record(label, job, start, width, elapsed, tr):
        results[label] = dict(
            case=job.to_dict(),
            start=start,
            width=width,
            wait=elapsed,
            program=digest(guard(design, elapsed)),
            commands=tape(tr),
            trace=tr.fingerprint(),
            observation=observation(tr),
        )

    for name in RULES:
        elapsed = intervals(case.scan, name)
        for pattern, job, start, width in (
            ("clean", case, at, 0),
            ("other", replace(case, lot="G"), at, 0),
            ("pulse", case, at, 1),
            ("persistent", case, 0, case.deadline),
        ):
            tr = observe(design, job, start, width, name)
            record(name + "-" + pattern, job, start, width, elapsed, tr)
            filename = {
                ("immediate", "pulse"): "original",
                ("immediate", "other"): "healthy",
                ("timed", "pulse"): "repaired",
            }.get((name, pattern))
            if filename:
                save(folder / (filename + ".json"), tr.export(), compact=True)
    boundary = Case(scan=7, bus=7, tx=0, rx=0, lot="R")
    stamp, _ = first_verdict(simulate(compile_st(source(design)), boundary))
    dropped = replace(boundary, faults=(Fault("link", stamp + 8, 61),))
    for n in (7, 8):
        for label, width in (("control", 0), ("burst", 8)):
            record(
                f"edge-{n}-{label}",
                dropped,
                stamp,
                width,
                n,
                run(observed_block(guard(design, n)), dropped, stamp, width),
            )
    misroute = next(e for e in bad.events if e.code == 9)
    decision = next(r for r in bad.rows if r.y[2])
    save(folder / "trials.json", results)
    save(
        folder / "diagnosis.json",
        dict(
            witness=witness,
            probes=tried,
            source=digest(source(design)),
            sample_ms=at,
            requested_ms=decision.ms,
            deposit_ms=misroute.ms,
            decision="Require matching eligible reports for the same ticket at least 50 ms apart.",
            evidence=[
                "Removing the verdict error restores the correct tray.",
                "A healthy good piece has the same full controller input and output history.",
                "A second scan can consume the very same camera sample.",
                "Under the bounded transient, delaying pickup exposes the corrected verdict.",
                "A persistent false verdict is indistinguishable here. No repair is accepted for it.",
            ],
        ),
    )
    print(
        design,
        "first bad sample",
        at,
        "ms, requested",
        decision.ms,
        "ms, wrong tray",
        misroute.ms,
        "ms",
        flush=True,
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=ROOT / "out/inspection/demo")
    args = parser.parse_args()
    for name in DESIGNS:
        incident(name, args.out)
