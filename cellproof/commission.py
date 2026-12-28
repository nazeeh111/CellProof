"""Screen a trusted local SortCell block without loading a known-good program.

The editor receives only development observations. Final qualification runs as
a separate command, which can use a new random seed after the edits are frozen.
"""

import argparse
import re
from dataclasses import replace
from pathlib import Path

from .cases import ROOT, Case, Fault
from .diagnose import discovery_cases
from .dispatch import decision, describe, location_edits
from .repair import Edit, alternatives, edits, explanation, minimize, patch
from .runtime import compile_st, digest, save, simulate
from .screen import screen


def development():
    yield Case()
    yield Case(lot="RGR")
    yield from discovery_cases()
    # Shift phase across an intervening nominal visit so latches can clear.
    for scan in (7, 15):
        for kind, at in (
            ("glint", 91),
            ("brake", 208),
            ("jam", 143),
            ("arm", 430),
            ("camera", 203),
            ("link", 80),
            ("pause", 1145),
        ):
            yield Case((Fault(kind, at, 205),), scan=scan, offset=3, rx=8, tx=5, lot="RGR")


def transition_cases(nominal):
    """Pause on and one scan to either side of every nominal input change."""
    base = nominal.case
    if base.faults:
        raise ValueError("Transition probing starts with an undisturbed run")
    starts = set()
    for last, row in zip(nominal.rows, nominal.rows[1:]):
        if last.x[:] != row.x[:]:
            starts.update((row.ms - base.scan, row.ms, row.ms + base.scan))
    for t in sorted(starts):
        if 0 <= t <= base.deadline - base.scan:
            yield replace(base, faults=(Fault("pause", t, base.scan),))


def unbooked_transition(trace):
    """Find a receipt first visible during inhibition and missed on resumption."""
    previous = 0
    pending = None
    for row in trace.rows:
        receipt = row.x[13]
        if not (row.x[0] and row.x[1]):
            if receipt > previous:
                pending = row
        elif pending is not None:
            if receipt == pending.x[13] and row.y[7] < receipt:
                return pending, row
            pending = None
        previous = receipt
    return None


def suggestions(code, err, trace):
    # Explicit interface constraints also cover out-of-corpus assignments.
    if err.code == "route":
        for match in re.finditer(r"(?m)^ +Divert := ([^\n;]+);", code):
            if (
                match[1] not in ("FALSE", "ImageReject")
                or "Ticket := PartID" in code[max(0, match.start() - 40) : match.start()]
            ):
                if match[1] != "ImageReject":
                    yield Edit(
                        "Route by the latched verdict",
                        code[: match.start(1)] + "ImageReject" + code[match.end(1) :],
                    )
    if err.code in ("tally", "overcount"):
        if err.code == "tally" and unbooked_transition(trace):
            # Only consider standalone, unindented copies of the receipt input.
            for m in re.finditer(r"(?im)^([a-z_]\w*)\s*:= *Receipt *;[ \t]*$", code):
                guarded = "IF Permit AND FrameOK THEN\n    " + m[0] + "\nEND_IF;"
                yield Edit(
                    "Advance " + m[1] + " only on a permitted fresh scan",
                    code[: m.start()] + guarded + code[m.end() :],
                )
        for match in re.finditer(r"(?m)^ +(Good|Scrap) := \1 \+ (\d+);", code):
            if match[2] != "1":
                yield Edit(
                    "Increment " + match[1] + " once per receipt",
                    code[: match.start(2)] + "1" + code[match.end(2) :],
                )
    yield from location_edits(code, trace, err)
    yield from edits(code, err, trace)


def choose(code, err, witness, protected, mini):
    attempted = []
    for candidate in suggestions(code, err, witness):
        if candidate.source == code:
            continue
        result = dict(operation=candidate.operation, sha256=digest(candidate.source))
        attempted.append(result)
        try:
            module = compile_st(candidate.source)
        except RuntimeError:
            result["status"] = "compile error"
            continue
        for test in dict.fromkeys([witness.case, mini, *protected]):
            after = screen(simulate(module, test))
            if after:
                result.update(status="failed", finding=after.to_dict(), case=test.to_dict())
                break
        else:
            result["status"] = "selected"
            return candidate, attempted
    return None, attempted


