"""Expand each pulse class and exhaustively compare every simulated scan and event.

Independent of the pruning routine. The raw disturbance bit is reconstructed
on each logged scan. Every other word must exactly match a fresh simulation.
"""

import argparse
import csv
import gzip
import json
from collections import Counter
from dataclasses import replace
from pathlib import Path

from cellproof.cases import KINDS, ROOT, Case, Fault
from cellproof.library import example
from cellproof.runtime import Row, Trace, compile_st, digest, save, simulate
from cellproof.screen import screen
from checks.audit import contract, inspect
from checks.verify import require


def samples(t):
    """Walk the clock at millisecond resolution, updating ID only after a return."""
    nxt = t.case.offset
    part = 1
    returns = {e.ms: e.id for e in t.events if e.code == 5}
    for ms in range(t.case.deadline + 1):
        if ms == nxt:
            yield ms
            nxt += t.case.bus
            if t.case.mismatch:
                nxt += (7 * ms + 3 * part) % 5
        if ms in returns:
            part = returns[ms] + 1 if returns[ms] < len(t.case.lot) else 0


def control(execute=simulate):
    # A pause reaches the permit directly. Two pulses with no input-bus
    # sample can have opposite effects, so the same pruning would be unsound.
    m = compile_st(example("restart").source.read_text())
    runs = [execute(m, Case(faults=(Fault("pause", ms, 1),))) for ms in (999, 1000)]
    for run in runs:
        require(run.case.faults[0].at not in set(samples(run)), "Unexpected bus hit")
    result = [inspect(t)["passed"] for t in runs]
    require(result == [True, False], "Direct-input negative control failed")
    return {"starts_ms": [999, 1000], "sampled": [False, False], "passed": result}


def fixtures(doc, modules, job, execute=simulate):
    traces = []
    for group in doc["classes"]:
        at, width = group["representative"]
        case = replace(job, faults=(Fault(doc["kind"], at, width),))
        pair = []
        times = set()
        for program, label in zip(modules, ("original", "edited"), strict=True):
            run = execute(program, case)
            ref = group[label]
            result = inspect(run)
            issue = screen(run)
            require(
                run.fingerprint() == ref["hash"] and digest(bytes(run.events)) == ref["history"],
                "Representative changed",
            )
            require(
                (issue.code if issue else "") == ref["signature"]
                and (issue.ms if issue else None) == ref["alert_ms"],
                "Wrong signature",
            )
            require(
                sorted(set(result["failures"]) - {"A05"}) == ref["nondeadline"]
                and result["home_ms"] == ref["home_ms"],
                "Wrong contract status",
            )
            status = {width: ",".join(sorted(result["failures"]))}
            # Recompute A05 at both allowed extremes, including any terminal
            # issue that cannot be fixed by extra time. The plant is not run
            # here. Each actual trajectory is checked below.
            for w in (doc["min_width"], doc["max_width"]):
                fixture = replace(job, faults=(Fault(doc["kind"], at, w),))
                decision = inspect(Trace(fixture, run.rows, run.events))
                status[w] = ",".join(sorted(decision["failures"]))
            hits = {s for s in samples(run) if at <= s < at + width}
            times.update(hits)
            if label == "original":
                require(bool(hits) == group["original_sampled"], "Wrong read count")
                visible = (
                    any(row.x[2] and not row.x[3] for row in run.rows)
                    if doc["kind"] == "glint"
                    else any(row.age > 42 for row in run.rows)
                )
                require(visible == group["original_visible"], "Visibility mismatch")
            for r in run.rows:
                r.faults = 0
            pair.append((bytearray(run.rows), bytes(run.events), status))
        require(sorted(times) == group["affected_samples"], "Clock mismatch")
        traces.append(pair)
    return traces


def verify_grid(source, tag, domain, *, build=simulate, execute=simulate):
    seed, name, kind, last, low, high = domain
    doc = json.loads((source / f"{tag}.json").read_text())
    raw = gzip.decompress((source / f"{tag}.csv.gz").read_bytes())
    require(digest(raw) == doc["csv_sha256"], "Grid bytes differ")
    require(
        [doc[k] for k in ("profile", "program", "kind", "last_start", "min_width", "max_width")]
        == list(domain),
        "Wrong grid",
    )
    live = json.loads(gzip.decompress((ROOT / f"results/retime/live/{seed}.json.gz").read_bytes()))
    require(doc["base"] == live["targets"]["retuned"], "Different plant")
    job = Case.from_dict(doc["base"])
    item = example(name)
    modules = [compile_st(p.read_text()) for p in (item.source, item.proposed)]
    prior = fixtures(doc, modules, job, build)
    cfg = contract()
    counts = Counter()
    scanned = events = ok = 0
    for i, row in enumerate(csv.DictReader(raw.decode().splitlines())):
        at, width, g = map(int, (row["at"], row["width"], row["group"]))
        require(
            (at, width) == (i // (high - low + 1), low + i % (high - low + 1)) and 0 <= g < len(prior),
            "Grid gap",
        )
        counts[g] += 1
        case = replace(job, faults=(Fault(kind, at, width),))
        allowance = cfg["useful_ms_per_piece"] * len(job.lot) + cfg["startup_allowance_ms"]
        require(
            int(row["limit_ms"])
            == min(job.deadline - 1, allowance + min(width, cfg["outage_credit_max_ms"])),
            "Width-dependent deadline",
        )
        meta = doc["classes"][g]
        require(
            row["signature"] == meta["original"]["signature"]
            and int(row["visible"]) == meta["original_visible"]
            and int(row["sampled"]) == meta["original_sampled"],
            "Incorrect observation",
        )
        for program, (flat, history, status), key in zip(
            modules, prior[g], ("violations", "edited_violations"), strict=True
        ):
            actual = execute(program, case)
            # Recreate only the marker, never a sensor, decision or physical word.
            expected = flat.copy()
            ints = memoryview(expected).cast("i")
            for ms in range(at, at + width):
                if ms % case.scan == 0:
                    ints[(ms // case.scan) * 33 + Row.faults.offset // 4] = 1 << KINDS.index(kind)
            require(
                bytes(actual.rows) == expected and bytes(actual.events) == history,
                f"{tag} differs at {at} ms, width {width}, {key}",
            )
            if width in status:
                verdict = status[width]
            elif status[low] == status[high]:
                verdict = status[low]
            else:
                verdict = ",".join(sorted(inspect(actual)["failures"]))
            require(row[key] == verdict, "Incorrect obligation transfer")
            scanned += len(actual.rows)
            events += len(actual.events)
            ok += 1
    require(
        [counts[k] for k in range(len(prior))] == [c["size"] for c in doc["classes"]],
        "Class size mismatch",
    )
    require(ok == 2 * (last + 1) * (high - low + 1), "Incomplete exhaustive audit")
    return dict(
        program_executions=ok,
        scans=scanned,
        events=events,
        classes=len(prior),
        matching=ok,
        data_sha256=digest(raw),
    )


def verify(source, *, build=simulate, execute=simulate, negative=simulate):
    result = {"direct_permit_control": control(negative)}
    for tag, domain in [
        ("photoeye", (1215, "beam", "glint", 2000, 1, 20)),
        ("communication", (1212, "network", "link", 249, 60, 100)),
    ]:
        result[tag] = verify_grid(source, tag, domain, build=build, execute=execute)
        print(tag, result[tag], flush=True)
    return result


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--source", type=Path, default=ROOT / "out/pulses")
    cli.add_argument("--out", type=Path, default=ROOT / "out/pulses/verified.json")
    args = cli.parse_args()
    save(args.out, verify(args.source))
