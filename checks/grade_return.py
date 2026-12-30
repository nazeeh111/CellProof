"""Verify the interaction between order history and interruption timing.

The recorded order is checked in checks.window. This pass exercises every
other word at that length on the same line and at the same ticket. Each
anchor comes from the unmodified controller on that particular work order.
"""

import ctypes as c
import fcntl
import os
from dataclasses import replace
from functools import lru_cache

from cellproof.cases import KINDS, ROOT, Fault
from cellproof.runtime import Event, Int, Row, Words, digest, executable, simulate
from checks.audit import contract
from checks.grades import words
from checks.verify import require
from checks.window import assess, limits


@lru_cache(maxsize=1)
def reader():
    path = ROOT / "checks/grade_return.c"
    folder = ROOT / "build" / "return" / digest(path.read_bytes())
    folder.mkdir(parents=True, exist_ok=True)
    dest = folder / "readback.so"
    with (folder / "build.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        if not dest.exists():
            executable(
                [
                    os.getenv("CC", "cc"),
                    "-std=c11",
                    "-O2",
                    "-Wall",
                    "-Wextra",
                    "-Werror",
                    "-shared",
                    "-fPIC",
                    path,
                    "-o",
                    "readback.tmp",
                ],
                folder,
            )
            os.replace(folder / "readback.tmp", dest)
    lib = c.CDLL(str(dest))
    lib.cp_compare.argtypes = [c.c_void_p] * 5 + [Words, Words, Int, Words]
    lib.cp_compare.restype = Int
    lib.cp_accepted.argtypes = [
        Words,
        Words,
        Words,
        c.POINTER(Row),
        c.POINTER(Row),
        Int,
        c.POINTER(Event),
        c.POINTER(Event),
        Int,
        c.c_void_p,
        c.c_void_p,
    ]
    lib.cp_accepted.restype = Int
    return lib


def arguments(case, b):
    cfg = contract()
    return (Int * 13)(*case.params()), (Int * 7)(
        b["release_ms"],
        b["eligible_ms"],
        b["end_ms"],
        cfg["oldest_valid_sample_ms"],
        cfg["station_um"],
        cfg["useful_ms_per_piece"] * len(case.lot) + cfg["startup_allowance_ms"],
        cfg["outage_credit_max_ms"],
    )


def count(b):
    last = min(b["eligible_ms"], b["end_ms"] - 1)
    return sum(b["end_ms"] - t for t in range(b["release_ms"] + 1, last + 1))


def run(original, edited, case, control, ticket, b, kind):
    p, bounds = arguments(case, b)
    out = (Int * 3)()
    success = reader().cp_compare(
        original.cp_run,
        edited.cp_run,
        edited.cp_create,
        edited.cp_scan,
        edited.cp_destroy,
        p,
        bounds,
        KINDS.index(kind),
        out,
    )
    require(success in (0, 1) and out[0] > 0, "Incomplete batch replay")
    if success:
        require(out[0] == count(b) and not (out[1] or out[2]), "Incomplete return grid")
        return out[0], None
    f = Fault(kind, out[1], out[2])
    require(
        b["release_ms"] < f.at <= b["eligible_ms"] and f.at + f.span <= b["end_ms"],
        "Invalid failed placement",
    )
    job = replace(case, faults=(f,))
    evidence = assess(simulate(original, job), simulate(edited, job), edited, control, ticket)
    require(evidence["edit"] != "pass", "Native rejection did not reproduce in Python")
    return out[0], dict(job=job.to_dict(), **evidence)


def verify(original, edited, case, ticket):
    data = dict(complete=False, checked=0, first=None, orders=[])
    for lot in words(len(case.lot)):
        if lot == case.lot:
            continue
        test = replace(case, lot=lot)
        control = simulate(original, replace(test, faults=()))
        b = limits(test, control, ticket)
        row = dict(lot=lot, release_ms=b["release_ms"], eligible_ms=b["eligible_ms"], end_ms=b["end_ms"])
        data["orders"].append(row)
        for kind in ("pause", "link"):
            n, failed = run(original, edited, test, control, ticket, b, kind)
            row[kind] = n
            data["checked"] += n
            if failed:
                data["first"] = failed
                return data
    require(len(data["orders"]) == (1 << len(case.lot)) - 1, "Missing neighboring order")
    data["complete"] = True
    return data
