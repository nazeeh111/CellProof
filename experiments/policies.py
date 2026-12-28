"""Four black-box disturbance schedulers. None receives a specimen identifier."""

import os
import re
import subprocess
from collections import Counter
from dataclasses import replace
from math import log, sqrt
from random import Random

from cellproof.cases import TRAIN, Case, Fault

METHODS = ("conventional", "coverage", "symbolic", "adaptive")
VIEWS = ("joint", "synchronous", "fixed_scan", "nominal_motion", "collapsed")
BUDGET = 14
FEATURES = (
    "paused",
    "convey",
    "wait",
    "request",
    "carry",
    "idle",
    "no image",
    "sample age 0-9",
    "age 10-24",
    "age 25-42",
    "expired",
    "in transit",
    "at stop",
    "coasting at nest",
    "early eye",
    "eye missed",
    "camera waiting",
    "good ready",
    "reject ready",
    "busy without arm",
    "jam switch",
    "retained receipt",
    "credit matches",
    "busy pause",
    "reject delivered",
    "good delivered",
    "resume busy",
    "multiple deposits",
    "fault during motion",
    "stale motion",
    "bad pickup",
    "count ahead",
    *TRAIN,
)


def profile(seed):
    r = Random(seed * 65537)
    return Case(
        scan=r.randint(5, 18),
        bus=r.randint(3, 17),
        rx=r.randint(0, 14),
        tx=r.randint(0, 12),
        speed=r.randint(760, 1320),
        brake=r.randint(6, 22),
        dwell=r.randint(24, 62),
        cycle=r.randint(300, 475),
        offset=r.randint(0, 8),
        lot=r.choice(("GRG", "RGR", "GGR", "RGG")),
    )


def view(c, name):
    if name not in VIEWS:
        raise ValueError(name)
    if name in ("nominal_motion", "collapsed"):
        c = replace(c, speed=1000, brake=8, dwell=32, cycle=360)
    if name in ("fixed_scan", "collapsed"):
        c = replace(c, scan=10)
    if name in ("synchronous", "collapsed"):
        c = replace(c, rx=0, tx=0, bus=c.scan, offset=0)
    return c


def features(trace):
    """Named observer states, not ST branch or source coverage."""
    found = set()
    previous = True
    for row in trace.rows:
        x = row.x
        y = row.y
        found.add(y[8])
        age = row.age
        found.add(6 if age < 0 else 7 if age < 10 else 8 if age < 25 else 9 if age <= 42 else 10)
        if 0 < row.position < 240000:
            found.add(11)
        if x[3]:
            found.add(12)
            if x[4]:
                found.add(13)
            if not x[2]:
                found.add(15)
            if not x[5]:
                found.add(16)
            else:
                found.add(17 + x[6])
        elif x[2]:
            found.add(14)
        if x[10] and not x[9]:
            found.add(19)
        if x[8]:
            found.add(20)
        if x[13]:
            found.add(21)
            if y[7] == x[13]:
                found.add(22)
        if not x[0] and x[10]:
            found.add(23)
        if row.scrap:
            found.add(24)
        if row.good:
            found.add(25)
        if not previous and x[0] and x[10]:
            found.add(26)
        if row.deposited > 1:
            found.add(27)
        if row.faults and row.velocity:
            found.add(28)
        if not x[1] and x[4]:
            found.add(29)
        if y[5] + y[6] > row.deposited:
            found.add(31)
        previous = x[0]
    if any(6 <= e.code <= 9 for e in trace.events):
        found.add(30)
    for f in trace.case.faults:
        found.add(32 + TRAIN.index(f.kind))
    return frozenset(found)


def phase_times(t):
    return [[e.ms for e in t.events if e.code == code] for code in range(6)]


def order(seed):
    rng = Random(seed * 701 + 17)
    kinds = list(TRAIN)
    rng.shuffle(kinds)
    return kinds


def conventional(kind, repeat):
    # Two predetermined engineering test passes. They do not read the profile.
    table = {
        "pause": ((400, 75), (1000, 65)),
        "glint": ((120, 15), (810, 25)),
        "brake": ((210, 140), (870, 175)),
        "jam": ((90, 140), (780, 100)),
        "arm": ((320, 75), (1010, 130)),
        "camera": ((245, 150), (910, 170)),
        "link": ((80, 110), (800, 90)),
    }
    return Fault(kind, *table[kind][repeat])


