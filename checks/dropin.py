"""Reproduce a ticket regression with MATIEC and the original task contract.

The regression is treated as data. Native compilation is restricted to
source paths chosen explicitly by the engineer. Use only trusted inputs.
"""

import argparse
import base64
import json
import re
from dataclasses import replace
from pathlib import Path

from cellproof.adapter import compile_mapped, generate
from cellproof.cases import Case, Fault
from cellproof.runtime import ROOT, canonical, digest, save, simulate
from checks.audit import EXPECTED, contract, inspect
from checks.grades import context, verification
from checks.receipts import reconcile
from checks.verify import original_tape, require
from checks.window import verification as return_window


def read(path):
    require(path.stat().st_size <= 5_000_000, "Large regression")
    raw = path.read_bytes()
    if raw.lstrip().startswith(b"<"):
        matches = re.findall(
            rb'<script id="ticket-data" type="application/octet-stream">([a-zA-Z0-9+/=]+)</script>', raw
        )
        require(len(matches) == 1, "No unique fixture in regression page")
        raw = base64.b64decode(matches[0], validate=True)
    record = json.loads(raw)
    require(record.get("format") == "cellproof.ticket.v1", "Unknown regression file")
    return record


def visible(trace, tid):
    return next((r for r in trace.rows if r.x[1] and r.x[13] == tid), None)


def identify(trace):
    """Match every physical ticket to the first eligible observation of its receipt."""
    count = [0, 0]
    drops = [event for event in trace.events if event.code == 4]
    for e in drops:
        count[e.value] += 1
        at = next(
            (
                j
                for j, r in enumerate(trace.rows)
                if r.x[0] and r.x[1] and r.ms - r.age > e.ms and r.x[13] == e.id
            ),
            None,
        )
        if not at:
            continue
        cur = trace.rows[at]
        prior = trace.rows[at - 1].y
        booked = cur.y[7]
        if booked == e.id or not 1 <= booked <= len(trace.case.lot):
            continue
        if cur.y[5:7] != count or (cur.good, cur.scrap) != tuple(count):
            continue
        if list(cur.y[5:7]) != [prior[5] + 1 - e.value, prior[6] + e.value]:
            continue
        return dict(ticket=e.id, credited=booked, at=cur.ms, release=e.ms)
    return None


def failure(control, trace):
    if not inspect(control)["passed"] or len(trace.case.faults) != 1:
        return None
    f = trace.case.faults[0]
    true = identify(trace)
    last = trace.rows[-1]
    result = inspect(trace)
    want = [trace.case.lot.count("G"), trace.case.lot.count("R")]
    if (
        not true
        or f.kind not in ("pause", "link")
        or set(result["failures"]) not in ({"A04"}, {"A04", "A05"})
        or result["failures"]["A04"]["ms"] != true["at"]
        or not result["home_ms"]
        or result["home_ms"] > result["limit_ms"]
        or last.y[5:7] != want
        or [last.good, last.scrap] != want
    ):
        return None
    before, after = (visible(t, true["ticket"]) for t in (control, trace))
    if not before or not after:
        return None
    earlier = next(e for e in control.events if e.code == 4 and e.id == true["ticket"])
    same = earlier.ms == true["release"]
    lag = dict(normal=before.ms, observed=after.ms, same_release=same, delay_ms=after.ms - before.ms)
    if f.kind == "link" and (not same or lag["delay_ms"] <= 0 or f.at <= true["release"]):
        return None
    if f.kind == "pause" and (
        f.at > true["at"] or not any(not r.x[0] and f.at <= r.ms < f.at + f.span for r in trace.rows)
    ):
        return None
    return dict(kind=f.kind, ticket=true["ticket"], credited=true["credited"], at=true["at"], lag=lag)


def simpler(c):
    yield replace(c, faults=())
    f = c.faults[0]
    if f.span > 1:
        for at in (f.at, f.at + 1):
            yield replace(c, faults=(Fault(f.kind, at, f.span - 1),))
    if len(c.lot) > 1 and f.at + f.span <= c.deadline - 1500:
        for lot in sorted({c.lot[:i] + c.lot[i + 1 :] for i in range(len(c.lot))}):
            yield replace(c, lot=lot)


