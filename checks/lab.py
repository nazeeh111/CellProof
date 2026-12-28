"""Recompute a Timing lab download against the immutable native requirements.

The JSON selects a bundled controller. It supplies data only. This checker
independently infers sensor times and runs immutable schedules. No script
from the download, browser or discovery engine is loaded.
"""

import argparse
import json
from dataclasses import replace
from pathlib import Path

from cellproof.cases import ROOT, Case, Fault
from cellproof.library import LIBRARY, example
from cellproof.runtime import canonical, compile_st, digest, save, simulate
from cellproof.screen import screen
from checks.audit import EXPECTED, contract, inspect
from checks.retime import MODES, expected, inputs, onset, qualify
from checks.verify import original_tape, require


def symptom(trace):
    value = screen(trace)
    return value.code if value else None


def verify(doc, wire=False):
    contract()
    require(
        isinstance(doc, dict) and doc.get("format") == "cellproof.replay.v1",
        "Expected a Timing lab export",
    )
    require(doc.get("project") in LIBRARY, "Unknown gallery example")
    entry = example(doc["project"])
    src, target = Case.from_dict(doc["source"]), Case.from_dict(doc["target"])
    require(
        len(src.faults) == 1 and len(target.faults) < 8 and src.lot == target.lot, "Invalid comparison"
    )
    require(set(doc["runs"]) == set(MODES), "Incomplete timing comparison")
    old, new = compile_st(entry.source.read_text()), compile_st(entry.proposed.read_text())
    source = simulate(old, src)
    source_id = symptom(source)
    require(
        source_id and doc["signature"] == source_id and not inspect(source)["passed"],
        "Source must reproduce a contract violation",
    )
    require(inspect(simulate(new, src))["passed"], "Source edit failed")
    background = simulate(old, target)
    baseline = inspect(background)
    require(doc["control"] == symptom(background), "Wrong control observation")
    require(
        doc["control_failures"] == ",".join(sorted(baseline["failures"])), "Wrong control requirements"
    )
    history = inputs(source)
    before_times, after_times = inputs(background), inputs(simulate(new, target))
    result = dict(
        source=digest(canonical(doc)),
        requirements=EXPECTED,
        project=doc["project"],
        source_trace=source.fingerprint(),
        baseline=baseline,
        comparisons={},
    )
    for mode in MODES:
        rule = expected(history, src.faults[0], mode)
        seen, at = onset(before_times, rule, target)
        seen_new, at_new = onset(after_times, rule, target)
        case = target
        if at is not None:
            case = replace(target, faults=(*target.faults, Fault(rule["kind"], at, rule["span"])))
        orig, edit = simulate(old, case), simulate(new, case)
        row = dict(
            rule=rule,
            observed=seen,
            onset=at,
            edited_onset=at_new,
            original=symptom(orig),
            edited=symptom(edit),
        )
        a, b = inspect(orig), inspect(edit)
        strict = doc["project"] in ("restart", "edge")
        unchanged = bytes(orig.events) == bytes(edit.events) and all(
            u.x[:] == v.x[:] for u, v in zip(orig.rows, edit.rows, strict=True)
        )
        row.update(
            original_failures=",".join(sorted(a["failures"])),
            edited_failures=",".join(sorted(b["failures"])),
            ledger_history=unchanged if strict else None,
        )
        require(
            canonical(doc["runs"][mode]) == canonical(row),
            f"{mode} result differs from the native replay",
        )
        reason = qualify(
            baseline["failures"],
            (seen, at),
            (seen_new, at_new),
            row["original"],
            source_id,
            a["failures"],
            b["failures"],
            not strict or unchanged,
        )
        proof = dict(
            trigger=rule,
            observed_ms=seen,
            applied_ms=at,
            edited_applied_ms=at_new,
            case=case.to_dict(),
            original=a,
            edited=b,
            verdict=reason,
            input_history_and_events_equal=unchanged,
            original_sha256=orig.fingerprint(),
            edited_sha256=edit.fingerprint(),
        )
        if at is not None:
            frozen = [r.record() for r in orig.rows]
            tape = original_tape(old, frozen)
            require(tape == [r.y[:] for r in orig.rows], "Original input replay drift")
            replica = original_tape(new, frozen)
            proof["changed_scans"] = sum(x != y for x, y in zip(tape, replica, strict=True))
            if reason == "supported":
                require(proof["changed_scans"] > 0, "No change on frozen inputs")
                require(not strict or replica == [r.y[:] for r in edit.rows], "Changed ledger replay")
            if wire:
                from cellproof.wire import modbus_run
                from checks.packets import audit_pcap

                proof["modbus"] = {}
                for tag, program, reference in [("original", old, orig), ("edited", new, edit)]:
                    actual, capture = modbus_run(program, case)
                    require(actual.fingerprint() == reference.fingerprint(), "Modbus mismatch")
                    proof["modbus"][tag] = audit_pcap(capture, actual)
        result["comparisons"][mode] = proof
    return result


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("comparison", type=Path)
    p.add_argument("--wire", action="store_true")
    p.add_argument("--require", choices=MODES, help="Fail if this replay rule does not retain the fault")
    p.add_argument("--out", type=Path)
    args = p.parse_args()
    try:
        require(args.comparison.stat().st_size < 250000, "Export exceeds the comparison format")
        result = verify(json.loads(args.comparison.read_text()), args.wire)
    except (ValueError, TypeError, KeyError, OSError) as exc:
        p.error(str(exc))
    path = args.out or ROOT / "out" / ("lab-" + result["source"][:12] + ".json")
    save(path, result)
    for mode, item in result["comparisons"].items():
        when = item["applied_ms"]
        print(mode, "no injection" if when is None else f"{when} ms", item["verdict"])
    print("Evidence", path)
    if args.require and result["comparisons"][args.require]["verdict"] != "supported":
        raise SystemExit(1)


if __name__ == "__main__":
    main()
