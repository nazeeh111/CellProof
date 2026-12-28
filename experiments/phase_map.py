"""Independent placement experiment. Sweep every start of a 65 ms interruption."""

import argparse
import csv
from dataclasses import replace
from pathlib import Path

from cellproof.cases import ROOT, Case, Fault
from cellproof.runtime import compile_st, project, save, simulate
from cellproof.screen import screen
from checks.audit import inspect


def ranges(starts):
    groups = []
    for start in starts:
        if groups and groups[-1][1] == start:
            groups[-1][1] += 1
        else:
            groups.append([start, start + 1])
    return groups


def sweep(out):
    original = compile_st(project("restart"))
    proposal = compile_st((ROOT / "evidence/incidents/restart/proposed.st").read_text())
    out.mkdir(exist_ok=True, parents=True)
    profiles = {"joint": Case(), "synchronous": Case(bus=10, rx=0, tx=0), "alternate": Case(mismatch=1)}
    summary = {}
    for name, c in profiles.items():
        duplicate = []
        rollback = []
        with (out / (name + ".csv")).open("w", newline="") as stream:
            log = csv.writer(stream, lineterminator="\n")
            log.writerow(
                [
                    "pause_ms",
                    "alert",
                    "alert_ms",
                    "cursor_error_ms",
                    "good",
                    "scrap",
                    "fixed_good",
                    "fixed_scrap",
                    "home_ms",
                    "physical_match",
                ]
            )
            for t in range(2001):
                scenario = replace(c, faults=(Fault("pause", t, 65),))
                bad = simulate(original, scenario)
                good = simulate(proposal, scenario)
                failure = screen(bad)
                baseline = inspect(bad)
                edited = inspect(good)
                same = bytes(bad.events) == bytes(good.events)
                if not same or not edited["passed"] or (failure and failure.code != "overcount"):
                    raise ValueError((name, t, failure, edited))
                if failure:
                    duplicate.append(t)
                first = baseline["failures"].get("A04", {}).get("ms")
                if first is not None:
                    rollback.append(t)
                log.writerow(
                    [
                        t,
                        failure.code if failure else "",
                        failure.ms if failure else "",
                        first,
                        *bad.rows[-1].y[5:7],
                        *good.rows[-1].y[5:7],
                        edited["home_ms"],
                        int(same),
                    ]
                )
        summary[name] = dict(
            base=c.to_dict(),
            count=len(duplicate),
            ranges=ranges(duplicate),
            cursor_errors=len(rollback),
            checked=2001,
            width=65,
        )
        print(name, len(duplicate), len(rollback), ranges(duplicate)[:10], flush=True)
    save(out / "windows.json", summary)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--out", type=Path, default=ROOT / "out/windows")
    sweep(cli.parse_args().out)