def minimize_check(block, c, expected):
    f = c.faults[0]
    controls = {}
    last_id = max(expected["ticket"], expected["credited"])

    def try_case(smaller):
        if smaller.lot not in controls:
            controls[smaller.lot] = simulate(block, replace(smaller, faults=()))
        control = controls[smaller.lot]
        result = failure(control, simulate(block, smaller)) if smaller.faults else None
        require(
            smaller.lot[:last_id] != c.lot[:last_id]
            or not result
            or any(result[k] != expected[k] for k in ("kind", "ticket", "credited")),
            "A smaller input retains the selected wrong credit",
        )

    count = shorter = 0
    for neighbor in simpler(c):
        try_case(neighbor)
        count += 1
    if f.kind == "link":
        base = controls[c.lot]
        t = expected["ticket"]
        start = next(e.ms for e in base.events if e.code == 4 and e.id == t)
        seen = visible(base, t)
        for duration in range(1, f.span):
            for at in range(start + 1, seen.ms - seen.age + 1):
                if at + duration <= c.deadline:
                    try_case(replace(c, faults=(Fault("link", at, duration),)))
                    shorter += 1
    else:
        for start in range(f.at, f.at + f.span):
            for stop in range(start + 1, f.at + f.span + 1):
                if stop - start < f.span:
                    try_case(replace(c, faults=(Fault("pause", start, stop - start),)))
                    shorter += 1
    return count, shorter


