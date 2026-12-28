"""Independently close each camera experiment from its output tape.

This verifier imports neither the experiment generator, the sensor overlay
nor the ST edit logic. It checks the motion in the ordinary plant first,
then the sensor observation and every compiled control decision.
"""

import argparse
import csv
import difflib
import gzip
import json
from collections import Counter, defaultdict
from dataclasses import replace
from pathlib import Path
from random import Random
from statistics import median

from cellproof.cases import ROOT, Case, Fault
from cellproof.library import example
from cellproof.runtime import Controller, compile_st, digest, save, simulate

from .audit import EXPECTED, contract, inspect
from .challenges import paired
from .verify import require

DESIGNS = ("restart", "edge")
PROGRAMS = ("immediate", "two", "uniform", "timed")
CONDITIONS = ("clean", "pulse", "burst", "drop", "held")
PLAN = "26d8c75a833933abedbfa1ce5821516b26e474ed"


def required(period):
    # Solve the separation inequality directly rather than calling the editor.
    return next(i for i in range(1, 14) if i * period > 7 + 42)


def programs(base, manifest, selected=None):
    files = {}
    waits = {0, 1, 7, 13} | {required(i) for i in range(4, 26)}
    for design in DESIGNS:
        start = example(design).proposed
        reference = start.read_text()
        for n in sorted(waits):
            path = base / "programs" / design / f"wait-{n:02d}.st"
            st = path.read_text()
            key = path.relative_to(base).as_posix()
            require(manifest["sources"][key] == digest(st), "Changed program bytes")
            if n:
                name = start.relative_to(ROOT).as_posix()
                delta = difflib.unified_diff(
                    reference.splitlines(True), st.splitlines(True), "a/" + name, "b/" + name
                )
                require(path.with_suffix(".patch").read_text() == "".join(delta), "Wrong diff")
                require(st.count(f"(ElapsedScans >= {n})") == 1, "Different interval")
            else:
                require(reference == st, "Changed reference program")
            if selected is None or (design, n) in selected:
                files[design, n] = compile_st(st)
    require(len(waits) * len(DESIGNS) == len(manifest["sources"]), "Unexpected number of sources")
    require(selected is None or set(files) == selected, "Unknown program")
    return files


def replay(program, job, at, width, commands, wait):
    """Drive the physical twin from recorded commands. Only then reconstruct the camera."""
    require(
        type(at) is int and type(width) is int and at >= 0 and width >= 0 and at + width <= job.deadline,
        "Bad sample interval",
    )
    changes = {}
    prior = None
    for row in commands:
        require(len(row) == 10 and all(type(v) is int for v in row), "Invalid command vector")
        t, *output = row
        require(
            0 <= t <= job.deadline and t % job.scan == 0 and (not changes or t > max(changes)),
            "Wrong command time",
        )
        require(output != prior and all(0 <= v <= 10000 for v in output), "Bad command change")
        changes[t] = prior = output
    require(0 in changes, "Initial command missing")
    now = 0
    active = None

    def actuate(_, x, y):
        nonlocal now, active
        if now in changes:
            active = changes[now]
        for k, value in enumerate(active):
            y[k] = value
        now += job.scan
        return 0

    trace = simulate(program, job, actuate)
    require(now == len(trace.rows) * job.scan, "Truncated raw replay")
    evidence = None
    with Controller(program) as plc:
        for r in trace.rows:
            sample = r.ms - r.age if r.age >= 0 else -1
            x = r.x
            if x[5]:
                require(1 <= x[12] <= len(job.lot), "Inspection without a ticket")
                actual = int(job.lot[x[12] - 1] == "R")
                require(x[6] == actual and 0 <= sample <= r.ms, "Unexpected raw camera truth")
                x[6] = actual ^ int(at <= sample < at + width)
            require(plc.scan(x) == r.y[:], f"Controller mismatch at {r.ms} ms")
            if x[0] and x[1] and x[2] and x[3] and x[5] and not x[10] and x[12]:
                state = (x[12], x[6])
                if not evidence or evidence[0] != state:
                    evidence = (state, r.ms)
            if wait and r.y[2]:
                require(
                    evidence and evidence[0] == (x[12], x[6]) and r.ms - evidence[1] >= wait * job.scan,
                    "Insufficient evidence for pick",
                )
    return trace


