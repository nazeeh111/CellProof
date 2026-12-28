"""Exact pruning of rectangular pulses read only at input-bus sample times.

Group starts and widths by the *realized* bus reads of both programs. An
untested pulse is assigned a representative only if every sample on both
recorded paths sees the same Boolean membership in the pulse. The proof
and an independent exhaustive scan-by-scan audit accompany these results.
"""

import argparse
import csv
import gzip
import io
import json
from bisect import bisect_left
from collections import Counter
from dataclasses import replace
from itertools import pairwise
from pathlib import Path

from cellproof.cases import ROOT, Case, Fault
from cellproof.library import example
from cellproof.runtime import compile_st, digest, save, simulate
from cellproof.screen import screen
from checks.audit import contract, inspect
from checks.verify import require

GRIDS = {
    "photoeye": (1215, "beam", "glint", 2000, 1, 20),
    "communication": (1212, "network", "link", 249, 60, 100),
}
OUTPUT = ROOT / "out/pulses"


def settings(seed):
    path = ROOT / f"results/retime/live/{seed}.json.gz"
    t = json.loads(gzip.decompress(path.read_bytes()))["targets"]["retuned"]
    return Case.from_dict(t)


def clock(trace):
    """The sampler sees an ID change on the tick *after* home."""
    case = trace.case
    homes = [e.ms for e in trace.events if e.code == 5]
    if [e.id for e in trace.events if e.code == 5] != list(range(1, len(homes) + 1)):
        raise ValueError("The inferred sampling clock requires serial tickets")
    t = case.offset
    while t <= case.deadline:
        yield t
        ticket = 1 + bisect_left(homes, t)
        if ticket > len(case.lot):
            ticket = 0
        t += case.bus + ((t * 7 + ticket * 3) % 5 if case.mismatch else 0)


def rectangles(slots, start, width, last, low, high, horizon):
    """Every integer rectangle with the same marked slots, including no hit."""
    i, j = bisect_left(slots, start), bisect_left(slots, start + width)
    if i == j:
        for left, right in pairwise([-1, *slots, horizon + 1]):
            if left >= last:
                break
            for a in range(left + 1, min(last, right - low) + 1):
                for w in range(low, min(high, right - a) + 1):
                    yield a, w
        return
    left = slots[i - 1] + 1 if i else 0
    right = slots[j] if j < len(slots) else horizon + 1
    for a in range(left, min(last, slots[i]) + 1):
        for w in range(max(low, slots[j - 1] + 1 - a), min(high, right - a) + 1):
            yield a, w


def verdict(trace):
    res = inspect(trace)
    last = trace.rows[-1]
    n = len(trace.case.lot)
    found = screen(trace)
    # Isolate deadline-independent obligations. The job allowance depends
    # on the pulse duration even when two executions have identical I/O.
    terminal = bool(
        res["home_ms"]
        and not last.part
        and not last.y[0]
        and not last.y[2]
        and last.y[8] == 5
        and last.y[5:8] == [trace.case.lot.count("G"), trace.case.lot.count("R"), n]
        and len(res["deposits"]) == n
    )
    return {
        "nondeadline": sorted(set(res["failures"]) - {"A05"}),
        "terminal": terminal,
        "home_ms": res["home_ms"],
        "signature": found.code if found else "",
        "alert_ms": found.ms if found else None,
        "hash": trace.fingerprint(),
        "history": digest(bytes(trace.events)),
    }


def deadlines(record, limit):
    failed = record["nondeadline"][:]
    if not record["terminal"] or record["home_ms"] > limit:
        failed.append("A05")
    return ",".join(sorted(failed))


def sweep(base, name, kind, last, low, high, *, execute=simulate):
    if kind not in ("glint", "link") or base.faults:
        raise ValueError("Only one sampled glint or link interruption is supported")
    require(
        0 <= last and 1 <= low <= high <= 1500 and last + high <= base.deadline, "Invalid pulse domain"
    )
    require(
        digest((ROOT / "native/twin.c").read_bytes())
        == "f4decc4f307c50bde9ce6cb11b8e25f191ff3cf6526c81d2af66cd0878c5fcc2",
        "Plant changed. Recheck bus clock and all reads of the pulse before pruning.",
    )
    cfg = contract()
    setup = example(name)
    programs = [compile_st(path.read_text()) for path in (setup.source, setup.proposed)]
    assigned = {}
    classes = []
    for t in range(last + 1):
        for span in range(low, high + 1):
            if (t, span) in assigned:
                continue
            case = replace(base, faults=(Fault(kind, t, span),))
            original, edited = [execute(p, case) for p in programs]
            old = list(clock(original))
            new = list(clock(edited))
            slots = sorted(set(old) | set(new))
            members = list(rectangles(slots, t, span, last, low, high, base.deadline))
            require((t, span) in members, "Missing representative")
            uid = len(classes)
            for point in members:
                require(point not in assigned, "Overlapping classes")
                assigned[point] = uid
            observed = any(t <= s < t + span for s in old)
            visible = (
                any(row.x[2] and not row.x[3] for row in original.rows)
                if kind == "glint"
                else any(row.age > 42 for row in original.rows)
            )
            classes.append(
                dict(
                    representative=[t, span],
                    size=len(members),
                    affected_samples=[s for s in slots if t <= s < t + span],
                    original=verdict(original),
                    edited=verdict(edited),
                    original_sampled=observed,
                    original_visible=visible,
                )
            )
    require(len(assigned) == (last + 1) * (high - low + 1), "Incomplete grid")
    out = []
    for (at, width), index in sorted(assigned.items()):
        record = classes[index]
        limit = min(
            base.deadline - 1,
            cfg["useful_ms_per_piece"] * len(base.lot)
            + cfg["startup_allowance_ms"]
            + min(cfg["outage_credit_max_ms"], width),
        )
        original = record["original"]
        out.append(
            dict(
                at=at,
                width=width,
                group=index,
                sampled=int(record["original_sampled"]),
                visible=int(record["original_visible"]),
                signature=original["signature"],
                limit_ms=limit,
                violations=deadlines(original, limit),
                edited_violations=deadlines(record["edited"], limit),
            )
        )
    return out, classes


def run(out, *, execute=simulate):
    results = {}
    for tag, (seed, name, kind, last, low, high) in GRIDS.items():
        base = settings(seed)
        rows, classes = sweep(base, name, kind, last, low, high, execute=execute)
        buf = io.StringIO()
        writer = csv.DictWriter(buf, fieldnames=rows[0], lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
        out.mkdir(exist_ok=True, parents=True)
        raw = buf.getvalue().encode()
        (out / f"{tag}.csv.gz").write_bytes(gzip.compress(raw, mtime=0))
        save(
            out / f"{tag}.json",
            dict(
                profile=seed,
                program=name,
                kind=kind,
                base=base.to_dict(),
                last_start=last,
                min_width=low,
                max_width=high,
                csv_sha256=digest(raw),
                classes=classes,
            ),
            compact=True,
        )
        results[tag] = dict(
            cases=len(rows),
            representatives=len(classes),
            monitored=sum(bool(x["signature"]) for x in rows),
            violated=sum(bool(x["violations"]) for x in rows),
            edit_failures=sum(bool(x["edited_violations"]) for x in rows),
            not_sampled=sum(not x["sampled"] for x in rows),
            sample_without_visible=sum(x["sampled"] and not x["visible"] for x in rows),
            codes=dict(Counter(x["signature"] or "none" for x in rows)),
        )
        print(tag, results[tag], flush=True)
    save(out / "summary.json", results)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--out", type=Path, default=OUTPUT)
    run(cli.parse_args().out)
