"""Collect matched camera tests. No access to the acceptance code or reserved cases."""

import argparse
import gzip
import json
import sys
from dataclasses import replace
from pathlib import Path
from random import Random

from cellproof.cases import ROOT, Case, Fault
from cellproof.inspection import DESIGNS, RULES, first_verdict, guard, intervals, observe, patch
from cellproof.runtime import canonical, compile_st, digest, save, simulate

PLAN = "26d8c75a833933abedbfa1ce5821516b26e474ed"
OUT = ROOT / "out/inspection"


def job(period, load, law):
    rng = Random(273019 + 337 * period + 13 * load)
    speed, service = ((1050, 370), (800, 465))[load]
    return Case(
        scan=period,
        bus=rng.randint(3, 20),
        rx=rng.randint(0, 14),
        tx=rng.randint(0, 12),
        offset=rng.randint(0, 8),
        brake=rng.randint(10, 30),
        dwell=rng.randint(30, 61),
        speed=speed,
        cycle=service,
        lot="GRG" if (period + load) % 2 else "RGR",
        faults=(Fault("pause", 1123, 61),),
        mismatch=law,
    )


def versions(design, base, at):
    held = replace(base, faults=(*base.faults, Fault("link", at + 8, 61)))
    for name, case, width in (
        ("clean", base, 0),
        ("pulse", base, 1),
        ("burst", base, 8),
        ("drop", held, 0),
        ("held", held, 8),
    ):
        rows = {}
        for rule in RULES:
            trace = observe(design, case, at, width, rule)
            # A change list encodes every output scan through the idle tail.
            tape = []
            previous = None
            for r in trace.rows:
                values = r.y[:]
                if values != previous:
                    tape.append([r.ms, *values])
                    previous = values
            rows[rule] = dict(
                waits=intervals(case.scan, rule),
                scans=len(trace.rows),
                events=len(trace.events),
                rows_sha256=digest(bytes(trace.rows)),
                events_sha256=digest(bytes(trace.events)),
                commands=tape,
            )
        yield name, dict(width=width, case=case.to_dict(), programs=rows)


def panel(period):
    for load in (0, 1):
        for law in (0, 1):
            base = job(period, load, law)
            for design in DESIGNS:
                original = simulate(compile_st(guard(design, 0)), base)
                at, when = first_verdict(original)
                yield dict(
                    design=design,
                    load=load,
                    law=law,
                    period=period,
                    sample=at,
                    observed=when,
                    trials=dict(versions(design, base, at)),
                )


def pack(out, period):
    path = out / f"raw/{period:02d}.json.gz"
    payload = canonical(list(panel(period))).encode()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(gzip.compress(payload, compresslevel=9, mtime=0))
    return digest(payload)


def collect(out):
    if sys.byteorder != "little":
        raise RuntimeError("The native record hashes are defined on little-endian hosts")
    if out.resolve() == (ROOT / "results/inspection").resolve():
        raise ValueError("Give the new run a separate directory")
    manifest = dict(
        protocol=PLAN,
        plan_sha256=digest((ROOT / "experiments/inspection-protocol.md").read_bytes()),
        sources={},
        observations={},
    )
    for design in DESIGNS:
        folder = out / "programs" / design
        folder.mkdir(parents=True, exist_ok=True)
        for wait in sorted({intervals(p, k) for p in range(4, 26) for k in RULES}):
            st = guard(design, wait)
            file = folder / f"wait-{wait:02d}.st"
            file.write_text(st)
            if wait:
                file.with_suffix(".patch").write_text(patch(design, wait))
            manifest["sources"][file.relative_to(out).as_posix()] = digest(st)
    for period in range(4, 26):
        manifest["observations"][str(period)] = pack(out, period)
        print(period, "ms, 160 recorded closed-loop executions", flush=True)
    save(out / "manifest.json", manifest)
    return manifest


if __name__ == "__main__":
    cmd = argparse.ArgumentParser(description=__doc__)
    cmd.add_argument("--out", type=Path, default=OUT)
    result = collect(cmd.parse_args().out)
    print(json.dumps(dict(blocks=len(result["sources"]), periods=len(result["observations"]))))
