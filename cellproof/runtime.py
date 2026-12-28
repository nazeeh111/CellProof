"""Native build, scan ABI and evidence serialization. Python 3.10+, stdlib only."""

import ctypes as c
import fcntl
import json
import os
import subprocess
from functools import lru_cache
from hashlib import sha256
from pathlib import Path
from threading import Lock

from .cases import KINDS, ROOT

INPUTS = "permit valid beam seated moving image reject drive_ok jammed arm_ok busy receipt_reject part receipt".split()
OUTPUTS = "conveyor servo pick divert ticket good scrap booked phase".split()
PHYSICAL = "ms age part position velocity motion deposited good scrap faults".split()
EVENTS = "load seat inspect grip deposit home dry_pick moving_pick blind_pick misroute discarded suspend resume".split()
Int = c.c_int
Words = c.POINTER(Int)
Exchange = c.CFUNCTYPE(Int, c.c_void_p, Words, Words)


class Row(c.Structure):
    _fields_ = [(name, Int) for name in PHYSICAL] + [("x", Int * len(INPUTS)), ("y", Int * len(OUTPUTS))]

    def record(self):
        return [*(getattr(self, key) for key in PHYSICAL), *self.x, *self.y]


class Event(c.Structure):
    _fields_ = [(key, Int) for key in ("ms", "code", "id", "value")]

    def record(self):
        return [self.ms, EVENTS[self.code], self.id, self.value]


def digest(data):
    return sha256(data if isinstance(data, bytes) else data.encode()).hexdigest()


def canonical(obj):
    return json.dumps(obj, sort_keys=True, separators=(",", ":"))


def save(path, obj, compact=False):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text((canonical(obj) if compact else json.dumps(obj, indent=2, sort_keys=True)) + "\n")


def project(name):
    path = ROOT / "controllers" / ("Cell.st" if name == "restart" else f"specimens/{name}.st")
    return path.read_text()


def executable(args, cwd):
    result = subprocess.run(args, cwd=cwd, text=True, capture_output=True, timeout=90)
    if result.returncode:
        raise RuntimeError(result.stderr + result.stdout)


_lock = Lock()


@lru_cache(maxsize=128)
def compile_st(source):
    compiler = ROOT / "build/matiec/iec2c"
    if not compiler.is_file():
        raise RuntimeError("Build MATIEC first with python3 tools/bootstrap.py")
    lib = ROOT / ".work/matiec/lib"
    files = [ROOT / "native/scan.c", ROOT / "native/twin.c"]
    key = digest(source + "".join(p.read_text() for p in files) + digest(compiler.read_bytes()))
    base = ROOT / "build" / key
    binary = base / "controller.so"
    base.mkdir(parents=True, exist_ok=True)
    with _lock, (base / "compile.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        if not binary.is_file():
            (base / "Cell.st").write_text(source)
            executable([compiler, "-I", lib, "-T", ".", "Cell.st"], base)
            executable(
                [
                    os.getenv("CC", "cc"),
                    "-std=gnu11",
                    "-O2",
                    "-fPIC",
                    "-shared",
                    "-I",
                    lib / "C",
                    "-I",
                    ".",
                    *files,
                    "-o",
                    "controller.tmp",
                ],
                base,
            )
            os.replace(base / "controller.tmp", binary)
    module = c.CDLL(str(binary))
    module.cp_create.restype = c.c_void_p
    module.cp_destroy.argtypes = [c.c_void_p]
    module.cp_destroy.restype = None
    module.cp_scan.argtypes = [c.c_void_p, Words, Words]
    module.cp_scan.restype = None
    module.cp_run.argtypes = [Words, Words, Int, c.POINTER(Row), c.POINTER(Event), Exchange, Words]
    module.cp_run.restype = Int
    return module


class Controller:
    def __init__(self, module):
        self.module = module
        self.ptr = module.cp_create()
        if not self.ptr:
            raise MemoryError()

    def scan(self, x):
        if not self.ptr or len(x) != len(INPUTS):
            raise ValueError("Bad instance or register count")
        y = (Int * len(OUTPUTS))()
        self.module.cp_scan(self.ptr, (Int * len(INPUTS))(*x), y)
        return list(y)

    def close(self):
        if self.ptr:
            self.module.cp_destroy(self.ptr)
            self.ptr = None

    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.close()


class Trace:
    def __init__(self, case, rows, events):
        self.case = case
        self.rows = rows
        self.events = events

    def export(self):
        return dict(
            case=self.case.to_dict(),
            fields=PHYSICAL + ["in." + n for n in INPUTS] + ["out." + n for n in OUTPUTS],
            rows=[r.record() for r in self.rows],
            events=[e.record() for e in self.events],
        )

    def fingerprint(self):
        return digest(canonical(self.export()))


def simulate(module, case, exchange=None):
    """The optional exchange function moves every scan across loopback."""
    rows = (Row * (1 + case.deadline // case.scan))()
    events = (Event * 4096)()
    params = case.params()
    schedule = [n for f in case.faults for n in (KINDS.index(f.kind), f.at, f.span)]
    ne = Int()
    n = module.cp_run(
        (Int * len(params))(*params),
        (Int * len(schedule))(*schedule),
        len(case.faults),
        rows,
        events,
        Exchange(exchange) if exchange else Exchange(),
        c.byref(ne),
    )
    if n != len(rows):
        raise RuntimeError(f"Incomplete native replay ({n})")
    # Detach the small log from the fixed-capacity C allocation.
    return Trace(case, rows, (Event * ne.value).from_buffer_copy(events))
