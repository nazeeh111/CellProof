"""Check receipt continuity in a supplied case after the benchmark screen is silent.

An ID must never go backwards within a job. The additional rollback check
reads only the PLC interface. The original screen retains its physical inputs.
"""

from dataclasses import replace

from .cases import Case
from .repair import edits, reductions
from .runtime import compile_st, simulate
from .screen import Finding, screen


def rollback(trace):
    previous = 0
    for r in trace.rows:
        if r.y[7] < previous:
            return Finding(
                "rollback",
                r.ms,
                f"Booked fell from {previous} to {r.y[7]} while the receipt was {r.x[13]}. "
                f"The permit was {r.x[0]} and the busy input was {r.x[10]}. "
                "Check the assignment that resets the booked ID.",
            )
        previous = r.y[7]
    return None


def probe(trace):
    return screen(trace) or rollback(trace)


def investigate(source, module, trace, finding):
    """Keep the silent-screen signature during reduction and test the existing edits."""
    case = small = trace.case
    tried = {}
    for stride in (512, 256, 128, 64, 32, 16, 8, 4, 2, 1):
        while True:
            for neighbor in reductions(small, stride):
                if neighbor not in tried:
                    tried[neighbor] = probe(simulate(module, neighbor))
                hit = tried[neighbor]
                if hit and hit.code == finding.code:
                    small = neighbor
                    break
            else:
                break

    swapped = replace(case, lot=case.lot.translate(str.maketrans("GR", "RG")))
    controls = [(f"remove {f.kind} at {f.at} ms", case.without(i)) for i, f in enumerate(case.faults)]
    controls.extend(
        [
            ("remove propagation delay", replace(case, rx=0, tx=0)),
            ("exchange good and reject grades", swapped),
        ]
    )
    hypotheses = []
    for label, changed in controls:
        hit = probe(simulate(module, changed))
        hypotheses.append(
            dict(
                intervention=label,
                case=changed.to_dict(),
                same_signature=bool(hit and hit.code == finding.code),
                result=hit.to_dict() if hit else None,
            )
        )

    # Reuse the tally edit family for the ID discrepancy. Test candidates with
    # the augmented probe, since a screen-only check would accept the original.
    trials = []
    for edit in edits(source, replace(finding, code="tally"), trace):
        candidate = compile_st(edit.source)
        for test in dict.fromkeys([case, small, Case(), swapped]):
            problem = probe(simulate(candidate, test))
            if problem:
                trials.append([edit.operation, problem.code])
                break
        else:
            trials.append([edit.operation, "proposed"])
            return small, len(tried), edit, trials, hypotheses
    raise ValueError("No passing receipt edit in the available grammar")
