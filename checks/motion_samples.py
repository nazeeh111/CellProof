"""Check apparent overspeed at the boundary by reconstructing unrounded service progress."""

import csv
import gzip
import json
from fractions import Fraction
from functools import lru_cache
from itertools import pairwise

from cellproof.cases import ROOT, Case
from cellproof.library import example
from cellproof.runtime import compile_st, digest, save, simulate
from checks.verify import require
from models.robot import track


@lru_cache(None)
def horizontal(t, d):
    """Exact position from a service tick t and duration d, in millimetres."""

    def ramp(start, stop):
        n = 100 * t - start * d
        width = (stop - start) * d
        u = Fraction(min(width, max(0, n)), width)
        return u * u * (3 - 2 * u)

    return 108 * (ramp(24, 54) - ramp(82, 100))


def details(program, job, reference):
    require(not job.faults and not job.mismatch, "Use a constant-rate service clock")
    trace = simulate(program, job)
    require(
        digest(bytes(trace.rows)) == reference["rows_sha256"]
        and digest(bytes(trace.events)) == reference["events_sha256"],
        "Changed job",
    )
    start = {e.id: e.ms for e in trace.events if e.code == 3}
    end = {e.id: e.ms for e in trace.events if e.code == 5}
    require(list(start) == list(end) == list(range(1, len(job.lot) + 1)), "Unfinished service")
    require(all(end[k] - v + 1 == job.cycle for k, v in start.items()), "Clock is not uniform")
    rows = []
    for r, display in zip(trace.rows, track(trace.export()), strict=True):
        # Samples precede robot motion on the same millisecond. An idle
        # sample between tickets is a zero, regardless of the next command.
        active = r.part in start and start[r.part] <= r.ms <= end[r.part]
        elapsed = r.ms - start[r.part] if active else 0
        require(r.motion == 1000 * elapsed // job.cycle, "Unexpected service phase")
        direction = -1 if active and job.lot[r.part - 1] == "R" else 1
        exact = direction * horizontal(elapsed, job.cycle)
        shown = direction * horizontal(r.motion, 1000)
        require(abs(float(shown) - display[1] * 1000) <= 0.00000051, "Unexpected plot position")
        rows.append((r.ms, exact, shown, display[1] * 1000))
    pairs = list(pairwise(rows))

    def rates(i):
        return [abs(b[i] - a[i]) / (b[0] - a[0]) for a, b in pairs]

    full, rounded, csv_rate = [rates(i) for i in (1, 2, 3)]
    peak = max(csv_rate)
    index = csv_rate.index(peak)
    require(abs(peak - float(reference["y_sampled"])) <= 1e-9, "Wrong sampled speed")
    require(max(full) <= Fraction(900, job.cycle), "A secant exceeds the continuous peak")
    if job.cycle == 300:
        require(max(full) <= 3 < max(rounded) and peak > 3, "Quantization does not explain crossing")
    return dict(
        scan=job.scan,
        speed=job.speed,
        cycle=job.cycle,
        first_grip=start[1],
        reported_peak_interval=[row[0] for row in pairs[index]],
        exact_secant_peak=round(float(max(full)), 9),
        rounded_progress_peak=round(float(max(rounded)), 9),
        csv_peak=round(peak, 9),
        continuous_peak=900 / job.cycle,
    )


def check():
    folder = ROOT / "results/motion"
    receipt = json.loads((folder / "summary.json").read_text())
    program = compile_st(example("restart").proposed.read_text())
    ref = receipt["witness"]
    witness = details(program, Case.from_dict(ref["case"]), ref)
    targets = []
    with gzip.open(folder / "grid.csv.gz", "rt") as stream:
        for r in csv.DictReader(stream):
            if r["profile_over"] == "0" and r["sampled_over"] == "1":
                job = Case(
                    scan=int(r["scan"]),
                    speed=int(r["speed"]),
                    cycle=int(r["cycle"]),
                    mismatch=int(r["alternate"]),
                )
                require(job.cycle == 300, "Different boundary effect")
                targets.append(details(program, job, r))
    require(len(targets) == 27, "Boundary count changed")
    return dict(grid_sha256=receipt["grid_sha256"], between_scans=witness, boundary=targets)


if __name__ == "__main__":
    result = check()
    save(ROOT / "out/motion-sampling.json", result)
    print("Reconstructed", len(result["boundary"]), "apparent crossings and the missed peak")
