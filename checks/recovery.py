"""Interrupt every ticket in every supported order, with the two receipt edits frozen.

This is a separate post hoc qualification. The screen is measured, never used
to accept a repair. The original audit and the physical release ledger must agree.
"""

import csv
from collections import Counter
from dataclasses import replace
from itertools import product

from cellproof.cases import ROOT, Case, Fault
from cellproof.credit import probe
from cellproof.library import example
from cellproof.runtime import compile_st, digest, save, simulate
from cellproof.screen import screen
from checks.audit import EXPECTED, inspect
from checks.receipts import reconcile
from checks.verify import require

DISTURBANCES = (Fault("wedge", 100, 85), Fault("reorder", 350, 105))
WINDOWS = ("control", "carry", "receipt")


def orders():
    for n in range(1, 7):
        for grades in product("GR", repeat=n):
            yield "".join(grades)


def anchors(trace, window):
    """The direct permit bit is excluded. The remote image is sampled first."""
    if window == "control":
        return ()
    require(window in WINDOWS, "Unknown interruption schedule")
    first = {}
    for r in trace.rows:
        x = r.x
        if not x[1]:
            continue
        if window == "carry" and x[10] and x[12] == x[13] + 1:
            first.setdefault(x[12], r.ms)
        if window == "receipt" and x[13]:
            first.setdefault(x[13], r.ms)
    ids = tuple(range(1, len(trace.case.lot) + 1))
    require(tuple(first) == ids, "Missing or reordered trigger")
    return tuple(first.values())


def plan(module, law, window):
    """Set only the next time on each pilot, since one pause can shift later ones."""
    case = Case(DISTURBANCES, mismatch=law, lot="GRGRGR")
    if window != "control":
        for i in range(len(case.lot)):
            at = anchors(simulate(module, case), window)[i]
            case = replace(case, faults=case.faults + (Fault("pause", at, 1),))
    return case


def job(plan_case, lot):
    return replace(plan_case, lot=lot, faults=plan_case.faults[: len(DISTURBANCES) + len(lot)])


def pair(original, edited, case, window):
    """Check a fixed stimulus. Changes to anything but the three credit words fail."""
    pauses = tuple(f.at for f in case.faults if f.kind == "pause")
    a, b = simulate(original, case), simulate(edited, case)
    require(anchors(a, window) == anchors(b, window) == pauses, "Pause missed its intended scan")
    require(
        bytes(a.events) == bytes(b.events)
        and all(
            x.record()[:29] == y.record()[:29] and x.y[8] == y.y[8]
            for x, y in zip(a.rows, b.rows, strict=True)
        ),
        "Edit changed physical history, inputs or commands",
    )
    before, after = inspect(a), inspect(b)
    left, right = reconcile(a), reconcile(b)
    require(after["passed"] and not right["first_mismatch"], f"Failed edit {case} {after} {right}")
    require(not left["misrouted"] and not right["misrouted"], "Unexpected change of tray")
    failure = before["failures"].get("A04", {}).get("ms")
    require(
        left["first_mismatch"] == ({} if failure is None else {"credit": failure}),
        "The ticket audit disagrees with the independent release ledger",
    )
    if window == "control":
        require(before["passed"], "Original fails even without pauses")
    found, extended, control = screen(a), probe(a), probe(b)
    actual = [case.lot.count("G"), case.lot.count("R")]
    last = a.rows[-1]
    require(actual == [last.good, last.scrap] == b.rows[-1].y[5:7], "Wrong physical count")
    return dict(
        window=window,
        alternate=case.mismatch,
        lot=case.lot,
        pause_ms=" ".join(map(str, pauses)),
        original_rules=" ".join(sorted(before["failures"])),
        first_credit_error_ms=failure,
        screen=found.code if found else "",
        probe=extended.code if extended else "",
        edited_probe=control.code if control else "",
        final_totals_match=int(last.y[5:7] == actual),
        original_good=last.y[5],
        original_reject=last.y[6],
        original_booked=last.y[7],
        physical_good=actual[0],
        physical_reject=actual[1],
        edited_good=b.rows[-1].y[5],
        edited_reject=b.rows[-1].y[6],
        edited_booked=b.rows[-1].y[7],
        edited_pass=int(after["passed"]),
        original_rows_sha256=digest(bytes(a.rows)),
        edited_rows_sha256=digest(bytes(b.rows)),
        events_sha256=digest(bytes(a.events)),
        scans_each=len(a.rows),
        home_ms=after["home_ms"],
        limit_ms=after["limit_ms"],
    )


def run(out):
    out.mkdir(parents=True, exist_ok=True)
    rows, groups, files = [], {}, {}
    for name in ("restart", "edge"):
        entry = example(name)
        src, edit = entry.source.read_text(), entry.proposed.read_text()
        files[name] = dict(original=digest(src), proposed=digest(edit))
        original, edited = compile_st(src), compile_st(edit)
        for law in (0, 1):
            for window in WINDOWS:
                template = plan(original, law, window)
                panel = []
                for lot in orders():
                    case = job(template, lot)
                    result = pair(original, edited, case, window)
                    panel.append(dict(design=name, **result))
                rows.extend(panel)
                groups[f"{name}/{law}/{window}"] = dict(
                    jobs=len(panel),
                    rules=dict(Counter(row["original_rules"] or "pass" for row in panel)),
                    screen=dict(Counter(row["screen"] or "silent" for row in panel)),
                    probe=dict(Counter(row["probe"] or "silent" for row in panel)),
                    edited_alerts=sum(bool(r["edited_probe"]) for r in panel),
                    failures_with_matching_totals=sum(
                        bool(r["original_rules"]) and r["final_totals_match"] for r in panel
                    ),
                    edited_pass=sum(r["edited_pass"] for r in panel),
                    template=template.to_dict(),
                )
                print(name, law, window, groups[f"{name}/{law}/{window}"]["rules"], flush=True)
    with (out / "jobs.csv").open("w", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=rows[0], lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    summary = dict(
        contract=EXPECTED,
        programs=files,
        pilot_jobs=2 * 2 * 2 * 6,
        pairs=len(rows),
        jobs_sha256=digest((out / "jobs.csv").read_bytes()),
        scans_each_side=sum(r["scans_each"] for r in rows),
        tickets_each_side=sum(len(r["lot"]) for r in rows),
        pauses_each_side=sum(len(r["pause_ms"].split()) for r in rows),
        edited_pass=sum(r["edited_pass"] for r in rows),
        schedules=groups,
    )
    save(out / "summary.json", summary)
    return summary


if __name__ == "__main__":
    run(ROOT / "out/recovery")