def settings(p, load, law):
    rand = Random(273019 + 337 * p + 13 * load)
    bus, rx, tx, offset, coast, dwell = [
        rand.randrange(a, b + 1) for a, b in [(3, 20), (0, 14), (0, 12), (0, 8), (10, 30), (30, 61)]
    ]
    return Case(
        (Fault("pause", 1123, 61),),
        p,
        bus,
        rx,
        tx,
        800 if load else 1050,
        coast,
        dwell,
        465 if load else 370,
        law,
        "GRG" if (p + load) % 2 else "RGR",
        offset,
    )


def first(trace):
    for r in trace.rows:
        bit = r.x
        if all(bit[k] for k in [0, 1, 2, 3, 5]) and not (bit[4] or bit[10]) and bit[12] == 1:
            return r.ms - r.age, r.ms
    raise ValueError("Missing first observation")


def metrics(tr):
    result = inspect(tr)
    final = tr.rows[-1]
    violations = ",".join(sorted(result["failures"]))
    return dict(
        failed=violations,
        wrong=sum(e.code == 9 for e in tr.events),
        grip_ms=next((e.ms for e in tr.events if e.code == 3), None),
        home_ms=result["home_ms"],
        limit_ms=result["limit_ms"],
        physical_good=final.good,
        physical_reject=final.scrap,
        booked_good=final.y[5],
        booked_reject=final.y[6],
        scans=len(tr.rows),
        events=len(tr.events),
        rows_sha256=digest(bytes(tr.rows)),
        events_sha256=digest(bytes(tr.events)),
    )


