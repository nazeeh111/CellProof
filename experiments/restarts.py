"""Collect a cold-restart panel before running the separate acceptance checker."""

import argparse
import gzip
import sys
from itertools import product
from pathlib import Path

from cellproof.cases import ROOT, Case, Fault
from cellproof.reboot import probes, replay
from cellproof.retention import BASE, CODECS, POLICIES, diff, program, source
from cellproof.runtime import canonical, compile_st, digest, save, simulate


def validate_sources():
    for name in CODECS:
        base = ROOT / "controllers/restart"
        if (base / f"{name}.st").read_text() != source(name) or (
            base / f"{name}.patch"
        ).read_text() != diff(name):
            raise ValueError("Change to frozen restart source or patch")
    if sys.byteorder != "little":
        raise ValueError("The archive uses little-endian 32-bit history digests")


def placements(module, law):
    case = Case((Fault("wedge", 100, 85), Fault("reorder", 350, 105)), lot="GRGRGR", mismatch=law)
    for id in range(1, 7):
        t = simulate(module, case)
        at = next(r.ms for r in t.rows if r.x[1] and r.x[13] == id)
        case = Case(case.faults + (Fault("pause", at, 1),), lot=case.lot, mismatch=law)
    return case.faults


def scheduled(module):
    for alt in (0, 1):
        interruptions = placements(module, alt)
        for n in range(1, 7):
            for seq in product("GR", repeat=n):
                for tag, events in (("plain", ()), ("disturbed", interruptions[: 2 + n])):
                    lot = "".join(seq)
                    yield f"{alt}/{lot}/{tag}", Case(events, lot=lot, mismatch=alt)


def changes(values):
    return [[i, x] for i, x in enumerate(values) if not i or x != values[i - 1]]


def record(t):
    return dict(
        rows=digest(bytes(t.rows)),
        events=digest(bytes(t.events)),
        count=len(t.rows),
        outputs=[[i, r.y[:]] for i, r in enumerate(t.rows) if not i or r.y[:] != t.rows[i - 1].y[:]],
    )


def experiment(ref, job):
    t = simulate(ref, job)
    row = next((r for r in reversed(t.rows) if r.x[0] and r.x[1] and r.x[13]), None)
    if row is None:
        raise ValueError("Reference did not receive any tickets")
    # The cut is after the first credit of the last ticket, including a
    # delayed credit when the sample arrived during a permit interruption.
    first = next(r.ms for r in t.rows if r.y[7] == row.x[13])
    at = first + job.scan
    if at > job.deadline:
        raise ValueError("Selected boundary outside the trace")
    runs = {}
    for mode in POLICIES:
        masks, clean = probes(t, mode)
        trials = dict(probe=changes(masks), reference_marks=changes(clean))
        for label, cuts in (("once", [at]), ("every", range(job.scan, job.deadline + 1, job.scan))):
            actual, words = replay(job, mode, cuts)
            trials[label] = dict(**record(actual), marks=changes(words))
        runs[mode] = trials
    return dict(case=job.to_dict(), cut_ms=at, baseline=record(t), runs=runs)


def write(dest, panel, jobs, ref):
    with (dest / (panel + ".jsonl.gz")).open("xb") as raw:
        with gzip.GzipFile(fileobj=raw, filename="", mode="wb", mtime=0) as stream:
            count = 0
            for key, case in jobs:
                stream.write((canonical(dict(key=key, **experiment(ref, case))) + "\n").encode())
                count += 1
                if count % 50 == 0:
                    print(panel, count, key, flush=True)
    return count


def run(dest, seed):
    validate_sources()
    if dest.exists() and any(dest.iterdir()):
        raise ValueError("Choose a new panel directory")
    dest.mkdir(parents=True, exist_ok=True)
    ref = compile_st(BASE.read_text())
    data = dict(
        programs={name: digest(program(name)) for name in POLICIES}, seed=seed, rounds=24, pilots=12
    )
    save(dest / "inputs.json", data)
    data["primary"] = write(dest, "primary", scheduled(ref), ref)
    # The holdout generator is used only here after source validation.
    from checks.challenges import paired

    data["reserved"] = write(dest, "reserved", paired(seed, data["rounds"]), ref)
    if (data["primary"], data["reserved"]) != (504, 396):
        raise ValueError("Incomplete panel")
    save(dest / "inputs.json", data)
    print(data["primary"], "main orders,", data["reserved"], "reserved orders")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--out", required=True, type=Path)
    cli.add_argument("--seed", type=int, required=True)
    opts = cli.parse_args()
    run(opts.out, opts.seed)
