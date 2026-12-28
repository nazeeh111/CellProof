"""Validate online disturbance evidence using a separate, fixed-clock replay.

This checker imports neither the trigger implementation nor the scheduler.
It reconstructs the first matching PLC input from a run without the selected
injection. The recorded onset and both entire histories must then agree with
ordinary immutable schedules, regardless of their qualification verdict.
"""

import argparse
import csv
import gzip
import json
from dataclasses import replace
from functools import lru_cache
from pathlib import Path
from random import Random

from cellproof.cases import ROOT, Case, Fault
from cellproof.library import example
from cellproof.runtime import canonical, compile_st, digest, save, simulate
from cellproof.screen import screen
from checks.audit import EXPECTED, contract, inspect
from checks.study import codes
from checks.verify import require
from checks.witnesses import profile

MODES = ("clock", "ticket", "milestone")
FAMILIES = ("retuned", "alternate", "startup")
PLAN = "1f60fdcc51b92bc00228f4acef0b4f4739601315"


def unpack(path):
    return json.loads(gzip.decompress(path.read_bytes()))


def inputs(run):
    # Compute all first occurrences separately from the online comparisons.
    times = {}
    for row in run.rows:
        x = row.x
        if not x[0] or not x[1]:
            continue
        if x[12]:
            observed = ["ticket"]
            if x[4]:
                observed.append("moving")
            if x[3]:
                observed.append("seated")
                if x[4] == 0:
                    observed.append("stopped")
                if x[5]:
                    observed.append("inspected")
            if x[10]:
                observed.append("busy")
            for name in observed:
                times.setdefault((name, x[12]), row.ms)
        if x[13]:
            times.setdefault(("receipt", x[13]), row.ms)
    return times


def expected(times, fault, mode):
    priority = ["ticket", "moving", "seated", "stopped", "inspected", "busy", "receipt"]
    ordered = [
        (t, priority.index(name), name, part)
        for (name, part), t in times.items()
        if t < fault.at and (mode == "milestone" or (mode == "ticket" and name == "ticket"))
    ]
    at, _, key, piece = max(ordered, default=(0, -1, "clock", 0))
    return dict(milestone=key, ticket=piece, delay=fault.at - at, kind=fault.kind, span=fault.span)


def onset(times, settings, base):
    key = settings["milestone"]
    seen = 0 if key == "clock" else times.get((key, settings["ticket"]))
    if seen is None:
        return [None, None]
    when = seen + settings["delay"]
    return [seen, when if when + settings["span"] <= base.deadline else None]


def ordinary(run):
    """Pack the original native arrays without trusting a recorded verdict."""
    return [len(run.rows), len(run.events), digest(bytes(run.rows)), digest(bytes(run.events))]


def targets(seed, base):
    r = Random(seed * 1109 + 445613)
    vals = [
        r.randint(lo, hi)
        for lo, hi in (
            (5, 18),
            (3, 17),
            (0, 14),
            (0, 12),
            (800, 1280),
            (10, 30),
            (25, 64),
            (315, 494),
            (0, 8),
        )
    ]
    retuned = Case(
        lot=base.lot,
        scan=vals[0],
        bus=vals[1],
        rx=vals[2],
        tx=vals[3],
        speed=vals[4],
        brake=vals[5],
        dwell=vals[6],
        cycle=vals[7],
        offset=vals[8],
        mismatch=1,
    )
    return {
        "retuned": retuned,
        "alternate": replace(base, mismatch=1),
        "startup": replace(base, faults=(Fault("pause", 0, 80 + seed * 73 % 181),)),
    }


def qualify(baseline, observed, edited, code, expected_code, before, after, physical_same):
    if baseline:
        return "baseline"
    if observed[0] is None:
        return "unobserved"
    if observed[1] is None:
        return "late"
    if not before:
        return "no_violation"
    if code != expected_code:
        return "signature"
    if after:
        return "edit_failed"
    if edited[1] != observed[1]:
        return "edit_retimed"
    if not physical_same:
        return "motion_changed"
    return "supported"


