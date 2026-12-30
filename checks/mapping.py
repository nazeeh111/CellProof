"""Independently exercise a proposed signal map on trusted ST with MATIEC.

Test the immediate response model over every logical input and ticket pair.
This optional model is narrower than the ordinary simulator requirements.
No control decision is made here. Only compile files you trust.
"""

import argparse
import itertools
import json
import subprocess
from hashlib import sha256
from pathlib import Path

from cellproof.adapter import compile_mapped, declarations
from cellproof.cases import Case
from cellproof.runtime import INPUTS, OUTPUTS, ROOT, Controller, canonical, digest, simulate
from checks.audit import inspect
from checks.verify import require


def expected(bits, part, receipt):
    """Ideal reset-state response in logical coordinates, independent of source names."""
    permit, valid, beam, seated, moving, image, bad, drive, jam, ready, busy, reject_bin = bits
    active = permit and valid
    available = active and not busy and part != 0
    motor = available and not seated and drive and not jam
    servo = active and ready
    grip = available and servo and beam and seated and not moving and image
    ack = receipt if active else 0
    return [
        int(motor),
        int(servo),
        int(grip),
        int(grip and bad),
        part if grip else 0,
        int(ack != 0 and not reject_bin),
        int(ack != 0 and reject_bin),
        ack,
        int(active and not busy and part == 0),
    ]


def minimum_questions(probe):
    """Exact worst-case cost of identifying a map, unrestricted question order.

    A question identifies one signed role. One constant may be queried
    when its terminal is unused in every remaining map. All maps compatible
    with an answer survive. No test outcome is allowed to pick a label.
    """
    joint = probe["joint"]
    keys, rows, constants = joint["roles"], joint["rows"], joint["constants"]
    n = len(rows)
    require(n == probe["total"] == len({tuple(row) for row in rows}) > 0, "Missing or repeated map")
    require(set(keys) == set(probe["uncertain"]) and len(keys) == len(set(keys)), "Unknown question")
    require(
        set(keys).isdisjoint(probe["fixed"])
        and set(keys) | set(probe["fixed"]) == set(INPUTS + OUTPUTS),
        "Incomplete roles",
    )
    require(
        all(len(r) == len(keys) + 1 and all(type(k) is int and k >= 0 for k in r) for r in rows),
        "Invalid choices",
    )
    require(
        len({canonical(d) for d in constants}) == len(constants)
        and {r[-1] for r in rows} == set(range(len(constants))),
        "Invalid set of constants",
    )
    # Each integer mask denotes a subset of the maps, one bit per row.
    # Two roles with the same partition offer identical information.
    partitions = set()
    for i, key in enumerate(keys):
        labels = probe["uncertain"][key]
        require(
            len({(v["name"].upper(), v["invert"]) for v in labels}) == len(labels) > 1,
            "Indistinguishable responses",
        )
        parts = [0] * len(labels)
        for j, row in enumerate(rows):
            require(row[i] < len(labels), "Choice out of range")
            parts[row[i]] |= 1 << j
        require(all(parts), "Unused answer")
        partitions.add(tuple(sorted(parts)))
    for pin in sorted({x for d in constants for x in d}):
        parts = [0, 0]
        for j, row in enumerate(rows):
            tie = constants[row[-1]].get(pin)
            if tie is not None:
                require(type(tie) is int and tie in (0, 1), "Invalid tie")
                parts[tie] |= 1 << j
        if all(parts):
            partitions.add(tuple(sorted(parts)))
    if n > 2048:
        return None
    seen = {}

    def depth(mask):
        if mask in seen:
            return seen[mask]
        if len(seen) >= 50000:
            raise OverflowError
        if not mask & (mask - 1):
            seen[mask] = 0
            return 0
        best = None
        for choices in partitions:
            blocks = [mask & part for part in choices if mask & part]
            # An extra terminal assigned as a role on some of these
            # maps cannot be asked for as a known fixed contact.
            if len(blocks) < 2 or sum(blocks) != mask:
                continue
            cost = 1 + max(depth(part) for part in blocks)
            best = cost if best is None else min(cost, best)
        require(best is not None, "No question separates the candidate rows")
        seen[mask] = best
        return best

    try:
        answer = depth((1 << n) - 1)
    except OverflowError:
        return None
    return {"worst_case": answer, "subsets": len(seen)}


def first_scans(module, empty_scans=0):
    """Instantiate afresh for each input. Only the phase-5 predicate is specified."""
    checksum = sha256()
    count = 0
    for bits in itertools.product((0, 1), repeat=12):
        for part, receipt in itertools.product(range(7), repeat=2):
            x = [*bits, part, receipt]
            with Controller(module) as plc:
                for _ in range(empty_scans):
                    plc.scan([*bits, 0, 0])
                y = plc.scan(x)
            y[8] = int(y[8] == 5)
            want = expected(bits, part, receipt)
            if y != want:
                raise ValueError(
                    f"Outside the immediate response model at {x}. Expected {want}, saw {y}."
                )
            checksum.update(bytes(x + y))
            count += 1
    return {"inputs": count, "normalized_table_sha256": checksum.hexdigest()}


