"""Simulate a wrong camera verdict and synthesize a period-specific ST guard.

Only the test fixture knows sample times and the injected interval. The
program sees its normal 14 inputs, including the receiver's freshness flag.
"""

import ctypes as c
import difflib
import fcntl
import os
from functools import lru_cache
from pathlib import Path

from .cases import KINDS, ROOT
from .library import example
from .runtime import Event, Int, Row, Trace, Words, compile_st, digest, executable

DESIGNS = ("restart", "edge")
RULES = ("immediate", "two", "uniform", "timed")
MAX_AGE = 42
WIDTH = 8


def intervals(period, rule="timed"):
    """Number of elapsed scan intervals between two agreeing observations."""
    if type(period) is not int or not 4 <= period <= 25 or rule not in RULES:
        raise ValueError("Invalid period or verification rule")
    if rule == "immediate":
        return 0
    if rule == "two":
        return 1
    step = 4 if rule == "uniform" else period
    return (WIDTH + MAX_AGE + step - 1) // step


def source(design):
    if design not in DESIGNS:
        raise ValueError("Unknown receipt design")
    return example(design).proposed.read_text()


def guard(design, wait):
    """Apply a narrow edit at the original inspection decision in either design."""
    if type(wait) is not int or not 0 <= wait <= 13:
        raise ValueError("Expected zero through thirteen elapsed periods")
    text = source(design)
    if wait == 0:
        return text
    location = "\nEND_VAR\n\n"
    decision, changed = (
        ("Ready := ImageOK;", "Ready := ImageOK AND Confirmed;")
        if design == "restart"
        else ("LastRest AND ImageOK AND Servo", "LastRest AND ImageOK AND Confirmed AND Servo")
    )
    if text.count(decision) != 1 or text.count(location) != 1:
        raise ValueError("Unexpected program structure")
    addition = f"""
    OpinionID, ElapsedScans : DINT;
    OpinionReject, Eligible, Confirmed : BOOL;
END_VAR

(* Wait {wait} elapsed task periods. Repeated scans can share one image. *)
Eligible := Permit AND FrameOK AND ImageOK AND Seated AND Beam
            AND NOT Busy AND (PartID > 0);
ElapsedScans := MIN(1000, ElapsedScans + 1);
IF Eligible AND ((OpinionID <> PartID) OR (OpinionReject <> ImageReject)) THEN
    OpinionID := PartID;
    OpinionReject := ImageReject;
    ElapsedScans := 0;
END_IF;
Confirmed := Eligible AND (ElapsedScans >= {wait});

"""
    return text.replace(location, addition).replace(decision, changed)


def patch(design, wait):
    path = example(design).proposed.relative_to(ROOT).as_posix()
    return "".join(
        difflib.unified_diff(
            source(design).splitlines(True),
            guard(design, wait).splitlines(True),
            "a/" + path,
            "b/" + path,
        )
    )


@lru_cache(None)
def observed_block(st):
    # Reuse the exact POU compiled for ordinary operation. Link a separate
    # harness so all earlier studies continue to use the untouched simulator.
    base = Path(compile_st(st)._name).parent
    native = ROOT / "native"
    tag = digest((native / "inspection.c").read_bytes() + (native / "inspection.h").read_bytes())[:20]
    binary = base / ("inspection-" + tag + ".so")
    with (base / "compile.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        if not binary.exists():
            executable(
                [
                    os.getenv("CC", "cc"),
                    "-std=gnu11",
                    "-O2",
                    "-fPIC",
                    "-shared",
                    "-I",
                    ROOT / ".work/matiec/lib/C",
                    "-I",
                    ".",
                    native / "scan.c",
                    native / "inspection.c",
                    "-o",
                    "inspection.tmp",
                ],
                base,
            )
            os.replace(base / "inspection.tmp", binary)
    lib = c.CDLL(str(binary))
    lib.cp_inspection.argtypes = [Words, Words, Int, c.POINTER(Row), c.POINTER(Event), Words, Int, Int]
    lib.cp_inspection.restype = Int
    return lib


def run(module, case, start=0, width=0):
    if (
        type(start) is not int
        or type(width) is not int
        or start < 0
        or width < 0
        or start + width > case.deadline
    ):
        raise ValueError("Camera interval outside the simulated job")
    params = case.params()
    plan = [v for f in case.faults for v in (KINDS.index(f.kind), f.at, f.span)]
    rows = (Row * (1 + case.deadline // case.scan))()
    log = (Event * 4096)()
    n = Int()
    count = module.cp_inspection(
        (Int * len(params))(*params),
        (Int * len(plan))(*plan),
        len(case.faults),
        rows,
        log,
        c.byref(n),
        start,
        width,
    )
    if count != len(rows):
        raise RuntimeError(f"Incomplete camera run ({count})")
    return Trace(case, rows, (Event * n.value).from_buffer_copy(log))


def observe(design, case, start=0, width=0, rule="timed"):
    wait = intervals(case.scan, rule)
    return run(observed_block(guard(design, wait)), case, start, width)


def first_verdict(trace):
    for r in trace.rows:
        x = r.x
        if x[0] and x[1] and x[2] and x[3] and not x[4] and x[5] and not x[10] and x[12] == 1:
            return r.ms - r.age, r.ms
    raise ValueError("The first completed verdict was never available")
