"""Construct a counterexample to every shorter scan wait in the specified guard family."""

import gzip
from collections import Counter

from cellproof.cases import ROOT, Case, Fault
from cellproof.inspection import DESIGNS, guard, observed_block, run
from cellproof.inspection_demo import tape
from cellproof.runtime import canonical, compile_st, digest, save
from checks.audit import EXPECTED, contract, inspect
from checks.inspection import first, replay, required
from checks.verify import require


def align(period):
    # Give both controllers ample time to stop. Make the first completed
    # report land exactly on both clocks. The first drive scan follows the
    # first input sample. Under the nominal 1000 mm/s ramp, seating happens
    # 244 ticks after that drive command in this zero-delay fixture.
    t = next(ms for ms in range(360, 385) if ms % period == 0)
    phase = t % 7
    enable = next(ms for ms in range(0, 51, period) if ms >= phase)
    seat = enable + 244
    return (
        Case(
            (Fault("link", t + 8, 61),),
            lot="R",
            offset=phase,
            bus=7,
            scan=period,
            rx=0,
            tx=0,
            dwell=t - seat,
        ),
        t,
        seat,
    )


def gaps():
    age = contract()["oldest_valid_sample_ms"]
    # The first corrupted sample is the time origin. The second corrupted
    # sample can be the same frame. The receiver cannot roll back its stamp.
    lengths = Counter()
    for offset in range(8):
        for a in range(age + 1):
            for b in range(age + 1):
                delta = offset + b - a
                if delta >= 0:
                    lengths[delta] += 1
    require(sorted(lengths) == list(range(50)), "Changed observation bound")
    return lengths


def trial(job, start, seat, design, n, width):
    src = guard(design, n)
    old = run(observed_block(src), job, start, width)
    changes = tape(old)
    tr = replay(compile_st(src), job, start, width, changes, n)
    require(
        bytes(tr.rows) == bytes(old.rows) and bytes(tr.events) == bytes(old.events),
        "Unreconstructed trace",
    )
    require(first(tr) == (start, start), "Incorrect alignment")
    require(
        [e.ms for e in tr.events if e.code == 1] == [seat]
        and [e.ms for e in tr.events if e.code == 2] == [start - 1],
        "Different motion",
    )
    decision = next(r for r in tr.rows if r.y[2])
    outcome = inspect(tr)
    wrong = any(e.code == 9 for e in tr.events)
    short = bool(width) and n * job.scan <= 49
    require(wrong == short and outcome["passed"] != short, "Check short-wait counterexample")
    if short:
        require(
            decision.ms == start + n * job.scan
            and not decision.x[6]
            and start <= decision.ms - decision.age <= start + 7
            and decision.age <= 42,
            "Wrong cause",
        )
    else:
        require(decision.x[6] and decision.y[3], "Wrong disposition")
    return dict(
        wait=n,
        width=width,
        source=digest(src),
        commands=changes,
        requested=decision.ms,
        age=decision.age,
        sample=decision.ms - decision.age,
        passed=outcome["passed"],
        home=outcome["home_ms"],
        violations=sorted(outcome["failures"]),
        rows_sha256=digest(bytes(tr.rows)),
        events_sha256=digest(bytes(tr.events)),
    )


def evaluate():
    histogram = gaps()
    archive = []
    totals = Counter()
    thresholds = {}
    for p in range(4, 26):
        job, start, seat = align(p)
        threshold = required(p)
        require(
            threshold * p not in histogram and (threshold - 1) * p in histogram, "Threshold mismatch"
        )
        thresholds[str(p)] = threshold
        for design in DESIGNS:
            trials = []
            for n in range(threshold + 1):
                for width in (0, 8):
                    result = trial(job, start, seat, design, n, width)
                    trials.append(result)
                    totals[
                        "controls" if width == 0 else "threshold" if n == threshold else "shorter"
                    ] += 1
            archive.append(dict(case=job.to_dict(), design=design, at=start, seat=seat, trials=trials))
    payload = canonical(archive).encode()
    (ROOT / "out").mkdir(exist_ok=True)
    (ROOT / "out/camera-bounds.json.gz").write_bytes(gzip.compress(payload, compresslevel=9, mtime=0))
    return dict(
        requirements=EXPECTED,
        data=digest(payload),
        jobs=len(archive),
        by_period=thresholds,
        counts=dict(totals),
        max_wrong_separation=max(histogram),
        observation_pairs=sum(histogram.values()),
    )


if __name__ == "__main__":
    evidence = evaluate()
    save(ROOT / "out/camera-bounds.json", evidence)
    print(evidence)
