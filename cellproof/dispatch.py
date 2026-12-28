"""Localize a pickup to the scan whose output was active at the robot.

The physical symptom alone can be misleading. This extension is separate
from the proposal grammar frozen for the original matched comparison.
"""

import re
from dataclasses import replace

from .cases import Case
from .repair import Edit
from .runtime import compile_st, simulate
from .screen import screen


def decision(trace, finding):
    """Use command arrival, not the nearest scan to the eventual symptom."""
    if not finding or finding.code not in ("coast", "uninspected"):
        return None
    event_code = 7 if finding.code == "coast" else 8
    issue = next((e for e in trace.events if e.code == event_code and e.ms == finding.ms), None)
    if not issue or issue.ms < trace.case.tx:
        return None
    r = trace.rows[(issue.ms - trace.case.tx) // trace.case.scan]
    if not (r.y[2] and r.y[4] == issue.id and r.x[12] == issue.id and r.x[0] and r.x[1] and r.age >= 0):
        return None
    sampled = r.ms - r.age
    seat = next(
        (e.ms for e in trace.events if e.code == 1 and e.id == issue.id and e.ms <= issue.ms), None
    )
    # At equality the sampler runs before the belt advances.
    if not (r.x[2] and not r.x[3] and seat is not None and seat >= sampled):
        return None
    return dict(
        ticket=issue.id,
        sample_ms=sampled,
        seat_ms=seat,
        scan_ms=r.ms,
        delivered_ms=r.ms + trace.case.tx,
        grip_ms=issue.ms,
        beam=r.x[2],
        seated=r.x[3],
        moving=r.x[4],
        inspected=r.x[5],
    )


def describe(d):
    return (
        f"The {d['sample_ms']} ms image showed the photoeye without confirmed seating for "
        f"ticket {d['ticket']}. The controller requested a grip at {d['scan_ms']} ms. "
        f"The carrier reached the stop at {d['seat_ms']} ms and the grip began at {d['grip_ms']} ms. "
        "Check the speculative photoeye branch before changing the brake timer."
    )


def location_edits(source, trace, finding):
    if not decision(trace, finding):
        return
    # Only offer deletion of a speculative first arm with a guarded fallback.
    pattern = (
        r"(?im)^([ \t]+)IF[ \t]+Beam[ \t]+AND[ \t]+NOT[ \t]+Seated[ \t]+THEN[ \t]*\n"
        r"((?:[ \t]+[A-Za-z_]\w*[ \t]*:=[^;\n]+;[ \t]*\n)+)\1ELSIF "
    )
    for match in re.finditer(pattern, source):
        if re.search(r"(?im)^\s*Pick\s*:=", match[2]):
            yield Edit(
                "Remove the unconfirmed photoeye pickup",
                source[: match.start()] + match[1] + "IF " + source[match.end() :],
            )


def propose_location(source, trace, finding, mini):
    trials = []
    other = replace(trace.case, lot="".join("R" if q == "G" else "G" for q in trace.case.lot))
    for edit in location_edits(source, trace, finding):
        try:
            program = compile_st(edit.source)
        except RuntimeError:
            trials.append([edit.operation, "compile error"])
            continue
        for case in (trace.case, mini, Case(), other, replace(trace.case, faults=())):
            failed = screen(simulate(program, case))
            if failed:
                trials.append([edit.operation, failed.code])
                break
        else:
            trials.append([edit.operation, "proposed"])
            return edit, trials
    return None, trials
