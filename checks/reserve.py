"""Additional native tests, independent of the browser and its edit selection.

Schedules come from the original, never from feedback on the proposed source.
This code requires trusted ST passed explicitly by an engineer or the
repository's pinned examples. It does not use an adapter from a regression.
"""

import gzip
from dataclasses import replace
from itertools import product

from cellproof.adapter import compile_mapped
from cellproof.cases import Case, Fault
from cellproof.runtime import Controller, canonical, digest, simulate
from checks.audit import EXPECTED, inspect
from checks.challenges import paired
from checks.cross_line import profiles
from checks.receipts import reconcile
from checks.verify import require
from models.line import simulate_line


def jobs(seed):
    for label, case in paired(seed, 4):
        yield "reserved", label, case, None
    index = 0
    for n in range(1, 7):
        for letters in product("GR", repeat=n):
            lot = "".join(letters)
            for law in (0, 1):
                kind = ("pause", "link")[(index + law) % 2]
                yield "orders", lot + "/" + str(law), Case(lot=lot, mismatch=law), kind
            index += 1
    for i, (profile, job) in enumerate(profiles()):
        for j, letters in enumerate(product("GR", repeat=3)):
            lot = "".join(letters)
            kind = ("pause", "link")[(i + j) % 2]
            yield "independent", profile + "/" + lot, replace(job, lot=lot), kind


def plan(control, kind):
    """A last-receipt challenge 3 scans wide, or an expired input image."""
    t = len(control.case.lot)
    event = next((e for e in control.events if e.code == 4 and e.id == t), None)
    observed = next((r for r in control.rows if r.x[0] and r.x[1] and r.x[13] == t), None)
    if event is None or observed is None:
        return None
    f = (
        Fault("link", event.ms + 1, 90)
        if kind == "link"
        else Fault("pause", observed.ms, 2 * control.case.scan + 1)
    )
    if f.at + f.span > control.case.deadline:
        return None
    return replace(control.case, faults=(*control.case.faults, f))


def execute(text, mapping, job, external):
    task = compile_mapped(text, mapping, job.scan)
    if not external:
        return simulate(task, job)
    with Controller(task) as plc:
        return simulate_line(job, plc.scan)


def summary(trace):
    review = inspect(trace)
    r = trace.rows[-1]
    ledger = reconcile(trace)
    return dict(
        passed=review["passed"] and not ledger["first_mismatch"] and not ledger["misrouted"],
        first=ledger["first_mismatch"],
        rules=sorted(review["failures"]),
        time=review["home_ms"],
        limit=review["limit_ms"],
        final=r.y[5:8],
        trays=[r.good, r.scrap],
        scans=len(trace.rows),
        rows_sha256=digest(bytes(trace.rows)),
        events_sha256=digest(bytes(trace.events)),
    )


def compare(original, fixed, mapping, seed):
    for group, label, base, kind in jobs(seed):
        other = group == "independent"
        ref = None
        case = base
        if kind:
            ref = execute(original, mapping, base, other)
            case = plan(ref, kind)
        row = dict(panel=group, label=label, disturbance=kind, case=case.to_dict() if case else None)
        if ref:
            row.update(control=summary(ref), base=base.to_dict())
        if case is None:
            yield dict(row, passed=False, reason="Missing trigger")
            continue
        before = execute(original, mapping, case, other)
        after = execute(fixed, mapping, case, other)
        old = summary(before)
        new = summary(after)
        intact = bytes(before.events) == bytes(after.events) and all(
            a.record()[:29] == b.record()[:29] and a.y[8] == b.y[8]
            for a, b in zip(before.rows, after.rows, strict=True)
        )
        # Also compare the edited outputs with an open-loop replay of every
        # original input. Never give it credit for steering out of the test.
        with Controller(compile_mapped(fixed, mapping, case.scan)) as plc:
            tape = all(plc.scan(a.x[:]) == b.y[:] for a, b in zip(before.rows, after.rows, strict=True))
        yield dict(
            row,
            original=old,
            edited=new,
            unchanged_motion=intact,
            tape=tape,
            passed=bool((not ref or row["control"]["passed"]) and new["passed"] and intact and tape),
        )


def rollup(rows):
    def count(fn):
        return sum(bool(fn(r)) for r in rows)

    return dict(
        total=len(rows),
        passed=count(lambda r: r["passed"]),
        controls_failed=count(lambda r: not r.get("control", {}).get("passed", True)),
        unavailable=count(lambda r: r["case"] is None),
        original_failed=count(lambda r: "original" in r and not r["original"]["passed"]),
        original_hidden=count(
            lambda r: (
                "original" in r
                and "credit" in r["original"]["first"]
                and r["original"]["final"][:2] == r["original"]["trays"]
            )
        ),
        edits_failed=count(lambda r: "edited" in r and not r["edited"]["passed"]),
        unchanged_motion=count(lambda r: r.get("unchanged_motion")),
        identical_tape=count(lambda r: r.get("tape")),
        edited_scans=sum(r["edited"]["scans"] for r in rows if "edited" in r),
    )


def evaluate(original, fixed, mapping, seed, out):
    rows = list(compare(original, fixed, mapping, seed))
    records = ("".join(canonical(r) + "\n" for r in rows)).encode()
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_bytes(gzip.compress(records, mtime=0))
    by = {}
    for k, size in {"reserved": 76, "orders": 252, "independent": 24}.items():
        section = [r for r in rows if r["panel"] == k]
        require(len(section) == size == len({r["label"] for r in section}), "Incomplete panel")
        by[k] = rollup(section)
    return dict(
        seed=seed,
        requirements=EXPECTED,
        raw=digest(records),
        panels=by,
        original=digest(original),
        candidate=digest(fixed),
        mapping=digest(canonical(mapping)),
        **rollup(rows),
    )


def all_orders(original, fixed, mapping):
    """Default post-study check for every lot (252 each clean and disturbed)."""
    rows = []
    for group, label, c, kind in jobs(0):
        if group != "orders":
            continue
        ref = execute(original, mapping, c, False)
        challenge = plan(ref, kind)
        for job in [c, challenge]:
            if job is None:
                rows.append(dict(label=label, job=None, passed=False, rules="Missing original trigger"))
            else:
                audit = inspect(execute(fixed, mapping, job, False))
                rows.append(
                    dict(
                        label=label,
                        job=job.to_dict(),
                        passed=audit["passed"],
                        rules=",".join(sorted(audit["failures"])),
                        home_ms=audit["home_ms"],
                        limit_ms=audit["limit_ms"],
                    )
                )
    require(len(rows) == 504, "Incomplete order sweep")
    return dict(
        tests=rows,
        total=len(rows),
        passed=sum(row["passed"] for row in rows),
        first=next((row for row in rows if not row["passed"]), None),
    )
