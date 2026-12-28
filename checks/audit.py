"""Read raw events and scans without importing the search or its monitor."""

import json
from hashlib import sha256
from pathlib import Path

CONTRACT = Path(__file__).with_name("contract.json")
EXPECTED = "2d5692fa33308e68ac0ad09dcdd1820d7d4597754ec50b10f8aa277b4eac705f"


def contract():
    raw = CONTRACT.read_bytes()
    if sha256(raw).hexdigest() != EXPECTED:
        raise ValueError("Acceptance contract changed. Restore it and review the diff.")
    return json.loads(raw)


def overlap_ms(case):
    stop = total = 0
    for f in sorted(case.faults, key=lambda fault: fault.at):
        end = f.at + f.span
        total += max(0, end - max(f.at, stop))
        stop = max(stop, end)
    return total


def inspect(trace):
    """First witness per violated rule. Credit uses the independent deposit log."""
    cfg = contract()
    job = trace.case
    expected = [int(q == "R") for q in job.lot]
    n = len(expected)
    bad = {}

    def fail(rule, ms, why):
        bad.setdefault(rule, dict(ms=ms, reason=why))

    # This is a serial machine. Each workpiece must cross all six milestones.
    sequence = [(i, k) for i in range(1, n + 1) for k in range(6)]
    observed = []
    deposits = []
    home = None
    last_time = -1
    for e in trace.events:
        if not last_time <= e.ms <= job.deadline:
            fail("A07", e.ms, "Event chronology")
        last_time = e.ms
        if e.code < 6:
            observed.append((e.id, e.code))
        if e.code in (0, 2, 3, 4):
            if not (1 <= e.id <= n) or expected[e.id - 1] != e.value:
                fail("A02", e.ms, "Disposition differs from work order")
        if e.code == 4:
            deposits.append(e.ms)
        if e.code == 5:
            home = e.ms
        if e.code in (6, 7, 8, 9):
            fail("A02", e.ms, ("Empty grip", "Rollers moving", "No inspection", "Wrong bin")[e.code - 6])
    if observed != sequence:
        fail("A01", job.deadline, "Incomplete, reordered or duplicate piece history")

    credited = received = physical = 0
    last_sample = -1
    prefix = [(0, 0)]
    for rejected in expected:
        g, b = prefix[-1]
        prefix.append((g + 1 - rejected, b + rejected))
    if len(trace.rows) != 1 + job.deadline // job.scan:
        fail("A07", 0, "Truncated scan series")
    for i, r in enumerate(trace.rows):
        t, x, y = r.ms, r.x, r.y
        sample = t - r.age if r.age >= 0 else -1
        if t != i * job.scan or not last_sample <= sample <= t:
            fail("A07", t, "Invalid scan or sample time")
        last_sample = sample
        fresh = 0 <= r.age <= cfg["oldest_valid_sample_ms"]
        allowed = not any(
            f.at <= t < f.at + f.span
            and (f.kind == "pause" or (f.kind == "bounce" and (t // 17) % 3 != 0))
            for f in job.faults
        )
        if (x[0], x[1]) != (allowed, fresh):
            fail("A07", t, "Permit or freshness differs from the schedule")
        # The scanner samples before the plant advances in each millisecond.
        while physical < len(deposits) and deposits[physical] < t:
            physical += 1
        while received < len(deposits) and deposits[received] < sample:
            received += 1
        if (
            physical > n
            or received > n
            or r.deposited != physical
            or x[13] != received
            or (r.good, r.scrap) != prefix[min(physical, n)]
            or x[11] != (expected[received - 1] if 0 < received <= n else 0)
        ):
            fail("A07", t, "Receipt history inconsistent with physical deposits")
        if not allowed or not fresh:
            if any(y[:3]):
                fail("A03", t, "Motion requested while paused or stale")
        else:
            credited = received
        if (y[5], y[6]) != prefix[min(credited, n)] or y[7] != credited:
            fail("A04", t, f"Expected credit through {credited}, got G={y[5]} R={y[6]} ID={y[7]}")
        if y[2] and not (
            x[2]
            and x[3]
            and not x[4]
            and x[5]
            and y[3] == x[6]
            and x[9]
            and not x[10]
            and y[4] == x[12]
            and 1 <= y[4] <= n
            and y[1]
            and not y[0]
        ):
            fail("A06", t, "Pick lacks a valid ready ticket")
        if not 0 <= r.position <= cfg["station_um"]:
            fail("A07", t, "Out-of-range position")

    limit = min(
        job.deadline - 1,
        cfg["useful_ms_per_piece"] * n
        + cfg["startup_allowance_ms"]
        + min(overlap_ms(job), cfg["outage_credit_max_ms"]),
    )
    if not trace.rows:
        fail("A05", job.deadline, "No operating evidence")
    else:
        r = trace.rows[-1]
        if (
            not home
            or home > limit
            or r.part
            or r.y[0]
            or r.y[2]
            or r.y[8] != 5
            or (r.y[5], r.y[6]) != prefix[n]
            or r.y[7] != n
            or len(deposits) != n
        ):
            fail(
                "A05",
                job.deadline,
                "Unfinished lot, wrong counts, loss of throughput or no return to idle",
            )
    return dict(
        passed=not bad,
        failures=bad,
        home_ms=home if len(deposits) == n else None,
        limit_ms=limit,
        deposits=deposits,
    )