def verify_profile(seed, src, live, prior):
    require(src["seed"] == live["seed"] == seed, "Wrong profile")
    base = Case.from_dict(src["nominal"])
    laws = targets(seed, base)
    require(laws == {k: Case.from_dict(v) for k, v in live["targets"].items()}, "Wrong target")
    trials = {
        key: (case, code, proof)
        for key, case, _, code, proof in profile(seed)
        if key[-1] in ("joint", "collapsed")
    }
    for project, method, view, index in src["calibrations"]:
        case, _, proof = trials.pop((project, method, view))
        require(not case.faults and index == proof["index"] == 0, "Missing calibration")

    # Cache at most one profile. The key includes the complete case and code.
    @lru_cache(None)
    def reference(text, job):
        tr = simulate(compile_st(text), job)
        failure = screen(tr)
        verdict = inspect(tr)
        return dict(
            log=ordinary(tr),
            symptom=failure.code if failure else "",
            bad=codes(verdict),
            home=verdict["home_ms"],
            image=digest(b"".join(bytes(row.x) for row in tr.rows)),
            first=inputs(tr) if job in laws.values() else None,
        )

    def replay(text, job, settings, observed):
        computed = onset(reference(text, job)["first"], settings, job)
        require(observed[:2] == computed, "Observation depends on future or wrong input")
        at = computed[1]
        realized = job
        if at is not None:
            addition = Fault(settings["kind"], at, settings["span"])
            realized = replace(job, faults=(*job.faults, addition))
        rerun = reference(text, realized)
        require(observed[2:] == rerun["log"], "Online and immutable replay differ")
        return rerun, realized

    rows = []
    seen = set()
    distinct = set()
    validation = 0
    for entry, record in zip(src["entries"], live["records"], strict=True):
        name = entry["project"]
        f = Fault(**entry["disturbance"])
        uid = f"{seed}-{name}-{f.kind}-{f.at}-{f.span}"
        require(entry["id"] == record["id"] == uid and uid not in seen, "ID mismatch")
        seen.add(uid)
        item = example(name)
        old, edit = item.source.read_text(), item.proposed.read_text()
        require(digest(old) == entry["source"] and digest(edit) == entry["candidate"], "Source drift")
        incident = replace(base, faults=(f,))
        first = simulate(compile_st(old), incident)
        require(
            first.fingerprint() == entry["trial"] and screen(first).code == entry["signature"],
            "Stale witness",
        )
        origins = entry["origins"]
        require(bool(origins), "Unlinked case")
        for project, method, view, index in origins:
            case, symptom, proof = trials.pop((project, method, view))
            require(
                project == name
                and incident == case
                and symptom == entry["signature"]
                and index == proof["index"] > 0
                and entry["trial"] == proof["entry_digest"]
                and entry["candidate"] == proof["candidate"],
                "Different selected disturbance",
            )
        source_times = inputs(first)
        for mode in MODES:
            rule = entry["rules"][mode]
            require(rule == expected(source_times, f, mode), "Wrong landmark selection")
            rule_id = canonical(rule)
            nominal = record[mode]["nominal"]
            require(nominal == [f.at - rule["delay"], f.at, *ordinary(first)], "Nominal control failed")
            distinct.add((old, base, rule_id))
            for family, target in laws.items():
                old_log, new_log = record[mode][family]
                distinct.update((text, target, rule_id) for text in [old, edit])
                pre = reference(old, target)
                before, realized = replay(old, target, rule, old_log)
                replay(edit, target, rule, new_log)
                fixed = reference(edit, realized)
                stable = before["log"][3] == fixed["log"][3] and before["image"] == fixed["image"]
                same = before["symptom"] == entry["signature"]
                legacy = int(same and bool(before["bad"]) and not fixed["bad"])
                if family == "alternate" and mode == "clock":
                    for _, method, view, _ in origins:
                        saved = prior[seed, name, method, view]
                        require(
                            int(saved["retained"]) == legacy
                            and saved["original_failures"] == before["bad"]
                            and saved["edit_failures"] == fixed["bad"]
                            and saved["shifted"] == before["symptom"],
                            "Original transfer result differs",
                        )
                        validation += 1
                reason = qualify(
                    pre["bad"],
                    old_log,
                    new_log,
                    before["symptom"],
                    entry["signature"],
                    before["bad"],
                    fixed["bad"],
                    name != "restart" or stable,
                )
                rows.append(
                    dict(
                        id=uid,
                        profile=seed,
                        project=name,
                        links=len(origins),
                        target=family,
                        policy=mode,
                        kind=f.kind,
                        source_ms=f.at,
                        width_ms=f.span,
                        signal=rule["milestone"],
                        ticket=rule["ticket"],
                        delay_ms=rule["delay"],
                        observed_ms=old_log[0],
                        onset_ms=old_log[1],
                        edited_onset_ms=new_log[1],
                        overlap=int(
                            bool(target.faults)
                            and old_log[1] is not None
                            and old_log[1] < target.faults[0].span
                        ),
                        baseline_failures=pre["bad"],
                        source_signature=entry["signature"],
                        target_signature=before["symptom"],
                        original_failures=before["bad"],
                        edited_failures=fixed["bad"],
                        edited_home_ms=fixed["home"],
                        unchanged_history=int(stable),
                        legacy=legacy,
                        reason=reason,
                        supported=int(reason == "supported"),
                    )
                )
    require(not trials, "Missing selected cases")
    requests = len(seen) * len(MODES) * (1 + 2 * len(FAMILIES))
    require(live["requests"] == requests and live["executions"] == len(distinct), "Reuse mismatch")
    info = reference.cache_info()
    return rows, dict(
        cases=len(seen),
        calibrations=len(src["calibrations"]),
        linked=validation,
        requests=requests,
        executed=len(distinct),
        checker_requests=info.hits + info.misses,
        checker_executed=info.misses,
        source_runs=len(seen),
    )