def extra(original, mapping):
    for law in (0, 1):
        for scan in (7, 13):
            task = compile_mapped(original, mapping, scan)
            for lot in ("GGR", "RGR", "RGG", "GRRG"):
                c = Case(
                    lot=lot,
                    scan=scan,
                    mismatch=law,
                    bus=5 if scan == 7 else 11,
                    rx=2 if scan == 7 else 7,
                    tx=4,
                    offset=2,
                )
                ref = simulate(task, c)
                yield c
                for tid in (1, 2, 3):
                    release = next((e.ms for e in ref.events if e.code == 4 and e.id == tid), None)
                    seen = visible(ref, tid)
                    if release is None or seen is None:
                        early = late = (len(ref.rows) * tid // 4) * scan
                    else:
                        early = seen.ms
                        late = release + 1
                    yield replace(c, faults=(Fault("pause", early, scan),))
                    yield replace(c, faults=(Fault("link", late, 70),))


def transfer(original, mapping, case, target, control):
    """Rebuild the offline schedule using only the unedited PLC on each line."""
    (f,) = case.faults
    t = target["ticket"]
    first = visible(control, t)
    tests = []
    records = []

    def same(base, run):
        observed = failure(base, run)
        return bool(observed and all(observed[k] == target[k] for k in ("ticket", "kind", "credited")))

    for law in (0, 1):
        for scan in (7, 13):
            task = compile_mapped(original, mapping, scan)
            for offset in (0, 1, 4):
                job = Case(
                    lot=case.lot,
                    mismatch=law,
                    scan=scan,
                    bus=5 if scan == 7 else 11,
                    rx=2 if scan == 7 else 7,
                    tx=4,
                    offset=offset,
                )
                healthy = simulate(task, job)
                at = None
                sample = visible(healthy, t)
                release = next((e.ms for e in healthy.events if e.code == 4 and e.id == t), None)
                frozen = replace(job, faults=(f,))
                tests.extend([job, frozen])
                ok = inspect(healthy)["passed"]
                clock = same(healthy, simulate(task, frozen)) if ok else None
                aligned = None
                if sample is not None and release is not None:
                    candidate = f.at + sample.ms - first.ms
                    if f.kind == "link":
                        candidate = max(candidate + first.age - sample.age, release + 1)
                    if 0 <= candidate <= job.deadline - f.span:
                        at = candidate
                        retimed = replace(job, faults=(replace(f, at=at),))
                        tests.append(retimed)
                        aligned = same(healthy, simulate(task, retimed)) if ok else None
                expired = span = None
                if f.kind == "link" and release is not None:
                    stale = (1 + (release + contract()["oldest_valid_sample_ms"]) // scan) * scan
                    if stale - job.rx + 1 <= job.deadline:
                        span = stale - job.rx - release
                        aging = replace(job, faults=(Fault("link", release + 1, span),))
                        tests.append(aging)
                        expired = same(healthy, simulate(task, aging)) if ok else None
                if f.kind == "pause" and at is not None:
                    first_off = (f.at + case.scan - 1) // case.scan * case.scan
                    last_off = (f.at + f.span - 1) // case.scan * case.scan
                    elapsed = last_off - first_off
                    width = 1 + scan * ((elapsed + scan - 1) // scan)
                    if elapsed > 0 and at + width <= job.deadline:
                        span = width
                        held = replace(job, faults=(Fault("pause", at, span),))
                        tests.append(held)
                        expired = same(healthy, simulate(task, held)) if ok else None
                records.append(
                    dict(
                        scan=scan,
                        bus=job.bus,
                        offset=offset,
                        mismatch=law,
                        control=ok,
                        at=at,
                        clock=clock,
                        aligned=aligned,
                        expired=expired,
                        span=span,
                    )
                )
    return tests, records


def evaluate(doc, original, fixed=None, wire=False):
    require(
        doc["format"] == "cellproof.ticket.v1" and doc["source"] == original, "Incorrect original source"
    )
    mapping = doc["mapping"]
    c = Case.from_dict(doc["job"])
    require(canonical(c.to_dict()) == canonical(doc["job"]), "Changed scenario schema")
    require(len(c.faults) == 1, "Expected one reduced disturbance")
    old = compile_mapped(original, mapping, c.scan)
    control = simulate(old, replace(c, faults=()))
    incident = simulate(old, c)
    require(
        canonical(doc["original"]) == canonical(incident.export())
        and canonical(doc["control"]) == canonical(control.export()),
        "Original traces diverge from MATIEC",
    )
    sig = failure(control, incident)
    require(sig and sig == doc["signature"], "Missing wrong-ticket failure")
    require(
        reconcile(incident)["first_mismatch"] == {"credit": sig["at"]},
        "Different first accounting error",
    )
    initial = Case.from_dict(doc["initial"])
    request = Case.from_dict(doc["request"]["job"])
    require(
        request == replace(initial, faults=()) == replace(c, lot=initial.lot, faults=())
        and doc["request"]["kind"] in ("either", sig["kind"]),
        "Search parameters differ",
    )
    if "seed" in doc["request"]:
        require(
            doc["request"]["seed"] == doc["initial"]["faults"][0]
            and doc["request"]["kind"] == sig["kind"],
            "The selected timing differs from the initial fault",
        )
    end = max(sig["ticket"], sig["credited"])
    require(c.lot[:end] == initial.lot[:end], "Reduction changed workpiece grades")
    prior = failure(simulate(old, request), simulate(old, initial))
    require(
        prior and all(prior[k] == sig[k] for k in ("kind", "ticket", "credited")),
        "Original search was for a different failure",
    )
    counts = minimize_check(old, c, sig)
    require(counts == (doc["search"]["neighbors"], doc["search"]["shorter"]), "Changed reduction counts")
    raw = doc["original"]["rows"]
    require(original_tape(old, raw) == [r[24:] for r in raw], "Original tape failed")
    aligned, cells = transfer(original, mapping, c, sig, control)
    report = dict(
        transfer=cells,
        requirements=EXPECTED,
        original_sha256=digest(original),
        mapping_sha256=digest(canonical(mapping)),
        original_adapter=digest(generate(original, mapping)[0]),
        trace=incident.fingerprint(),
        control=control.fingerprint(),
        wrong_credit=sig,
        neighbors=counts[0],
        shorter_intervals=counts[1],
        recorded_inputs=len(raw),
        original=inspect(incident),
        grade_context=context(old, c, control, incident, sig, failure),
    )
    if wire:
        from cellproof.wire import modbus_run
        from checks.packets import audit_pcap

        trace, pcap = modbus_run(old, c)
        require(trace.fingerprint() == incident.fingerprint(), "Modbus differs from original")
        report["original_packets"] = audit_pcap(pcap, trace)
    if fixed is not None:
        candidate = compile_mapped(fixed, mapping, c.scan)
        replay = original_tape(candidate, raw)
        closed = simulate(candidate, c)
        changed = [r[0] for r, y in zip(raw, replay, strict=True) if r[24:] != y]
        intact = bytes(closed.events) == bytes(incident.events) and all(
            r.record()[:29] == base[:29] and r.y[8] == base[32] and r.y[:] == y
            for r, base, y in zip(closed.rows, raw, replay, strict=True)
        )
        held = [replace(c, faults=()), c, *extra(original, mapping), *aligned]
        verdicts = []
        for case in held:
            run = simulate(compile_mapped(fixed, mapping, case.scan), case)
            tested = inspect(run)
            verdicts.append(dict(case=case.to_dict(), **tested))
        if wire:
            trace, pcap = modbus_run(candidate, c)
            require(trace.fingerprint() == closed.fingerprint(), "Modbus differs from fixed controller")
            report["edited_packets"] = audit_pcap(pcap, trace)
        passed = sum(x["passed"] for x in verdicts)
        require(
            len(held) == 138 + sum((t["at"] is not None) + (t["span"] is not None) for t in cells),
            "Missing operating points",
        )
        report.update(
            accepted=bool(changed and intact and passed == len(held)),
            passed=passed,
            tests=verdicts,
            changed_outputs=len(changed),
            first_change_ms=changed[0] if changed else None,
            same_motion_and_inputs=intact,
            corrected=closed.fingerprint(),
            candidate_sha256=digest(fixed),
            candidate_adapter=digest(generate(fixed, mapping)[0]),
        )
        if report["accepted"]:
            # Keep the complete acceptance gate in the callable checker as
            # well as the CLI. A timing-only success must not imply acceptance.
            from checks.reserve import all_orders

            sweep = all_orders(original, fixed, mapping)
            report["orders"] = sweep
            report["accepted"] = sweep["passed"] == sweep["total"] == 504
        if report["accepted"]:
            panel = verification(old, candidate, c, initial)
            report["grades"] = panel
            report["accepted"] = panel["passed"] == panel["total"]
        if report["accepted"]:
            windows = {}
            other = "link" if sig["kind"] == "pause" else "pause"
            for kind in (sig["kind"], other):
                job = replace(c, faults=(replace(c.faults[0], kind=kind),))
                windows[kind] = return_window(old, candidate, job, control, sig["ticket"])
            report["windows"] = windows
            report["accepted"] = all(g["passed"] == g["total"] for g in windows.values())
        if report["accepted"]:
            from checks.grade_return import verify as cross

            panel = cross(old, candidate, c, sig["ticket"])
            report["crossed"] = panel
            report["accepted"] = panel["complete"] and not panel["first"]
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("regression", type=Path)
    parser.add_argument("--original", type=Path, required=True)
    parser.add_argument("--fix", type=Path)
    parser.add_argument("--wire", action="store_true")
    parser.add_argument(
        "--challenge-seed",
        type=int,
        help="Also run 352 additional native checks, including a separate plant",
    )
    parser.add_argument("--out", type=Path, default=ROOT / "out/ticket-verdict.json")
    options = parser.parse_args()
    src = options.original.read_bytes().decode("utf-8")
    fix = options.fix.read_bytes().decode("utf-8") if options.fix else None
    document = read(options.regression)
    result = evaluate(document, src, fix, options.wire)
    if "orders" in result:
        sweep = result["orders"]
        print("All work orders", sweep["passed"], "of", sweep["total"], flush=True)
    if "grades" in result:
        cross = result["grades"]
        print("Grade and timing combinations", cross["passed"], "of", cross["total"], flush=True)
    for mode, grid in result.get("windows", {}).items():
        print("Return placements", mode, grid["passed"], "of", grid["total"], flush=True)
        anchor = grid["at_recorded_start"]
        if anchor:
            print("First rejection at the recorded start", anchor["job"]["faults"][0], anchor["edit"])
    if "crossed" in result:
        history = result["crossed"]
        print(
            "Placements on other grade orders",
            history["checked"],
            "complete" if history["complete"] else "stopped at first rejection",
            flush=True,
        )
    if options.challenge_seed is not None:
        from checks.reserve import evaluate as challenge

        require(fix is not None, "Supply a trusted --fix to run additional challenges")
        held = challenge(
            src, fix, document["mapping"], options.challenge_seed, options.out.with_suffix(".jsonl.gz")
        )
        result["additional"] = held
        result["accepted"] &= held["passed"] == held["total"]
        print("Additional native tests", held["passed"], "of", held["total"], flush=True)
    save(options.out, result)
    print("Reproduced", result["wrong_credit"], "on", result["recorded_inputs"], "inputs")
    if fix is not None:
        print("Timing tests", result["passed"], "of", len(result["tests"]))
        if not result["accepted"]:
            failed = next((v for v in result["tests"] if not v["passed"]), None)
            failed = (
                failed
                or result.get("orders", {}).get("first")
                or result.get("grades", {}).get("first")
                or next((g["first"] for g in result.get("windows", {}).values() if g["first"]), None)
            )
            failed = failed or result.get("crossed", {}).get("first")
            if failed:
                job = failed.get("job") or failed.get("case")
                if job:
                    print("First failed order", job["lot"], "scan", job["scan"], "ms", job["faults"])
            print("Repair rejected")
            raise SystemExit(1)
        print("Repair accepted for the tested simulations")