def commission(code, folder, extra=(), limit=8, *, transitions=False):
    """Greedy repair with regression replay, abstention and immutable input."""
    if not 1 <= limit <= 32:
        raise ValueError("Expected a bound from 1 to 32 edits")
    folder = Path(folder)
    if folder.exists() and any(folder.iterdir()):
        raise ValueError("Output must be new or empty. Previous jobs are never overwritten.")
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "original.st").write_text(code)
    probes = list(transition_cases(simulate(compile_st(code), Case()))) if transitions else []
    tests = list(dict.fromkeys([*development(), *extra, *probes]))
    current = code
    seen = {digest(code)}
    log = dict(
        original=digest(code), development=[c.to_dict() for c in tests], steps=[], status="screening"
    )
    if transitions:
        log["transition_probes"] = len(probes)
    protected = []
    save(folder / "job.json", log)
    for step in range(limit + 1):
        module = compile_st(current)
        problem = None
        for c in tests:
            trace = simulate(module, c)
            err = screen(trace)
            if err:
                problem = err
                break
            if c not in protected:
                protected.append(c)
        if not problem:
            log["status"] = "proposed" if log["steps"] else "no discovery"
            break
        if step == limit:
            log["status"] = "edit limit"
            log["remaining"] = problem.to_dict()
            break
        small, calls = minimize(module, c, problem.code)
        incident = folder / f"step-{step + 1:02d}"
        incident.mkdir()
        save(incident / "minimal.json", small.to_dict())
        save(incident / "original.json", trace.export(), compact=True)
        candidate, attempted = choose(current, problem, trace, protected, small)
        dispatch = decision(trace, problem)
        cause = describe(dispatch) if dispatch else explanation(trace, problem)
        if problem.code == "route":
            cause = "The gripper received the wrong destination for an inspected ticket. Test the verdict-to-bin mapping."
        if problem.code == "tally" and (transition := unbooked_transition(trace)):
            first, resumed = transition
            cause = (
                f"Receipt {first.x[13]} appeared at {first.ms} ms during inhibition. "
                f"At {resumed.ms} ms it was still visible but the controller had only "
                f"credited through ID {resumed.y[7]}. Check whether the edge detector "
                "advanced before accounting could resume."
            )
        stage = dict(
            directory=incident.name,
            case=c.to_dict(),
            finding=problem.to_dict(),
            explanation=cause,
            before=digest(current),
            trace=trace.fingerprint(),
            attempts=attempted,
            reduction_calls=calls,
        )
        save(incident / "interventions.json", alternatives(module, c, trace))
        log["steps"].append(stage)
        if not candidate or digest(candidate.source) in seen:
            log["status"] = "unresolved"
            break
        stage.update(edit=candidate.operation, after=digest(candidate.source))
        diff = patch(current, candidate.source, "controller.st")
        (incident / "change.patch").write_text(diff)
        (incident / "proposed.st").write_text(candidate.source)
        corrected = simulate(compile_st(candidate.source), c)
        save(incident / "repaired.json", corrected.export(), compact=True)
        seen.add(stage["after"])
        protected.extend([small, c])
        current = candidate.source
        save(folder / "job.json", log)
    log["candidate"] = digest(current)
    if log["status"] == "proposed":
        (folder / "proposed.st").write_text(current)
        (folder / "combined.patch").write_text(patch(code, current, "controller.st"))
    save(folder / "job.json", log)
    return log


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("controller", type=Path)
    parser.add_argument("--out", type=Path)
    parser.add_argument("--case", action="append", default=[], type=Path)
    parser.add_argument(
        "--transitions", action="store_true", help="Probe pauses around observed input changes"
    )
    parser.add_argument("--limit", type=int, default=8)
    args = parser.parse_args()
    code = args.controller.read_text()
    target = args.out or ROOT / "out" / ("job-" + digest(code)[:12])
    log = commission(
        code, target, [Case.load(c) for c in args.case], args.limit, transitions=args.transitions
    )
    for row in log["steps"]:
        print(row["directory"], row["finding"]["code"], row.get("edit", "No passing edit"))
    print(log["status"], target)
    if log["status"] not in ("proposed", "no discovery"):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
