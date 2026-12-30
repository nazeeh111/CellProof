"""Independently run every millisecond placement during the target return stroke.

No browser groupings, post-edit trigger selection, search scores or gate
results enter the construction. Every placement runs two fresh closed loops.
"""

from collections import OrderedDict
from dataclasses import replace

from cellproof.cases import Fault
from cellproof.runtime import Controller, simulate
from checks.audit import contract, inspect
from checks.verify import require


def limits(case, control, ticket):
    """Recover the bounded interval from the healthy unmodified machine."""
    (fault,) = case.faults
    require(fault.kind in ("pause", "link"), "Expected one interruption")
    release = next(e.ms for e in control.events if e.code == 4 and e.id == ticket)
    seen = next(r.ms for r in control.rows if r.x[0] and r.x[1] and r.x[13] == ticket)
    ticks = case.cycle + case.mismatch * 23 * (1 + ticket % 3)
    end = release + ticks - (7 * ticks + 9) // 10
    home = next(e.ms for e in control.events if e.code == 5 and e.id == ticket)
    require(release < seen and release + 1 < end <= home, "Invalid return interval")
    return dict(kind=fault.kind, ticket=ticket, release_ms=release, eligible_ms=seen, end_ms=end)


def placements(bounds):
    for start in range(bounds["release_ms"] + 1, min(bounds["eligible_ms"] + 1, bounds["end_ms"])):
        for stop in range(start + 1, bounds["end_ms"] + 1):
            yield Fault(bounds["kind"], start, stop - start)


def status(control, run, audit):
    from checks.dropin import failure

    if audit["passed"]:
        return "pass"
    if failure(control, run):
        return "wrong"
    return ",".join(sorted(audit["failures"]))


def assess(before, after, edited, control, ticket):
    """An edit has to preserve the original motion AND replay the original tape."""
    old = inspect(before)
    new = inspect(after)
    with Controller(edited) as tape:
        same = bytes(before.events) == bytes(after.events) and all(
            a.record()[:29] == b.record()[:29] and a.y[8] == b.y[8] and tape.scan(a.x[:]) == b.y[:]
            for a, b in zip(before.rows, after.rows, strict=True)
        )
    claim = next((r for r in after.rows if r.x[0] and r.x[1] and r.x[13] == ticket), None)
    return dict(
        original=status(control, before, old),
        edit=status(control, after, new) if same else "motion",
        home_ms=new["home_ms"],
        limit_ms=new["limit_ms"],
        at_ms=claim.ms if claim is not None else None,
        credited=claim.y[7] if claim is not None else None,
        final=after.rows[-1].y[5:7],
        physical=[after.rows[-1].good, after.rows[-1].scrap],
    )


def summarize(case, bounds, rows):
    """Preserve each disjoint duration band, including isolated passing holes."""
    first = anchor = None
    passed = wrong = remaining = regressions = 0
    starts = {}
    for f, v in zip(placements(bounds), rows, strict=True):
        old, new = v["original"], v["edit"]
        passed += new == "pass"
        wrong += old == "wrong"
        remaining += new == "wrong"
        regressions += old == "pass" and new != "pass"
        runs = starts.setdefault(f.at, [])
        if runs and runs[-1][2:] == [old, new]:
            runs[-1][1] = f.span
        else:
            runs.append([f.span, f.span, old, new])
        if new != "pass":
            entry = dict(job=replace(case, faults=(f,)).to_dict(), **v)
            if first is None or f.span < first["job"]["faults"][0]["span"]:
                first = entry
            if anchor is None and f.at == case.faults[0].at:
                anchor = entry
    by_start = [dict(at=t, runs=seq) for t, seq in starts.items()]
    total = sum(r["runs"][-1][1] for r in by_start)
    require(total > 0, "No return placements")
    return dict(
        **bounds,
        total=total,
        passed=passed,
        original_wrong=wrong,
        remaining_wrong=remaining,
        regressions=regressions,
        first=first,
        at_recorded_start=anchor,
        rows=by_start,
    )


def observation(trace, f, ticket, limit):
    """Match actual native bytes, independent of the Studio partition.

    Omit the two pause markers only when they have their required times,
    identity and busy bit. Keep every motion sample, PLC word, event and
    deadline decision. A different score is never inferred from proximity.
    """
    markers = []
    events = []
    last = -1
    home = 0
    for e in trace.events:
        require(last <= e.ms <= trace.case.deadline, "Unordered event")
        last = e.ms
        if e.code == 5:
            home = e.ms
        if e.code in (11, 12):
            markers.append((e.ms, e.code, e.id, e.value))
        else:
            events.append(bytes(e))
    expected = [(f.at, 11, ticket, 1), (f.at + f.span, 12, ticket, 1)] if f.kind == "pause" else []
    require(markers == expected, "Return stroke changed before the earliest possible home")
    return bytes(trace.rows), tuple(events), home <= limit


def verification(original, edited, case, control, ticket, emit=None, *, reuse=True):
    """Exercise *every* placement. Optionally share audits on identical observations.

    The clean case and original input replay were already verified by
    dropin.evaluate. Pass reuse=False for an uncompressed reference run.
    """
    bounds = limits(case, control, ticket)
    cfg = contract()
    allowance = cfg["useful_ms_per_piece"] * len(case.lot) + cfg["startup_allowance_ms"]
    # Bound memory even on the fastest scan and longest permitted lot.
    cache = OrderedDict()
    results = {}
    for f in sorted(placements(bounds), key=lambda x: (x.span, x.at)):
        job = replace(case, faults=(f,))
        a, b = simulate(original, job), simulate(edited, job)
        limit = min(job.deadline - 1, allowance + min(f.span, cfg["outage_credit_max_ms"]))
        if reuse:
            # Include the expected inhibited scans as well as the observed
            # permit. A corrupted schedule must not alias a passing one.
            mask = (
                range(-(-f.at // job.scan), -(-(f.at + f.span) // job.scan)) if f.kind == "pause" else ()
            )
            key = mask, observation(a, f, ticket, limit), observation(b, f, ticket, limit)
            if key in cache:
                results[f] = dict(cache[key], limit_ms=limit)
                cache.move_to_end(key)
                continue
        result = assess(a, b, edited, control, ticket)
        require(result["limit_ms"] == limit, "Deadline calculation differs")
        if reuse:
            if len(cache) == 64:
                cache.popitem(last=False)
            cache[key] = result
        results[f] = result

    def trials():
        for f in placements(bounds):
            if emit:
                emit(f, results[f])
            yield results[f]

    return summarize(case, bounds, trials())
