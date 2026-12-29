"""Replay a cold-restart panel from the command changes in each raw record.

The original audit makes each pass/fail decision. The simulator is shared,
but this decoder, input reconstruction and restart fixture are separate.
"""

import argparse
import csv
import ctypes as c
import fcntl
import gzip
import io
import json
import os
from collections import Counter
from functools import lru_cache
from itertools import product
from pathlib import Path

from cellproof.cases import KINDS, ROOT, Case
from cellproof.runtime import Event, Int, Row, Trace, Words, compile_st, digest, executable, save
from checks.audit import EXPECTED, inspect
from checks.challenges import paired
from checks.receipts import reconcile
from checks.verify import require

MODES = ("volatile", "totals_first", "ticket_first", "blind", "number", "tray", "late", "truncated")
INTACT = MODES[3:6]
ORIGINAL = ROOT / "evidence/incidents/restart/proposed.st"
SOURCES = ROOT / "controllers/restart"


def file_for(name):
    return ORIGINAL if name in MODES[:3] else SOURCES / ((name if name in INTACT else "tray") + ".st")


@lru_cache(None)
def load(file):
    base = Path(compile_st(file.read_text())._name).parent
    fixture = ROOT / "checks/restart_readback.c"
    binary = base / ("readback-" + digest(fixture.read_bytes())[:18] + ".so")
    with (base / "compile.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        if not binary.exists():
            opts = ["-DHAS_TOKEN"] if file != ORIGINAL else []
            executable(
                [
                    os.getenv("CC", "cc"),
                    "-O2",
                    "-std=gnu11",
                    "-fPIC",
                    "-shared",
                    *opts,
                    "-I",
                    ROOT / ".work/matiec/lib/C",
                    "-I",
                    ".",
                    fixture,
                    "-o",
                    "readback.tmp",
                ],
                base,
            )
            os.replace(base / "readback.tmp", binary)
    lib = c.CDLL(str(binary))
    lib.play_commands.argtypes = [Words, Words, Int, c.POINTER(Row), c.POINTER(Event), Words, Words, Int]
    lib.play_commands.restype = Int
    lib.check_commands.argtypes = [c.POINTER(Row), Int, Int, Int, Words, Words]
    lib.check_commands.restype = Int
    return lib


def expand(points, n, width=1):
    require(type(points) is list and 0 < len(points) <= n, "Bad change count")
    flat = []
    stop = 0
    previous = None
    for i, item in enumerate(points):
        require(type(item) is list and len(item) == 2, "Bad change record")
        at, value = item
        require(type(at) is int and at == stop, "Out-of-order changes")
        following = points[i + 1][0] if i + 1 < len(points) else n
        require(type(following) is int and at < following <= n, "Invalid range")
        block = [value] if width == 1 else value
        require(
            type(block) is list
            and len(block) == width
            and all(type(v) is int and 0 <= v <= 63 for v in block),
            "Bad value",
        )
        if width == 9:
            require(
                max(block[:4]) <= 1 and block[4] <= 6 and block[7] <= 6 and block[8] <= 5,
                "Bad PLC field",
            )
        require(block != previous, "Redundant change")
        previous = block
        stop = following
        flat.extend(block * (stop - at))
    return (Int * (width * n))(*flat)


def drive(job, commands):
    n = 1 + job.deadline // job.scan
    recorded = expand(commands, n, 9)
    params = job.params()
    plan = [v for f in job.faults for v in (KINDS.index(f.kind), f.at, f.span)]
    count = Int()
    rows = (Row * n)()
    events = (Event * 4096)()
    k = load(ORIGINAL).play_commands(
        (Int * len(params))(*params),
        (Int * len(plan))(*plan),
        len(job.faults),
        rows,
        events,
        c.byref(count),
        recorded,
        n,
    )
    require(k == n and 0 <= count.value <= 4096, "Incomplete open-loop rebuild")
    return Trace(job, rows, (Event * count.value).from_buffer_copy(events))


def reconstruct(job, entry):
    require(entry["count"] == 1 + job.deadline // job.scan, "Short tape")
    trace = drive(job, entry["outputs"])
    require(
        digest(bytes(trace.rows)) == entry["rows"] and digest(bytes(trace.events)) == entry["events"],
        "Plant history differs",
    )
    return trace


def check_program(trace, mode, cut, marks, probe=None):
    n = len(trace.rows)
    words = (Int * n)()
    masks = (Int * n)()
    k = load(file_for(mode)).check_commands(trace.rows, n, MODES.index(mode), cut, words, masks)
    require(k == n, f"Controller mismatch on scan {k}")
    require(words[:] == expand(marks, n)[:], "Incorrect retained history")
    if cut == 0:
        require(masks[:] == expand(probe, n)[:], "Boundary probes disagree")
    return masks


def cases(panel, seed):
    if panel == "reserved":
        return dict(paired(seed, 24))
    from dataclasses import replace

    templates = json.loads((ROOT / "results/recovery/summary.json").read_text())["schedules"]
    jobs = {}
    for law in (0, 1):
        template = Case.from_dict(templates[f"restart/{law}/receipt"]["template"])
        for n in range(1, 7):
            for parts in product("GR", repeat=n):
                lot = "".join(parts)
                jobs[f"{law}/{lot}/plain"] = Case(lot=lot, mismatch=law)
                jobs[f"{law}/{lot}/disturbed"] = replace(
                    template, lot=lot, faults=template.faults[: n + 2]
                )
    return jobs


def assess(t):
    contract = inspect(t)
    ledger = reconcile(t)
    require(not ledger["misrouted"], "Unexpected misroute in restart study")
    onset = contract["failures"].get("A04", {}).get("ms")
    require(
        ledger["first_mismatch"] == ({"credit": onset} if onset is not None else {}),
        "Receipt audit disagrees",
    )
    end = t.rows[-1]
    actual = [t.case.lot.count("G"), t.case.lot.count("R")]
    return dict(
        passed=int(contract["passed"]),
        failure=" ".join(sorted(contract["failures"])),
        error_ms=onset,
        home_ms=contract["home_ms"],
        limit_ms=contract["limit_ms"],
        deposits=ledger["deposits"],
        final_match=int(end.y[5:7] == actual),
        final_good=end.y[5],
        final_reject=end.y[6],
        booked=end.y[7],
    )


def audit(doc, job):
    require(Case.from_dict(doc["case"]) == job, "Unpaired or changed job")
    ref = reconstruct(job, doc["baseline"])
    baseline = assess(ref)
    n = len(ref.rows)
    last = 0
    for r in ref.rows:
        require(r.x[13] - last in (0, 1), "More than one unseen credit")
        last = r.y[7]
    require(last == len(job.lot), "Missing final ticket in reference")
    if doc["key"].endswith("/disturbed"):
        for i, f in enumerate(job.faults[2:], 1):
            first = next(r for r in ref.rows if r.x[1] and r.x[13] == i)
            require(first.ms == f.at and not first.x[0], "Missed interruption")
    target = next(i for i, r in enumerate(ref.rows) if r.y[7] == len(job.lot)) + 1
    require(doc["cut_ms"] == target * job.scan, "Changed selected cut")
    require(set(doc["runs"]) == set(MODES), "Missing controller")
    baseline_key = (doc["baseline"]["rows"], doc["baseline"]["events"])
    for mode in MODES:
        d = doc["runs"][mode]
        mask = check_program(ref, mode, 0, d["reference_marks"], d["probe"])
        differences = Counter(mask)
        require(not mask[0], "Unexpected initial cut")
        if mode in INTACT:
            require(differences == {0: n}, "Decoder failed at an individual cut")
        for tag, trigger in (("once", target), ("every", -1)):
            record = d[tag]
            key = (record["rows"], record["events"])
            # Reuse a reconstructed identical trace only after matching its
            # full command stream as well as both history digests.
            if key != baseline_key or record["outputs"] != doc["baseline"]["outputs"]:
                t = reconstruct(job, record)
                verdict = assess(t)
            else:
                require(record["count"] == n, "Truncated repeated tape")
                t, verdict = ref, baseline
            check_program(t, mode, trigger, record["marks"])
            same = bytes(t.rows) == bytes(ref.rows) and bytes(t.events) == bytes(ref.events)
            if mode in INTACT:
                require(same and baseline == verdict, "An intact decoder changed the job")
            yield dict(
                key=doc["key"],
                mode=mode,
                schedule=tag,
                reference_pass=baseline["passed"],
                same=int(same),
                scans=n,
                cut_ms=doc["cut_ms"] if tag == "once" else None,
                **verdict,
                credit_probes=sum(v for k, v in differences.items() if k & 1),
                motion_probes=sum(v for k, v in differences.items() if k & 2),
                marker_probes=sum(v for k, v in differences.items() if k & 4),
            )


def total(rows):
    one = [r for r in rows if r["schedule"] == "once"]
    result = dict(
        jobs=len(one) // len(MODES),
        closed_loops=len(rows),
        scans=sum(r["scans"] for r in rows),
        by_mode={},
    )
    for mode in MODES:
        probes = [r for r in one if r["mode"] == mode]
        block = dict(
            boundaries=sum(r["scans"] - 1 for r in probes),
            credit_errors=sum(r["credit_probes"] for r in probes),
            motion_differences=sum(r["motion_probes"] for r in probes),
            symbol_differences=sum(r["marker_probes"] for r in probes),
        )
        for tag in ("once", "every"):
            group = [r for r in rows if r["mode"] == mode and r["schedule"] == tag]
            block[tag] = dict(
                passed=sum(r["passed"] for r in group),
                same=sum(r["same"] for r in group),
                reference_failures=sum(1 - r["reference_pass"] for r in group),
                new_failures=sum(r["reference_pass"] and not r["passed"] for r in group),
                hidden=sum(r["final_match"] and not r["passed"] for r in group),
                rules=dict(Counter(r["failure"] or "pass" for r in group)),
            )
        result["by_mode"][mode] = block
    return result


def review(folder, out):
    source = json.loads((folder / "inputs.json").read_text())
    require(
        source["programs"] == {m: digest(file_for(m).read_bytes()) for m in MODES},
        "Program digest changed",
    )
    require(source["pilots"] == 12 and source["rounds"] == 24, "Wrong panel dimensions")
    report = dict(seed=source["seed"], requirements=EXPECTED)
    out.mkdir(parents=True, exist_ok=True)
    for name in ("primary", "reserved"):
        expected = cases(name, source["seed"])
        require(len(expected) == source[name], "Mismatched job count")
        rows = []
        with gzip.open(folder / (name + ".jsonl.gz"), "rt") as f:
            for j, line in enumerate(f, 1):
                item = json.loads(line)
                key = item["key"]
                require(key in expected, "Duplicate or unknown job")
                rows.extend(audit(item, expected.pop(key)))
                if j % 25 == 0:
                    print("Verified", name, j, flush=True)
        require(not expected, "Missing job")
        stream = io.StringIO()
        writer = csv.DictWriter(stream, fieldnames=rows[0].keys(), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
        plain = stream.getvalue().encode()
        (out / (name + ".csv.gz")).write_bytes(gzip.compress(plain, mtime=0))
        report[name] = dict(
            **total(rows),
            audit_sha256=digest(plain),
            raw_sha256=digest(gzip.decompress((folder / (name + ".jsonl.gz")).read_bytes())),
        )
    save(out / "summary.json", report)
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, default=ROOT / "results/restarts")
    parser.add_argument("--out", type=Path, default=ROOT / "out/restart-review")
    args = parser.parse_args()
    result = review(args.source, args.out)
    for name in ("primary", "reserved"):
        print(
            name,
            [
                (k, d["credit_errors"], d["once"]["passed"], d["every"]["passed"])
                for k, d in result[name]["by_mode"].items()
            ],
        )
