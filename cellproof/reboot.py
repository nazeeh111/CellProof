"""Native restart experiments. Storage is separate from the 14-field process image."""

import ctypes as c
import fcntl
import os
from functools import lru_cache
from pathlib import Path

from .cases import KINDS, ROOT
from .retention import POLICIES, program
from .runtime import Event, Int, Row, Trace, Words, compile_st, digest, executable


@lru_cache(None)
def build(text, coded):
    base = Path(compile_st(text)._name).parent
    native = ROOT / "native"
    tag = digest(str(coded) + "".join((native / f).read_text() for f in ("reboot.c", "reboot.h")))[:20]
    binary = base / ("reboot-" + tag + ".so")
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
                    *(["-DCP_HAS_MARK"] if coded else []),
                    "-I",
                    ROOT / ".work/matiec/lib/C",
                    "-I",
                    ".",
                    native / "reboot.c",
                    "-o",
                    "reboot.tmp",
                ],
                base,
            )
            os.replace(base / "reboot.tmp", binary)
    lib = c.CDLL(str(binary))
    for name, restype, args in (
        ("cp_create", c.c_void_p, []),
        ("cp_scan", None, [c.c_void_p, Words, Words]),
        ("cp_destroy", None, [c.c_void_p]),
        ("cp_load", None, [c.c_void_p, Words, Int]),
        ("cp_read", Int, [c.c_void_p]),
        ("cp_cuts", Int, [c.POINTER(Row), Int, Int, Words, Words]),
        (
            "cp_restart",
            Int,
            [Words, Words, Int, c.POINTER(Row), c.POINTER(Event), Words, Int, Words, Words],
        ),
    ):
        fn = getattr(lib, name)
        fn.argtypes = args
        fn.restype = restype
    return lib


@lru_cache(None)
def module(policy):
    return build(program(policy), POLICIES.index(policy) >= 3)


def boundaries(job, cuts):
    times = list(cuts)
    if any(type(t) is not int or t <= 0 or t > job.deadline or t % job.scan for t in times):
        raise ValueError("Cuts must be positive scan times in the job")
    if sorted(set(times)) != times:
        raise ValueError("Duplicate or out-of-order restart")
    mask = (Int * (1 + job.deadline // job.scan))()
    for t in times:
        mask[t // job.scan] = 1
    return mask


def replay(job, policy, cuts, *, lib=None):
    """Run the plant continuously, recreating the actual function block at each cut."""
    if lib is None:
        lib = module(policy)
    mask = boundaries(job, cuts)
    duration = len(mask)
    rows = (Row * duration)()
    events = (Event * 4096)()
    ne = Int()
    tokens = (Int * duration)()
    p = job.params()
    faults = [v for f in job.faults for v in (KINDS.index(f.kind), f.at, f.span)]
    result = lib.cp_restart(
        (Int * len(p))(*p),
        (Int * len(faults))(*faults),
        len(job.faults),
        rows,
        events,
        c.byref(ne),
        POLICIES.index(policy),
        mask,
        tokens,
    )
    if result != duration:
        raise ValueError(f"Controller restart failed at runtime ({result})")
    return Trace(job, rows, (Event * ne.value).from_buffer_copy(events)), tokens


def probes(trace, policy):
    n = len(trace.rows)
    masks = (Int * n)()
    tokens = (Int * n)()
    result = module(policy).cp_cuts(trace.rows, n, POLICIES.index(policy), masks, tokens)
    if result != n:
        raise ValueError(f"Restart probe failed or mismatched reference tape ({result})")
    return masks, tokens
