"""Independently recompile and qualify the complete source-to-source repair chain."""

import argparse
import difflib
import json
import secrets
from pathlib import Path

from cellproof.cases import ROOT, Case
from cellproof.runtime import compile_st, digest, save, simulate

from .audit import EXPECTED, inspect
from .challenges import paired
from .verify import original_tape, require


def difference(old, new):
    return "".join(
        difflib.unified_diff(
            old.splitlines(True), new.splitlines(True), "a/controller.st", "b/controller.st"
        )
    )


def check_job(folder, seed, controller):
    doc = json.loads((folder / "job.json").read_text())
    code = controller.read_text()
    require(
        code == (folder / "original.st").read_text() and digest(code) == doc["original"],
        "Wrong source project",
    )
    require(doc["status"] == "proposed" and doc["steps"], "No qualifying edit chain")
    development = [Case.from_dict(d) for d in doc["development"]]
    require(
        Case() in development and len(set(development)) == len(development),
        "Missing nominal job or repeated development case",
    )
    result = dict(requirements=EXPECTED, original=digest(code), seed=seed, chain=[], tests=[])
    extra = []
    current = code
    for i, record in enumerate(doc["steps"], 1):
        base = folder / f"step-{i:02d}"
        require(base.name == record["directory"], "Unexpected path")
        candidate = (base / "proposed.st").read_text()
        change = (base / "change.patch").read_text()
        require(change and change == difference(current, candidate), "Controller-only patch mismatch")
        require(
            digest(current) == record["before"] and digest(candidate) == record["after"], "Changed input"
        )
        old, new = compile_st(current), compile_st(candidate)
        case = Case.from_dict(record["case"])
        require(case in development, "Final suite must include the original failing job")
        mini = Case.load(base / "minimal.json")
        extra.append(mini)
        before = simulate(old, case)
        after = simulate(new, case)
        for run, name in [(before, "original"), (after, "repaired")]:
            archived = json.loads((base / (name + ".json")).read_text())
            require(archived == json.loads(json.dumps(run.export())), name + " replay drift")
        require(before.fingerprint() == record["trace"], "Wrong frozen trace")
        rows = [r.record() for r in before.rows]
        expected = [r[24:] for r in rows]
        require(original_tape(old, rows) == expected, "Original tape drift")
        replay = original_tape(new, rows)
        changed = sum(x != y for x, y in zip(replay, expected, strict=True))
        require(changed > 0, "No decision changed")
        step = dict(
            original=inspect(before),
            repaired=inspect(after),
            short_original=inspect(simulate(old, mini)),
            short_repaired=inspect(simulate(new, mini)),
            changed_scans=changed,
        )
        # If the sole functional error is accounting, a candidate must not
        # evade a count by changing any action or preventing a physical event.
        failures = set(step["original"]["failures"])
        if "A04" in failures and failures <= {"A04", "A05"}:
            require(
                bytes(before.events) == bytes(after.events)
                and replay == [r.y[:] for r in after.rows]
                and all(
                    a.record()[:29] == b.record()[:29] and a.y[8] == b.y[8]
                    for a, b in zip(before.rows, after.rows, strict=True)
                ),
                "Accounting repair altered motion or observations",
            )
        step["accepted"] = (
            not step["original"]["passed"]
            and not step["short_original"]["passed"]
            and (step["repaired"]["passed"] and step["short_repaired"]["passed"])
        )
        result["chain"].append(step)
        current = candidate
    require(
        (folder / "proposed.st").read_text() == current and digest(current) == doc["candidate"],
        "Changed output",
    )
    require(
        (folder / "combined.patch").read_text() == difference(code, current), "Combined patch mismatch"
    )
    final = compile_st(current)
    # Reconstruct the exact reported input set, then add checker-owned fresh cases.
    cases = [("development", c) for c in development]
    cases.extend(("minimal", c) for c in extra)
    cases.extend(paired(seed))
    for label, case in cases:
        result["tests"].append(
            dict(label=label, scenario=case.to_dict(), **inspect(simulate(final, case)))
        )
    result.update(
        candidate=digest(current),
        accepted=all(s["accepted"] for s in result["chain"])
        and all(t["passed"] for t in result["tests"]),
    )
    return result


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("controller", type=Path)
    p.add_argument("folder", type=Path)
    p.add_argument("--seed", type=int)
    p.add_argument("--out", type=Path)
    a = p.parse_args()
    seed = secrets.randbits(31) if a.seed is None else a.seed
    status = check_job(a.folder, seed, a.controller)
    save(a.out or ROOT / "out" / f"chain-{seed}.json", status)
    print(
        "Accepted" if status["accepted"] else "Rejected",
        len(status["chain"]),
        "steps,",
        len(status["tests"]),
        "jobs, seed",
        seed,
    )
    if not status["accepted"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