def verify_one(item, compiled):
    p, load, law, design = (item[k] for k in ("period", "load", "law", "design"))
    base = settings(p, load, law)
    clean = simulate(compiled[design, 0], base)
    at, seen = first(clean)
    require((at, seen) == (item["sample"], item["observed"]), "Changed stimulus")
    require(set(item["trials"]) == set(CONDITIONS), "Incomplete trial")
    counts = dict(zip(PROGRAMS, (0, 1, 13, required(p)), strict=True))
    ref = clean.rows[seen // p]
    require(ref.x[1] and ref.x[5], "Expected a fresh verdict")
    for condition in CONDITIONS:
        record = item["trials"][condition]
        job = base
        if condition in ("drop", "held"):
            job = replace(base, faults=(*base.faults, Fault("link", at + 8, 61)))
        width = {"clean": 0, "pulse": 1, "burst": 8, "drop": 0, "held": 8}[condition]
        require(Case.from_dict(record["case"]) == job and record["width"] == width, "Changed condition")
        require(set(record["programs"]) == set(PROGRAMS), "Unpaired programs")
        for key, wait in counts.items():
            saved = record["programs"][key]
            require(wait == saved["waits"], "Wrong wait")
            tr = replay(compiled[design, wait], job, at, width, saved["commands"], wait)
            values = metrics(tr)
            for check in ("rows_sha256", "events_sha256", "scans", "events"):
                require(values[check] == saved[check], f"Replay differs in {check}")
            # Every input up to the original trigger is common. Control output
            # can diverge on the trigger scan itself.
            for i in range(1 + seen // p):
                r, old = tr.rows[i], clean.rows[i]
                expected = old.x[:]
                if old.x[5] and at <= old.ms - old.age < at + width:
                    expected[6] ^= 1
                require(r.x[:] == expected and r.age == old.age, "Divergent test prefix")
            changed = [r.ms - r.age for r in tr.rows if r.x[5] and at <= r.ms - r.age < at + width]
            require(bool(changed) == bool(width), "Selected injection has no delivered observation")
            yield dict(
                period=p,
                load=load,
                law=law,
                design=design,
                condition=condition,
                rule=key,
                intervals=wait,
                sample_ms=at,
                first_scan=seen,
                wrong_samples=len(set(changed)),
                affected_scans=len(changed),
                **values,
            )


def tabulate(folder, manifest, compiled):
    rows = []
    for p in range(4, 26):
        payload = gzip.decompress((folder / f"raw/{p:02d}.json.gz").read_bytes())
        require(digest(payload) == manifest["observations"][str(p)], "Changed panel data")
        records = json.loads(payload)
        group = {(p, load, law, name) for load in range(2) for law in range(2) for name in DESIGNS}
        for item in records:
            group.remove(tuple(item[k] for k in ("period", "load", "law", "design")))
            rows.extend(verify_one(item, compiled))
        require(not group, "Incomplete period")
        print("Reconstructed", p, "ms", len(rows), "executions so far", flush=True)
    require(len(rows) == 3520, "Unexpected panel size")
    return rows


def reserved(compiled):
    results = []
    for label, job in paired(619447, 16):
        wait = required(job.scan)
        for design in DESIGNS:
            run = simulate(compiled[design, wait], job)
            results.append(
                dict(label=label, design=design, case=job.to_dict(), intervals=wait, **metrics(run))
            )
    require(len(results) == 536, "Incomplete reserved panel")
    return results


def counts(rows):
    return dict(
        n=len(rows),
        passed=sum(not x["failed"] for x in rows),
        wrong_routes=sum(x["wrong"] for x in rows),
        late=sum(x["home_ms"] is not None and x["home_ms"] > x["limit_ms"] for x in rows),
        incomplete=sum(x["home_ms"] is None for x in rows),
        violations=dict(Counter(key for x in rows for key in x["failed"].split(",") if key)),
    )


def report(rows, extra):
    results = dict(
        requirements=EXPECTED,
        plan=PLAN,
        closed_loops=len(rows),
        scans=sum(x["scans"] for x in rows),
        events=sum(x["events"] for x in rows),
        by_condition={},
        reserved={name: counts([x for x in extra if x["design"] == name]) for name in DESIGNS},
    )
    for condition in CONDITIONS:
        subset = [x for x in rows if x["condition"] == condition]
        matched = defaultdict(dict)
        for x in subset:
            matched[x["design"], x["period"], x["load"], x["law"]][x["rule"]] = x
        require(len(matched) == 176, "Incomplete settings")
        table = {}
        for rule in PROGRAMS:
            group = [x for x in subset if x["rule"] == rule]
            ref = "drop" if condition == "held" else "clean"
            # Same-schedule paired comparisons include all terminal returns
            # and separately identify the subset where both programs pass.
            elapsed = [
                pair[rule]["home_ms"] - pair["immediate"]["home_ms"]
                for pair in matched.values()
                if pair[rule]["home_ms"] is not None and pair["immediate"]["home_ms"] is not None
            ]
            success = [
                pair[rule]["home_ms"] - pair["immediate"]["home_ms"]
                for pair in matched.values()
                if not pair[rule]["failed"] and not pair["immediate"]["failed"]
            ]
            table[rule] = dict(
                **counts(group),
                paired_returns=len(elapsed),
                delta_home_ms=median(elapsed) if elapsed else None,
                paired_passes=len(success),
                delta_pass_ms=median(success) if success else None,
                control=ref,
                by_design={d: counts([x for x in group if x["design"] == d]) for d in DESIGNS},
            )
        results["by_condition"][condition] = table
    return results


def verify(folder, out):
    require(contract()["oldest_valid_sample_ms"] == 42, "Review age assumption")
    manifest = json.loads((folder / "manifest.json").read_text())
    require(
        manifest["protocol"] == PLAN
        and manifest["plan_sha256"]
        == digest((ROOT / "experiments/inspection-protocol.md").read_bytes()),
        "Review plan",
    )
    require(set(manifest["observations"]) == {str(p) for p in range(4, 26)}, "Wrong periods")
    compiled = programs(folder, manifest)
    rows = tabulate(folder, manifest, compiled)
    out.mkdir(parents=True, exist_ok=True)
    with (out / "audit.csv").open("w", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    extra = reserved(compiled)
    save(out / "reserved.json", extra)
    result = report(rows, extra)
    result["audit_sha256"] = digest((out / "audit.csv").read_bytes())
    result["reserved_sha256"] = digest((out / "reserved.json").read_bytes())
    save(out / "summary.json", result)
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, default=ROOT / "out/inspection")
    parser.add_argument("--out", type=Path, default=ROOT / "out/inspection")
    args = parser.parse_args()
    info = verify(args.source, args.out)
    for condition, row in info["by_condition"].items():
        print(condition, {k: (v["passed"], v["wrong_routes"], v["late"]) for k, v in row.items()})
    print("Reserved", info["reserved"])
