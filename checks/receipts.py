"""Distinguish a wrong route from an error crediting the actual trays.

This is diagnostic only. The original work-order contract always decides
acceptance. A controller can accurately count an incorrect delivery.
"""

from bisect import bisect_left

from checks.audit import contract
from checks.verify import require


def reconcile(trace):
    """Compare the receiver and the PLC with actual releases, not intended bins."""
    max_age = contract()["oldest_valid_sample_ms"]
    drops = [e for e in trace.events if e.code == 4]
    times = [e.ms for e in drops]
    require(times == sorted(set(times)), "Ambiguous deposit times")
    counts = [[0, 0, 0]]
    wrong = []
    for i, drop in enumerate(drops, 1):
        require(
            drop.id == i and i <= len(trace.case.lot) and drop.value in (0, 1), "Invalid physical ticket"
        )
        good, reject, _ = counts[-1]
        counts.append([good + 1 - drop.value, reject + drop.value, i])
        if drop.value != int(trace.case.lot[i - 1] == "R"):
            wrong.append(i)
    require(len(trace.rows) == trace.case.deadline // trace.case.scan + 1, "Truncated scan history")
    credited = 0
    discrepancy = {}
    previous = -1
    for i, r in enumerate(trace.rows):
        require(r.ms == i * trace.case.scan, "Missing scan")
        sample = r.ms - r.age if r.age >= 0 else -1
        require(previous <= sample <= r.ms, "Regressing observation")
        previous = sample
        # In this twin a deposit on tick t occurs after the sample and scan at t.
        actual = bisect_left(times, r.ms)
        reported = bisect_left(times, sample)
        if [r.good, r.scrap, r.deposited] != counts[actual]:
            discrepancy.setdefault("physical", r.ms)
        bin_id = drops[reported - 1].value if reported else 0
        if [r.x[11], r.x[13]] != [bin_id, reported]:
            discrepancy.setdefault("receipt", r.ms)
        if r.x[0] and 0 <= r.age <= max_age:
            credited = reported
        if r.y[5:8] != counts[credited]:
            discrepancy.setdefault("credit", r.ms)
    return dict(scans=len(trace.rows), deposits=len(drops), misrouted=wrong, first_mismatch=discrepancy)
