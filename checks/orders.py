"""Replay the bounded order search with MATIEC and the independent requirements.

The search log is data. Compile only a trusted local file and reviewed map.
A log with no qualifying failure is inconclusive.
"""

import argparse
import json
from dataclasses import asdict, replace
from itertools import product
from pathlib import Path

from cellproof.adapter import compile_mapped
from cellproof.cases import Case, Fault
from cellproof.runtime import canonical, digest, simulate
from checks.audit import EXPECTED, contract, inspect
from checks.dropin import failure, read
from checks.verify import require


def windows(case, release, seen, kind):
    """One schedule per distinct width, in the documented order."""
    options = [
        ("pause", seen, [1, case.scan, 2 * case.scan + 1, 65]),
        ("link", release + 1, [1, case.bus + case.scan, 42 + case.bus + case.scan, 85]),
    ]
    for mode, at, widths in options:
        if kind not in (mode, "either"):
            continue
        for span in dict.fromkeys(widths):
            if at + span <= case.deadline // case.scan * case.scan:
                yield Fault(mode, at, span)


def reproduce(module, settings, kind):
    contract()
    require(kind in ("pause", "link", "either"), "Unsupported trigger")
    require(set(settings) == set(Case().to_dict()) - {"faults", "lot"}, "Unexpected line parameters")
    log = dict(
        format="cellproof.orders.v1",
        kind=kind,
        settings=settings,
        orders=[],
        healthy=0,
        disturbances=0,
        hit=None,
    )
    for size in range(2, 7):
        for grades in product("GR", repeat=size):
            lot = "".join(grades)
            case = Case(lot=lot, **settings)
            normal = simulate(module, case)
            passed = inspect(normal)["passed"]
            row = dict(lot=lot, healthy=passed, tests=[])
            log["orders"].append(row)
            if not passed:
                continue
            log["healthy"] += 1
            drops = [e.ms for e in normal.events if e.code == 4 and e.id == size]
            require(len(drops) == 1, "Expected exactly one final release")
            release = drops[0]
            seen = next(
                (
                    r.ms
                    for r in normal.rows
                    if r.ms - r.age > release and r.x[0] and r.x[1] and r.x[13] == size
                ),
                None,
            )
            require(seen is not None, "Missing first eligible final receipt")
            row.update(release=release, visible=seen)
            for fault in windows(case, release, seen, kind):
                trace = simulate(module, replace(case, faults=(fault,)))
                outcome = inspect(trace)
                log["disturbances"] += 1
                row["tests"].append(dict(**asdict(fault), passed=outcome["passed"]))
                if "A04" not in outcome["failures"]:
                    continue
                problem = failure(normal, trace)
                if problem and problem["ticket"] == size:
                    log["hit"] = dict(lot=lot, **problem)
                    return log
    return log


def verify(source, mapping, log, record=None):
    require(log["format"] == "cellproof.orders.v1", "Unsupported order search")
    settings = log["settings"]
    task = compile_mapped(source, mapping, settings["scan"])
    actual = reproduce(task, settings, log["kind"])
    require(canonical(actual) == canonical(log), "Different control, order, timing window or verdict")
    result = dict(
        source_sha256=digest(source),
        mapping_sha256=digest(canonical(mapping)),
        requirements=EXPECTED,
        log_sha256=digest(canonical(log)),
        orders=len(actual["orders"]),
        healthy=actual["healthy"],
        disturbances=actual["disturbances"],
        screen=actual["hit"],
    )
    if record is not None:
        hit = actual["hit"]
        require(
            hit and source == record["source"] and canonical(mapping) == canonical(record["mapping"]),
            "Record and search inputs differ",
        )
        case = Case(**settings, lot=hit["lot"])
        request = record["request"]
        require(
            request["kind"] == hit["kind"] and Case.from_dict(request["job"]) == case,
            "Record is for a different order or trigger",
        )
        reduced = Case.from_dict(record["job"])
        require(
            len(reduced.faults) == 1
            and reduced.faults[0].kind == hit["kind"]
            and replace(reduced, lot=case.lot, faults=()) == case,
            "Reduced line or trigger changed",
        )
        control = simulate(task, replace(reduced, faults=()))
        observed = simulate(task, reduced)
        require(
            canonical(observed.export()) == canonical(record["original"])
            and canonical(control.export()) == canonical(record["control"]),
            "Recorded controller or plant history changed",
        )
        signature = failure(control, observed)
        require(signature and signature == record["signature"], "Reduced witness differs")
        through = max(signature["ticket"], signature["credited"])
        require(case.lot[:through] == reduced.lot[:through], "Required grade prefix changed")
        result.update(reduced=signature, trace=observed.fingerprint())
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("log", type=Path)
    parser.add_argument("--original", type=Path, required=True)
    parser.add_argument("--map", type=Path, required=True)
    parser.add_argument("--record", type=Path)
    args = parser.parse_args()
    source = args.original.read_bytes().decode()
    results = verify(
        source,
        json.loads(args.map.read_bytes()),
        json.loads(args.log.read_bytes()),
        read(args.record) if args.record else None,
    )
    print(json.dumps(results, sort_keys=True, indent=2))


if __name__ == "__main__":
    main()