def verify(base, out):
    contract()
    plan = json.loads((base / "plan.json").read_text())
    require(
        plan["plan"] == PLAN and tuple(plan["policies"]) == MODES and tuple(plan["targets"]) == FAMILIES,
        "Invalid design",
    )
    with (ROOT / "results/transfer.csv").open() as f:
        prior = {(int(r["profile"]), r["project"], r["policy"], r["view"]): r for r in csv.DictReader(f)}
    implementation = digest(
        b"".join(
            (ROOT / path).read_bytes()
            for path in (
                "cellproof/triggers.py",
                "native/trigger.c",
                "native/trigger.h",
                "native/twin.c",
                "native/scan.c",
                "experiments/retime.py",
                "experiments/replay-protocol.md",
            )
        )
    )
    require(plan["implementation"] == implementation, "Changed simulation or trigger implementation")
    out.mkdir(parents=True, exist_ok=True)
    combined = []
    checks = {}
    for seed in range(1200, 1224):
        key = f"source/{seed}.json.gz"
        src = unpack(base / key)
        live = unpack(base / f"live/{seed}.json.gz")
        require(
            plan["sources"][key] == live["source"] == digest(canonical(src))
            and live["implementation"] == plan["implementation"],
            "Manifest drift",
        )
        rows, counts = verify_profile(seed, src, live, prior)
        combined.extend(rows)
        checks[seed] = counts
        print("Checked", seed, len(rows), counts["linked"], flush=True)
    totals = {k: sum(d[k] for d in checks.values()) for k in checks[1200]}
    require(
        (totals["linked"], totals["calibrations"], totals["cases"]) == (1003, 8, 840),
        "Selection changed",
    )
    with (out / "audit.csv").open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=combined[0], lineterminator="\n")
        w.writeheader()
        w.writerows(combined)
    save(
        out / "checks.json",
        dict(
            requirements=EXPECTED,
            profiles=checks,
            totals=totals,
            audit_sha256=digest((out / "audit.csv").read_bytes()),
        ),
    )
    print(totals)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--source", type=Path, default=ROOT / "out/retime")
    p.add_argument("--out", type=Path, default=ROOT / "out/retime")
    args = p.parse_args()
    verify(args.source, args.out)