def smt_script(case, calibration, seed):
    """A bounded symbolic baseline over a nominal service path.

    Solve for a disturbance interval, a bus sample and a scan. The selected
    scan must see the chosen sample and its output must reach the next
    actuation window. The closed loop still checks every model produced.
    """
    load, seat, inspect, grip, drop, home = phase_times(calibration)
    lines = ["(set-logic QF_LIA)", "(set-option :produce-models true)"]
    jobs = []
    for r in range(2):
        for kind in order(seed):
            # Use nominal phase intervals, without fault-specific guard values.
            windows = {
                "pause": (
                    drop[0] if not r else grip[1],
                    home[0] if not r else drop[1],
                    30 + 2 * case.scan,
                ),
                "glint": (load[r] + 35, seat[r] - 25, 2 * case.scan + case.bus),
                "brake": (seat[r] - 45, seat[r] + 20, 145 + case.scan * 4),
                "jam": (load[r] + 20, seat[r] - 15, 2 * case.scan + case.bus),
                "arm": (grip[r] + 25, drop[r] - 10, 3 * case.scan + case.bus),
                "camera": (seat[r] - 50, seat[r] + 5, 120 + 6 * case.scan),
                "link": (load[r] + 45, seat[r] - 20, 73 + case.scan),
            }
            low, high, width = windows[kind]
            # The duration bound varies between two input classes. Time
            # alignment is symbolic, including the ceiling at each clock.
            lines.extend(
                [
                    "(push 1)",
                    "(declare-const sample Int)",
                    "(declare-const tick Int)",
                    "(declare-const b Int)",
                    "(declare-const k Int)",
                    "(declare-const a Int)",
                    "(declare-const w Int)",
                    "(assert (and (>= b 0) (>= k 0)))",
                    f"(assert (= sample (+ {case.offset} (* b {case.bus}))))",
                    f"(assert (= tick (* k {case.scan})))",
                    f"(assert (<= (+ sample {case.rx}) tick))",
                    f"(assert (< tick (+ sample {case.rx + case.bus})))",
                    f"(assert (and (>= sample {low}) (<= (+ tick {case.tx}) {high})))",
                    f"(assert (and (>= w {width}) (<= w {width + 30})))",
                    f"(assert (and (>= a {max(0, low - 8)}) (<= a sample) (< tick (+ a w))))",
                    "(check-sat)",
                    "(get-value (a w sample tick))",
                    "(pop 1)",
                ]
            )
            jobs.append((kind, low, high, width))
    return "\n".join(lines) + "\n", jobs


def solve(c, calibration, seed):
    program, jobs = smt_script(c, calibration, seed)
    cmd = os.environ.get("Z3", "z3")
    p = subprocess.run([cmd, "-in"], input=program, text=True, capture_output=True, timeout=90)
    values = list(map(int, re.findall(r"\((?:a|w|sample|tick) (\d+)\)", p.stdout)))
    if p.returncode or len(values) != 4 * len(jobs) or "unsat" in p.stdout:
        raise RuntimeError(f"No complete SMT schedule for {seed}: {p.stdout[:800]} {p.stderr}")
    plan = []
    for i, (kind, low, high, width) in enumerate(jobs):
        a, w, s, t = values[4 * i : 4 * i + 4]
        if not (
            0 <= a <= s <= t < a + w
            and s >= low
            and t + c.tx <= high
            and (s - c.offset) % c.bus == 0
            and t % c.scan == 0
            and s + c.rx <= t < s + c.rx + c.bus
            and width <= w <= width + 30
        ):
            raise ValueError("Invalid solver model")
        plan.append(Fault(kind, a, w))
    return plan


class Scheduler:
    def __init__(self, method, seed, base, calibration, plan=None):
        self.method = method
        self.base = base
        self.plan = plan
        self.order = order(seed)
        self.rng = Random(103 * seed + 937)
        self.seen = features(calibration)
        self.corpus = []
        self.pulls = Counter()
        self.credit = Counter()
        self.times = phase_times(calibration)
        # A timer can fire before a verdict even in the nominal run.
        # Preserve ticket indexing. Impute only an absent exposure, using
        # the configured duration rather than a future observed outcome.
        exposures = {e.id: e.ms for e in calibration.events if e.code == 2}
        self.times[2] = [exposures.get(i, t + base.dwell - 1) for i, t in enumerate(self.times[1], 1)]

    def pick(self, i):
        kind = self.order[i % 7]
        rng = self.rng
        if self.method == "conventional":
            return conventional(kind, i // 7)
        if self.method == "symbolic":
            return self.plan[i]
        if self.method == "coverage":
            if i < 7 or not self.corpus:
                return Fault(kind, rng.randint(10, self.times[5][-1] - 50), rng.randint(8, 240))
            parent = rng.choice(self.corpus)
            kind = rng.choice(self.order) if rng.random() < 0.25 else parent.kind
            at = max(0, parent.at + rng.choice([-1, 1]) * rng.randint(1, 220))
            return Fault(
                kind, min(at, self.base.deadline - 400), max(1, parent.span + rng.randint(-40, 80))
            )
        if self.method != "adaptive":
            raise ValueError(self.method)
        # Explore all families once, then select a family by an upper
        # confidence score computed from observed reach and new states.
        if i >= 7:

            def value(k):
                n = self.pulls[k]
                return self.credit[k] / n + sqrt(2 * log(i + 1) / n)

            kind = max(self.order, key=value)
        load, seat, ins, grip, drop, home = self.times
        j = self.pulls[kind] % len(load)
        cue = {
            "pause": (drop[j] + home[j]) // 2,
            "glint": (load[j] + seat[j]) // 2,
            "brake": seat[j] - 15,
            "jam": (load[j] + seat[j]) // 2,
            "arm": (grip[j] + drop[j]) // 2,
            "camera": seat[j] - 10,
            "link": load[j] + 55,
        }[kind]
        jitter = rng.randint(-self.base.scan, self.base.scan)
        duration = max(35, ins[j] - seat[j] + self.base.scan * 8)
        if kind in ("brake", "camera"):
            duration += 60
        if kind == "link":
            duration += 42
        return Fault(kind, max(0, cue + jitter), duration)

    def observe(self, fault, mask, code):
        novel = mask - self.seen
        if novel:
            self.corpus.append(fault)
        self.seen = self.seen | mask
        self.pulls[fault.kind] += 1
        self.credit[fault.kind] += min(1, len(novel) / 4) + int(bool(code))
