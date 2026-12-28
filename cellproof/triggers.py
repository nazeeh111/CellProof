"""Turn a timed disturbance into a rule over the PLC's observable input history."""

import ctypes as c
import fcntl
import os
from dataclasses import asdict, dataclass, replace
from functools import lru_cache
from pathlib import Path

from .cases import KINDS, ROOT, Case, Fault
from .runtime import Event, Int, Row, Trace, Words, compile_st, digest, executable

MILESTONES = ("clock", "ticket", "moving", "seated", "stopped", "inspected", "busy", "receipt")
POLICIES = ("clock", "ticket", "milestone")


@dataclass(frozen=True)
class Rule:
    kind: str
    span: int
    milestone: str
    ticket: int
    delay: int

    def __post_init__(self):
        if self.milestone not in MILESTONES:
            raise ValueError("Unknown milestone")
        if type(self.ticket) is not int or not 0 <= self.ticket <= 6:
            raise ValueError("Invalid ticket")
        if (self.milestone == "clock") != (self.ticket == 0):
            raise ValueError("Sensor milestones require a positive ticket")
        Fault(self.kind, self.delay, self.span)
        if self.delay + self.span > 9450 or (self.ticket and not self.delay):
            raise ValueError("A sensor trigger must act strictly after its observation")

    def to_dict(self):
        return asdict(self)


@dataclass(frozen=True)
class Playback:
    run: Trace
    observed: int | None
    onset: int | None

    @property
    def status(self):
        if self.observed is None:
            return "unobserved"
        return "late" if self.onset is None else "fired"


def marks(x):
    """Priority increases within a scan. Only ticketed, fresh enabled inputs."""
    if not (x[0] and x[1]):
        return
    if x[12]:
        for key, yes in (
            ("ticket", True),
            ("moving", x[4]),
            ("seated", x[3]),
            ("stopped", x[3] and not x[4]),
            ("inspected", x[3] and x[5]),
            ("busy", x[10]),
        ):
            if yes:
                yield key, x[12]
    if x[13]:
        yield "receipt", x[13]


def learn(inputs, disturbance, policy="milestone"):
    """Read a timed iterator of input words. Do not consume the source suffix."""
    if policy not in POLICIES:
        raise ValueError("Unknown selection rule")
    key, ticket, stamp = "clock", 0, 0
    seen = set()
    if policy != "clock":
        for t, x in inputs:
            if t >= disturbance.at:
                raise ValueError("Source prefix must end strictly before the selected fault")
            for mark in marks(x):
                if mark in seen or (policy == "ticket" and mark[0] != "ticket"):
                    continue
                seen.add(mark)
                key, ticket = mark
                stamp = t
    return Rule(disturbance.kind, disturbance.span, key, ticket, disturbance.at - stamp)


def learn_from(trace, policy="milestone"):
    if len(trace.case.faults) != 1:
        raise ValueError("Learn from a single disturbance")
    (fault,) = trace.case.faults
    n = (fault.at + trace.case.scan - 1) // trace.case.scan
    return learn(((r.ms, r.x) for r in trace.rows[:n]), fault, policy)


@lru_cache(None)
def engine(source):
    """Rebuild the native observer over the same MATIEC output and unmodified twin."""
    base = Path(compile_st(source)._name).parent
    native = ROOT / "native"
    tag = digest((native / "trigger.c").read_bytes() + (native / "trigger.h").read_bytes())[:20]
    binary = base / ("observe-" + tag + ".so")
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
                    native / "trigger.c",
                    "-o",
                    "observe.tmp",
                ],
                base,
            )
            os.replace(base / "observe.tmp", binary)
    lib = c.CDLL(str(binary))
    lib.cp_observe.argtypes = [Words, Words, Int, c.POINTER(Row), c.POINTER(Event), Words, Words]
    lib.cp_observe.restype = Int
    return lib


def play(module, background: Case, rule: Rule):
    """Install one future trigger. No prior run of this target is needed."""
    if len(background.faults) >= 8:
        raise ValueError("No room for another disturbance")
    params = background.params()
    plan = [v for f in background.faults for v in (KINDS.index(f.kind), f.at, f.span)]
    plan.extend((KINDS.index(rule.kind), background.deadline + 1, rule.span))
    trigger = (Int * 5)(MILESTONES.index(rule.milestone), rule.ticket, rule.delay, -1, -1)
    rows = (Row * (1 + background.deadline // background.scan))()
    changes = (Event * 4096)()
    count = Int()
    nr = module.cp_observe(
        (Int * len(params))(*params),
        (Int * len(plan))(*plan),
        len(background.faults),
        rows,
        changes,
        c.byref(count),
        trigger,
    )
    if nr != len(rows):
        raise RuntimeError(f"Incomplete reactive trace ({nr})")
    hit, onset = (v if v >= 0 else None for v in trigger[3:5])
    case = background
    if onset is not None:
        f = Fault(rule.kind, onset, rule.span)
        case = replace(background, faults=(*background.faults, f))
    events = (Event * count.value).from_buffer_copy(changes)
    return Playback(Trace(case, rows, events), hit, onset)
