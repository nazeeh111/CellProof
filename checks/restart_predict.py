"""Challenge an input-only late-save rule and locate a link-only example."""

import csv
import gzip
import json
from dataclasses import replace

from cellproof.cases import ROOT, Case, Fault
from cellproof.reboot import probes, replay
from cellproof.restart_trigger import vulnerable
from cellproof.retention import BASE
from cellproof.runtime import compile_st, save, simulate
from checks.audit import EXPECTED, inspect
from checks.restart_panel import expand, reconstruct
from checks.verify import require


def predict(trace):
    return list(vulnerable(r.x for r in trace.rows))


def historical():
    stats = {}
    errors = []
    for name in ("primary", "reserved"):
        scanned = hits = 0
        with gzip.open(ROOT / f"results/restarts/{name}.jsonl.gz", "rt") as f:
            for line in f:
                doc = json.loads(line)
                job = Case.from_dict(doc["case"])
                t = reconstruct(job, doc["baseline"])
                n = len(t.rows)
                mask = expand(doc["runs"]["late"]["probe"], n)
                expected = [i for i, value in enumerate(mask) if value & 1]
                require(expected == predict(t), "Unexplained delayed restore error")
                for i in expected:
                    errors.append(
                        dict(key=doc["key"], at=t.rows[i].ms, case=job.to_dict(), image=t.rows[i].x[:])
                    )
                scanned += n - 1
                hits += len(expected)
        stats[name] = dict(compared=scanned, positives=hits)
    return stats, errors


def blackout_cases():
    # The prediction is retrospective. This challenge builds new, off-line
    # link-only inputs before testing the delayed controller. The interruption
    # starts after the acquired sample, even if its delivery is still pending.
    reference = compile_st(BASE.read_text())
    for law in (0, 1):
        for period in range(4, 26):
            for rx in (1, 9, 17):
                for kind in ("G", "R"):
                    plain = Case(lot=kind, scan=period, bus=7, rx=rx, mismatch=law)
                    clean = simulate(reference, plain)
                    first = next(r for r in clean.rows if r.x[0] and r.x[1] and r.x[13] == 1)
                    last = first.ms - first.age
                    variant = replace(plain, faults=(Fault("link", last + 1, 70),))
                    t = simulate(reference, variant)
                    require(inspect(t)["passed"], "No-reset link challenge failed")
                    i = first.ms // period + 1
                    require(t.rows[i - 1].x[:] == first.x[:], "Different observation at credit")
                    predicted = predict(t)
                    require(
                        predicted == ([i] if first.age + period > 42 else []),
                        "Prediction misses threshold",
                    )
                    yield variant, t, i, predicted, first.age


def link_panel(dest):
    cases = []
    witness = None
    for job, ref, i, hits, age in blackout_cases():
        mask, _ = probes(ref, "late")
        actual = [j for j, x in enumerate(mask) if x & 1]
        require(hits == actual, "Delayed decoder does not match predicted boundaries")
        cut = job.scan * i
        late, _ = replay(job, "late", [cut])
        repaired, _ = replay(job, "tray", [cut])
        before, after = inspect(late), inspect(repaired)
        require(
            after["passed"]
            and bytes(repaired.rows) == bytes(ref.rows)
            and bytes(repaired.events) == bytes(ref.events),
            "Intact restore failed",
        )
        require((not before["passed"]) == bool(hits), "Unexpected link trial verdict")
        if hits:
            require(
                set(before["failures"]) == {"A04"} and before["failures"]["A04"]["ms"] == cut,
                "Unexpected failure",
            )
            if witness is None:
                witness = job, cut
        cases.append(
            dict(
                plant=job.mismatch,
                lot=job.lot,
                scan=job.scan,
                rx=job.rx,
                link_start=job.faults[0].at,
                cut=cut,
                age_at_credit=age,
                age_at_restart=late.rows[i].age,
                boundaries=len(mask) - 1,
                predicted=int(bool(hits)),
                late_pass=int(before["passed"]),
                intact_pass=int(after["passed"]),
            )
        )
    require(witness is not None, "No communications-only challenge")
    job, cut = witness
    ref = compile_st(BASE.read_text())
    # Keep the cut, clocks and grade. Find a shortest subinterval of
    # this blackout that preserves the ledger failure and the clean control.
    f = job.faults[0]
    candidates = 0
    for width in range(1, f.span + 1):
        for start in range(f.at, f.at + f.span - width + 1):
            c = replace(job, faults=(Fault("link", start, width),))
            candidates += 1
            base = simulate(ref, c)
            if cut // job.scan not in predict(base):
                continue
            left = replay(c, "late", [cut])[0]
            bad = inspect(left)
            if bad["passed"] or not inspect(base)["passed"]:
                continue
            right = replay(c, "tray", [cut])[0]
            require(
                inspect(right)["passed"] and bytes(base.rows) == bytes(right.rows),
                "Unrepaired link witness",
            )
            with (dest / "blackout.csv").open("w", newline="") as stream:
                w = csv.DictWriter(stream, fieldnames=cases[0], lineterminator="\n")
                w.writeheader()
                w.writerows(cases)
            return dict(
                jobs=len(cases),
                boundaries=sum(t["boundaries"] for t in cases),
                predicted=sum(t["predicted"] for t in cases),
                late_failures=sum(1 - t["late_pass"] for t in cases),
                intact_pass=sum(t["intact_pass"] for t in cases),
                first=job.to_dict(),
                minimal=c.to_dict(),
                cut_ms=cut,
                subintervals_tried=candidates,
                late=bad,
                intact=inspect(right),
            )
    raise ValueError("Challenge reduction lost witness")


def run(dest):
    dest.mkdir(parents=True, exist_ok=True)
    stats, errors = historical()
    print(stats, flush=True)
    report = dict(requirements=EXPECTED, panels=stats, hits=errors, link=link_panel(dest))
    save(dest / "prediction.json", report)
    print(report["link"])
    return report


if __name__ == "__main__":
    run(ROOT / "out/restart-predict")
