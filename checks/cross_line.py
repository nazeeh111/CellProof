"""Audit transfer to the independent conveyor under the original contract."""

import argparse
import csv
import gzip
import io
from dataclasses import replace
from itertools import product
from pathlib import Path

from cellproof.cases import ROOT, Case, Fault
from cellproof.reboot import module
from cellproof.runtime import Controller, Int, digest, save
from checks.audit import EXPECTED, inspect
from checks.receipts import reconcile
from checks.verify import require
from models.line import numeric, simulate_line

MODES = ("warm", "volatile", "blind", "number", "tray")


def profiles():
    yield "clean", Case(scan=10, bus=8, rx=4, tx=4, speed=1000, brake=7, dwell=28, cycle=360)
    yield (
        "obstruction",
        Case(
            (Fault("jam", 109, 82), Fault("camera", 445, 63)),
            scan=7,
            bus=5,
            rx=3,
            tx=2,
            speed=1070,
            brake=9,
            dwell=40,
            cycle=342,
        ),
    )
    yield (
        "asynchronous",
        Case(
            (Fault("pause", 683, 52), Fault("link", 496, 89), Fault("arm", 702, 117)),
            scan=17,
            bus=13,
            offset=4,
            rx=9,
            tx=8,
            speed=990,
            brake=8,
            dwell=33,
            cycle=410,
        ),
    )


def test_line(job, name, refined=False):
    lib = module("volatile" if name == "warm" else name)
    token = 0
    plc = Controller(lib)
    tick = 0

    def scan(x):
        nonlocal token, plc, tick
        if name != "warm" and tick:
            plc.close()
            plc = Controller(lib)
            lib.cp_load(plc.ptr, (Int * 3)(), token)
        y = plc.scan(x)
        token = lib.cp_read(plc.ptr)
        tick += 1
        return y

    try:
        return simulate_line(job, scan, **({"step": numeric} if refined else {}))
    finally:
        plc.close()


def assess(job, label):
    ref = test_line(job, "warm")
    second = test_line(job, "warm", True)
    require(bytes(ref.events) == bytes(second.events), "Integration changed event sequence")
    error = max(abs(a.position - b.position) for a, b in zip(ref.rows, second.rows, strict=True))
    require(
        error <= 1
        and all(
            a.x[:] == b.x[:] and a.y[:] == b.y[:] for a, b in zip(ref.rows, second.rows, strict=True)
        ),
        "Integrator drift",
    )
    previous = 0
    for r in ref.rows:
        require(r.x[13] - previous in (0, 1), "Multiple unseen releases")
        previous = r.y[7]
    for name in MODES:
        trace = ref if name == "warm" else test_line(job, name)
        verdict = inspect(trace)
        ledger = reconcile(trace)
        first = verdict["failures"].get("A04", {}).get("ms")
        require(
            ledger["first_mismatch"] == ({"credit": first} if first is not None else {}),
            "Release discrepancy",
        )
        require(bytes(ref.events) == bytes(trace.events), "Different motion")
        same = bytes(trace.rows) == bytes(ref.rows)
        if name != "volatile":
            require(same, "An intact marker changed the independent line")
        yield dict(
            profile=label,
            lot=job.lot,
            mode=name,
            passed=int(verdict["passed"]),
            rules=" ".join(sorted(verdict["failures"])),
            error_ms=first,
            home_ms=verdict["home_ms"],
            limit_ms=verdict["limit_ms"],
            deposits=ledger["deposits"],
            scans=len(trace.rows),
            same_tape=int(same),
            discarded=sum(e.code == 10 for e in trace.events),
            stale=sum(not r.x[1] for r in trace.rows),
            integrator_error_um=error,
            rows_sha256=digest(bytes(trace.rows)),
            events_sha256=digest(bytes(trace.events)),
        )


def run(dest):
    rows = []
    dest.mkdir(parents=True, exist_ok=True)
    for label, profile in profiles():
        for n in range(1, 7):
            for lot in product("GR", repeat=n):
                rows.extend(assess(replace(profile, lot="".join(lot)), label))
            print(label, n, len(rows), "runs", flush=True)
    control = Case(
        lot="GRGRGR", speed=550, brake=35, cycle=700, dwell=150, scan=25, bus=19, rx=15, tx=14
    )
    negative = list(assess(control, "overload"))
    require(all("A05" in r["rules"] and not r["passed"] for r in negative), "Unproductive line accepted")
    blob = io.StringIO()
    w = csv.DictWriter(blob, fieldnames=rows[0].keys(), lineterminator="\n")
    w.writeheader()
    w.writerows(rows)
    plain = blob.getvalue().encode()
    (dest / "line.csv.gz").write_bytes(gzip.compress(plain, mtime=0))
    report = dict(
        requirements=EXPECTED,
        profiles={k: v.to_dict() for k, v in profiles()},
        jobs=len(rows) // len(MODES),
        runs=len(rows),
        integration_controls=1 + len(rows) // len(MODES),
        scans=sum(r["scans"] for r in rows),
        passed={m: sum(r["passed"] for r in rows if r["mode"] == m) for m in MODES},
        max_position_delta_um=max(r["integrator_error_um"] for r in rows),
        baseline_stale=sum(r["stale"] for r in rows if r["mode"] == "warm"),
        baseline_discarded=sum(r["discarded"] for r in rows if r["mode"] == "warm"),
        overload=dict(case=control.to_dict(), runs=negative),
        data=digest(plain),
    )
    save(dest / "line.json", report)
    return report


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--out", type=Path, default=ROOT / "out/restart-line")
    summary = run(cli.parse_args().out)
    print(summary["passed"], "of", summary["jobs"])
