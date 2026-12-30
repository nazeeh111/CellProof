"""Cross the discovered timing with all same-length grade sequences.

The native verifier constructs its own grade grid from the two cases.
The diagnosis condenses matching histories separately from repair acceptance.
"""

from dataclasses import replace
from itertools import combinations, product

from cellproof.runtime import Controller, simulate
from checks.audit import inspect
from checks.verify import require


def words(length):
    for row in product("GR", repeat=length):
        yield "".join(row)


def first_receipts(trace):
    """Compute eligible claims from the physical sequence, without reading credited IDs."""
    visible = 0
    for r in trace.rows:
        if r.x[0] and r.x[1] and r.x[13] > visible:
            visible = r.x[13]
            yield visible, r


def timeline(trace):
    return {
        "releases": [[e.id, e.ms] for e in trace.events if e.code == 4],
        "receipts": [[ticket, r.ms] for ticket, r in first_receipts(trace)],
        "home": inspect(trace)["home_ms"],
    }


def patterns(lot, rows):
    """Keep every shortest set of witness positions whose completions all fail alike."""
    mapping = {r["lot"]: r["outcome"] for r in rows}
    require(len(mapping) == len(rows) and set(mapping) == set(words(len(lot))), "Incomplete grade panel")
    require(mapping[lot] == "same", "Recorded grade sequence did not reproduce")
    passing = [s for s in sorted(mapping) if mapping[s] == "pass"]
    matches = sum(v == "same" for v in mapping.values())
    other = len(rows) - matches - len(passing)
    nearest = min(passing, key=lambda s: sum(x != y for x, y in zip(s, lot, strict=True)), default=None)
    for size in range(len(lot) + 1):
        supports = []
        for subset in combinations(range(len(lot)), size):
            if any(k != "same" and all(s[i] == lot[i] for i in subset) for s, k in mapping.items()):
                continue
            supports.append("".join(c if j in subset else "*" for j, c in enumerate(lot)))
        if supports:
            return dict(
                matches=matches,
                passing=len(passing),
                other=other,
                supports=sorted(supports),
                minimum=size,
                exact=other == 0 and matches == 2 ** (len(lot) - size),
                nearest=nearest,
            )
    raise ValueError("Missing grade pattern")


def context(module, case, control, incident, sig, failure):
    reference, exposure = timeline(control), timeline(incident)
    rows = []
    for lot in words(len(case.lot)):
        alternate = replace(case, lot=lot)
        healthy = simulate(module, replace(alternate, faults=()))
        run = simulate(module, alternate)
        outcome = "other"
        if not inspect(healthy)["passed"]:
            outcome = "control"
        else:
            passed = inspect(run)["passed"]
            hit = None if passed else failure(healthy, run)
            if passed or hit:
                if reference != timeline(healthy) or exposure != timeline(run):
                    outcome = "shifted"
                elif passed:
                    outcome = "pass"
                elif hit == sig:
                    outcome = "same"
        credited = next((r.y[7] for ticket, r in first_receipts(run) if ticket == sig["ticket"]), None)
        rows.append(dict(lot=lot, outcome=outcome, credited=credited))
    return dict(
        job=case.to_dict(),
        signature=sig,
        baseline=reference,
        exposure=exposure,
        rows=rows,
        **patterns(case.lot, rows),
    )


def verification(original, changed, reduced, initial):
    """Require audit, motion preservation and replay of that order's unedited input tape."""
    rows = []
    seen = set()
    for template in (reduced, initial):
        for lot in words(len(template.lot)):
            for faults in ((), template.faults):
                case = replace(template, lot=lot, faults=faults)
                if case in seen:
                    continue
                seen.add(case)
                a, b = simulate(original, case), simulate(changed, case)
                verdict = inspect(b)
                with Controller(changed) as task:
                    same = bytes(a.events) == bytes(b.events) and all(
                        old.record()[:29] == new.record()[:29]
                        and old.y[8] == new.y[8]
                        and task.scan(old.x[:]) == new.y[:]
                        for old, new in zip(a.rows, b.rows, strict=True)
                    )
                rows.append(
                    dict(
                        job=case.to_dict(),
                        motion=same,
                        passed=bool(same and verdict["passed"]),
                        rules=",".join(sorted(verdict["failures"]))
                        if same
                        else "Changed motion or inputs",
                        home_ms=verdict["home_ms"],
                        limit_ms=verdict["limit_ms"],
                    )
                )
    return dict(
        tests=rows,
        passed=sum(t["passed"] for t in rows),
        total=len(rows),
        first=next((t for t in rows if not t["passed"]), None),
    )