def split(source, mapping, report):
    """Recompile each observation, pin the remaining outputs and check the actual release."""
    review = report["review"]
    evidence = review["comparison"]
    case = Case.from_dict(evidence["job"])
    fields = evidence["fields"]
    names = [item["name"] for item in fields]
    require(
        names == review["possible_credits"] and 2 <= len(set(names)) == len(names) <= 12,
        "Incomplete list of compared fields",
    )
    require(
        mapping["signals"]["booked"]["name"].upper() in {s.upper() for s in names},
        "Reviewed field missing from comparison",
    )
    _, _, pins = declarations(source)
    histories = {}
    verdicts = {}
    observations = None
    for item in fields:
        # The candidate must be present in the trusted declaration table.
        # Only change the one observed terminal in the named adapter.
        name = item["name"]
        require(name.upper() in pins, "Reading is absent from the trusted controller")
        scope, typ = pins[name.upper()]
        require(scope in {"VAR", "VAR_OUTPUT"}, "Invalid observation direction")
        signal = {"name": name, "type": typ, "invert": False}
        chosen = dict(mapping, signals=dict(mapping["signals"], booked=signal))
        trace = simulate(compile_mapped(source, chosen, case.scan), case)
        unobserved = [r.record()[:31] + r.record()[32:] for r in trace.rows]
        fixed = digest(canonical([unobserved, [e.record() for e in trace.events]]))
        if observations is None:
            observations = fixed
        require(observations == fixed, "Motion, input image or an unrelated output changed")
        histories[name] = trace.fingerprint()
        audit = inspect(trace)
        verdicts[name] = {"passed": audit["passed"], "rules": sorted(audit["failures"])}
        # Match by the true physical release and the first permitted fresh sample.
        drops = [e for e in trace.events if e.code == 4 and e.id == evidence["ticket"]]
        require(len(drops) == 1, "Expected one physical release")
        drop = drops[0]
        require(
            drop.ms == evidence["deposit"] and "GR"[drop.value] == evidence["bin"],
            "Tray or deposit time changed",
        )
        j = next(
            (
                i
                for i, row in enumerate(trace.rows)
                if row.x[0] and row.x[1] and row.ms - row.age > drop.ms and row.x[13] == drop.id
            ),
            None,
        )
        require(
            j and j + 1 < len(trace.rows) and trace.rows[j].ms == evidence["at"], "Wrong credit scan"
        )
        lead, now, follow = (trace.rows[k] for k in (j - 1, j, j + 1))
        require(
            [lead.y[7], now.y[7], follow.y[7]] == [item[k] for k in ("before", "value", "after")],
            "Candidate readings disagree across compilers",
        )
        require(
            [now.y[k] - lead.y[k] for k in (5, 6)] == [1 - drop.value, drop.value]
            and now.y[5:7] == [now.good, now.scrap],
            "Expected a correct increment for the true bin",
        )
    require(len({f["value"] for f in fields}) > 1, "No split at the claimed event")
    return {"histories": histories, "other_columns_and_events": observations, "verdicts": verdicts}


def verify(path, signals, empty_scans=0):
    require(type(empty_scans) is int and 0 <= empty_scans <= 8, "Expected zero to eight empty scans")
    source = path.read_bytes().decode("utf-8")
    mapping = json.loads(signals.read_bytes())
    data = subprocess.check_output(
        [
            "node",
            "tools/regression.mjs",
            "infer",
            path.resolve(),
            signals.resolve(),
            "--empty-scans",
            str(empty_scans),
        ],
        cwd=ROOT,
    )
    probe = json.loads(data)
    review = probe["review"]
    require(probe.get("empty_scans", 0) == empty_scans, "Different synthetic prefix")
    require(review["matches"] == 1, "The reviewed map did not survive the first-scan inference")
    cases = (Case(lot="GRGR"), Case(lot="RGGR", mismatch=1))
    module = compile_mapped(source, mapping, 10)
    require(probe["period_ms"] == 10 and len(review["controls"]) == 2, "Missing controls")
    for job, record in zip(cases, review["controls"]):
        require(
            Case.from_dict(record["job"]) == job
            and record["passed"] is True
            and inspect(simulate(module, job))["passed"],
            "Control failed",
        )
    result = dict(
        source_sha256=digest(source), mapping_sha256=digest(canonical(mapping)), inference=probe
    )
    if review.get("comparison", {}).get("fields"):
        result["split"] = split(source, mapping, probe)
    result["optimum"] = minimum_questions(probe)
    result["native"] = first_scans(module, empty_scans)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path, nargs="?")
    parser.add_argument("signals", type=Path, nargs="?")
    parser.add_argument("--compare", action="store_true", help="Check the archived project examples")
    parser.add_argument(
        "--empty-scans",
        type=int,
        choices=range(9),
        default=0,
        help="Empty synthetic scans before measuring each combination",
    )
    args = parser.parse_args()
    if args.compare and not (args.source or args.signals or args.empty_scans):
        for name in ("ParcelStation", "SortLane", "Weiche"):
            result = verify(
                ROOT / "examples/independent" / f"{name}.st",
                ROOT / "evidence/imported" / name / "signals.json",
            )
            expected_result = json.loads((ROOT / "results/mapping" / f"{name}.json").read_bytes())
            require(canonical(result) == canonical(expected_result), f"{name} mapping results changed")
            print(
                name,
                result["native"]["inputs"],
                "native first scans and credit readings reproduced",
                flush=True,
            )
    elif args.source and args.signals and not args.compare:
        print(json.dumps(verify(args.source, args.signals, args.empty_scans), sort_keys=True, indent=2))
    else:
        parser.error("Choose a trusted source and its reviewed signal map, or --compare.")


if __name__ == "__main__":
    main()
