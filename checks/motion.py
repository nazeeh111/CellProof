"""Compare the continuous gantry path with velocities inferred from PLC samples."""

import argparse
import csv
import gzip
import io
import json
from dataclasses import replace
from itertools import pairwise
from pathlib import Path

from cellproof.cases import ROOT, Case
from cellproof.library import example
from cellproof.runtime import compile_st, digest, save, simulate
from checks.audit import inspect
from checks.verify import require
from models.motion import STROKES, envelope, service_ms, specification
from models.robot import track


def phase_samples():
    # Include the exact endpoints and every motion value the native plant emits.
    n = 1001

    def sample(i):
        return [i, 0, 1, 240000, 0, i, 0] + [0] * 24

    result = {}
    for tray in (0, 1):
        rows = map(sample, range(n))
        poses = list(track({"rows": rows, "events": [[0, "grip", 1, tray]]}))
        for j, (axis, segments) in enumerate(STROKES.items(), 1):
            sign = -1 if tray and j == 1 else 1
            for tick, row in enumerate(poses):
                pred = 0.0
                for left, right, delta in segments:
                    u = min(1, max(0, (tick - left * 10) / ((right - left) * 10)))
                    pred += delta * (3 * u**2 - 2 * u**3)
                require(
                    abs(row[j] * 1000 - sign * pred) < 0.000001, "Display and velocity model disagree"
                )
        result["reject" if tray else "good"] = len(poses)
    return result


def speeds(raw):
    peak_y = peak_z = 0
    for a, b in pairwise(track(raw)):
        dt = (b[0] - a[0]) / 1000
        peak_y = max(peak_y, abs(b[1] - a[1]) / dt)
        peak_z = max(peak_z, abs(b[2] - a[2]) / dt)
    return round(peak_y, 9), round(peak_z, 9)


def check_trace(tr, axes):
    """Measure observed motion separately from the planned profile."""
    job = tr.case
    law = envelope(job, axes)
    y, z = speeds(tr.export())
    # For these no-outage jobs every grip-to-home duration must match the
    # service law. The first service tick occurs on the grip itself.
    start = {}
    completed = []
    for event in tr.events:
        if event.code == 3:
            start[event.id] = event.ms
        elif event.code == 5:
            require(event.ms - start[event.id] + 1 == service_ms(job, event.id), "Service law differs")
            completed.append(event.id)
    require(completed == list(range(1, len(job.lot) + 1)), "Missing transfers in velocity audit")
    return dict(
        scan=job.scan,
        cycle=job.cycle,
        speed=job.speed,
        alternate=job.mismatch,
        plc_pass=int(inspect(tr)["passed"]),
        y_sampled=y,
        z_sampled=z,
        y_peak=law["peak_m_s"]["y_travel"],
        z_peak=law["peak_m_s"]["z_extension"],
        sampled_over=int(y > axes["y_travel"]["limit_m_s"] or z > axes["z_extension"]["limit_m_s"]),
        profile_over=int(bool(law["over_limit"])),
        over_tickets=" ".join(map(str, law["over_limit"])),
        rows_sha256=digest(bytes(tr.rows)),
        events_sha256=digest(bytes(tr.events)),
    )


def study(out):
    axes = specification()
    phases = phase_samples()
    item = example("restart")
    src = item.proposed.read_text()
    block = compile_st(src)
    fixed = Case(lot="G", scan=25, cycle=240)
    witness = check_trace(simulate(block, fixed), axes)
    slower = replace(fixed, cycle=envelope(fixed, axes)["minimum_setting_ms"])
    relief = check_trace(simulate(block, slower), axes)
    require(
        witness["plc_pass"] == 1 and witness["sampled_over"] == 0 and witness["profile_over"] == 1,
        "Expected aliased overspeed",
    )
    require(relief["plc_pass"] == 1 and relief["profile_over"] == 0, "Expected boundary control")
    data = []
    for p in range(4, 26):
        for law in (0, 1):
            for speed in range(600, 1401, 100):
                for cycle in range(240, 601, 30):
                    job = Case(scan=p, cycle=cycle, speed=speed, mismatch=law)
                    data.append(check_trace(simulate(block, job), axes))
        print("Compared", len(data), "program and path pairs", flush=True)
    body = io.StringIO()
    writer = csv.DictWriter(body, list(data[0]), lineterminator="\n")
    writer.writeheader()
    writer.writerows(data)
    raw = body.getvalue().encode()
    out.mkdir(parents=True, exist_ok=True)
    (out / "grid.csv.gz").write_bytes(gzip.compress(raw, mtime=0))
    summaries = {}
    for key, law in [("nominal", 0), ("alternate", 1)]:
        group = [r for r in data if r["alternate"] == law]
        summaries[key] = dict(
            jobs=len(group),
            plc_pass=sum(r["plc_pass"] for r in group),
            profile_over=sum(r["profile_over"] for r in group),
            sampled_over=sum(r["sampled_over"] for r in group),
            missed=sum(r["profile_over"] and not r["sampled_over"] for r in group),
            sample_only=sum(r["sampled_over"] and not r["profile_over"] for r in group),
            passes_over=sum(r["profile_over"] and r["plc_pass"] for r in group),
        )
    summary = dict(
        axes=axes,
        phase_samples=phases,
        controller=digest(src),
        grid_sha256=digest(raw),
        witness=dict(case=fixed.to_dict(), **witness),
        control=dict(case=slower.to_dict(), **relief),
        summaries=summaries,
    )
    save(out / "summary.json", summary)
    print(summaries, flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=ROOT / "out/motion")
    parser.add_argument("--case", type=Path, help="Check the planned profile of an exported scenario")
    args = parser.parse_args()
    if args.case is None:
        study(args.out)
    else:
        doc = json.loads(args.case.read_text())
        c = Case.from_dict(doc.get("scenario", doc.get("target", doc.get("case", doc))))
        print(json.dumps(envelope(c), indent=2))
