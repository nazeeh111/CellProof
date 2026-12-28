"""Localize policy errors and search small, reviewable ST edits.

Only the source under diagnosis, the discovery trace and development inputs
are visible to this module. No golden controller or acceptance-suite import.
"""

import difflib
import re
from dataclasses import dataclass, replace

from .cases import Case
from .runtime import compile_st, simulate
from .screen import screen


@dataclass(frozen=True)
class Edit:
    operation: str
    source: str


def edits(source, finding, witness):
    """Finite grammar over guards, assignments and IF arms in a cyclic FB.

    Ordering is data-dependent. Edits to the plant and evaluator do not
    exist in this language. Each emitted source must still compile and run.
    """
    code = finding.code
    if code in ("overcount", "tally"):
        # Find unconditional clears of an acknowledged sequence register.
        for match in re.finditer(r"(?m)^IF ([^\n]+) THEN\n +Booked := 0;\nEND_IF;\n\n", source):
            yield Edit(
                "Retain the receipt cursor across a pause",
                source[: match.start()] + source[match.end() :],
            )
        if "Receipt > Booked" in source:
            yield Edit(
                "Accept only consecutive receipts",
                source.replace("Receipt > Booked", "Receipt = Booked + 1"),
            )
    if code == "empty":
        # Delete a speculative first arm, promoting the guarded fallback.
        for m in re.finditer(r"(?m)^( +)IF ([^\n]+) THEN\n((?: +\w+ := [^\n]+;\n)+)\1ELSIF ", source):
            if "Pick :=" in m[3]:
                yield Edit(
                    "Require the normal location and inspection path",
                    source[: m.start()] + m[1] + "IF " + source[m.end() :],
                )
    if code in ("coast", "uninspected", "route"):
        for m in re.finditer(r"(?m)^ +([A-Za-z]+) := (.+?) OR \(\w+ >= \d+\);", source):
            rhs = m[2]
            if rhs == "ImageOK" and code == "coast":
                continue
            if rhs == "NOT Moving" and code != "coast":
                continue
            yield Edit(
                "Remove a timer override of " + m[1], source[: m.end(2)] + ";" + source[m.end() :]
            )
    if code == "stall":
        busy = bool(witness.rows[-1].x[10])
        releases = list(
            re.finditer(r"(?m)^ +ELSIF (\w+OK) AND ([^\n]+) THEN\n +([A-Za-z]+) := FALSE;", source)
        )
        releases.sort(key=lambda m: (m[1] == "ArmOK") != busy)
        for m in releases:
            yield Edit("Release " + m[3] + " on " + m[1], source[: m.end(1)] + source[m.end(2) :])
    if code == "inhibit":
        for m in re.finditer(r"\((FrameOK) OR [^)]+\)", source):
            yield Edit(
                "Require a fresh frame for all active outputs",
                source[: m.start()] + m[1] + source[m.end() :],
            )


def propose(source, case, witness=None, *, work=None):
    witness = witness or simulate(compile_st(source), case)
    failure = screen(witness)
    if not failure:
        raise ValueError("No operational failure in the supplied scenario")
    trials = []
    for edit in edits(source, failure, witness):
        module = compile_st(edit.source)
        tests = [case, Case(), replace(case, lot="RGR" if len(case.lot) <= 3 else "RGRGRG")]
        for test in tests:
            if work is not None:
                work.append(test.deadline)
            result = screen(simulate(module, test))
            if result:
                trials.append([edit.operation, result.code])
                break
        else:
            trials.append([edit.operation, "proposed"])
            return edit, trials
    return None, trials


def patch(original, modified, relative):
    return "".join(
        difflib.unified_diff(
            original.splitlines(True),
            modified.splitlines(True),
            fromfile="a/" + relative,
            tofile="b/" + relative,
        )
    )


def reductions(case, stride=1):
    """Elementary neighbors for the declared one-minimality criterion."""
    for i, fault in enumerate(case.faults):
        yield case.without(i)
        if fault.span > stride:
            for shift in (stride, 0):
                smaller = replace(fault, at=fault.at + shift, span=fault.span - stride)
                yield replace(case, faults=case.faults[:i] + (smaller,) + case.faults[i + 1 :])
    if len(case.lot) > 1:
        try:
            yield replace(case, lot=case.lot[:-1])
        except ValueError:
            pass


def minimize(module, case, signature, *, work=None):
    """Event deletion, interval trimming, lot-prefix shrinking, fixed point.

    Geometric jumps save simulations. The last complete pass is at one ms.
    No monotonicity assumption is needed to certify the local minimum.
    """
    seen = set()
    calls = 0
    for stride in (512, 256, 128, 64, 32, 16, 8, 4, 2, 1):
        while True:
            for candidate in reductions(case, stride):
                if candidate in seen:
                    continue
                seen.add(candidate)
                calls += 1
                if work is not None:
                    work.append(candidate.deadline)
                found = screen(simulate(module, candidate))
                if found and found.code == signature:
                    case = candidate
                    break
            else:
                break
    return case, calls


def alternatives(module, case, trace):
    """Intervene on one proposed cause at a time, retaining the observed clock."""
    finding = screen(trace)
    probes = [("remove " + f.kind, case.without(i)) for i, f in enumerate(case.faults)]
    probes.extend(
        [
            ("shorter scan", replace(case, scan=4 if case.scan > 4 else 20)),
            ("no propagation delay", replace(case, rx=0, tx=0)),
            ("change belt speed", replace(case, speed=800 if case.speed != 800 else 1200)),
            ("change robot cycle", replace(case, cycle=490 if case.cycle != 490 else 320)),
            ("change inspection dwell", replace(case, dwell=65 if case.dwell != 65 else 20)),
        ]
    )
    results = []
    for label, changed in probes:
        f = screen(simulate(module, changed))
        results.append(
            dict(
                intervention=label,
                case=changed.to_dict(),
                same_signature=bool(f and f.code == finding.code),
                result=f.to_dict() if f else None,
            )
        )
    return results


def explanation(trace, f):
    r = trace.rows[min(f.ms // trace.case.scan, len(trace.rows) - 1)]
    if f.code == "overcount":
        prior = next(
            (z for z in reversed(trace.rows[: f.ms // trace.case.scan]) if not z.x[0] and z.x[10]), None
        )
        if prior is not None:
            return (
                f"The busy pause at {prior.ms} ms cleared the booked ID to {prior.y[7]}. "
                f"At {r.ms} ms the PLC credited receipt {r.x[13]} again. "
                f"The plant had made {r.deposited} deposits. No second deposit explains that increment."
            )
    if f.code == "stall":
        return (
            "The gripper is still busy after arm readiness returned. The hold cannot clear while busy."
            if r.x[10] and r.x[9]
            else "The drive is available after the obstruction, but the release guard still inhibits the outstanding piece."
        )
    if f.code == "inhibit":
        return f"The sample is {r.age} ms old. Motion still authorizes outputs after the freshness bit went low."
    if f.code == "coast":
        e = next(e for e in trace.events if e.code == 7)
        return f"The grip began with rollers at {e.value} mm/s. A scan timeout substituted for a measured stop."
    if f.code == "uninspected":
        return "The timer allowed a transfer without a camera verdict. A missing reject bit is not a good inspection."
    if f.code == "empty":
        e = next(e for e in trace.events if e.code == 6)
        return f"The photoeye triggered a grip at {e.value / 1000:g} mm, before the 240 mm nest confirmed seating."
    return f.detail
