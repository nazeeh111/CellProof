"""Reduce each wrong route and late return in the inspection panel."""

import argparse
import csv
import gzip
import json
from dataclasses import dataclass, replace
from functools import lru_cache
from pathlib import Path

from cellproof.cases import ROOT, Case, Fault
from cellproof.inspection import guard, intervals, observed_block, run
from cellproof.inspection_demo import tape
from cellproof.runtime import canonical, digest
from checks.audit import inspect


@dataclass(frozen=True)
class Trial:
    job: Case
    at: int
    width: int

    def serialize(self):
        return dict(case=self.job.to_dict(), at=self.at, width=self.width)

    def steps(self):
        # Removing a condition is tested before nibbling away its edges.
        if self.width:
            yield Trial(self.job, 0, 0)
        for i in range(len(self.job.faults)):
            yield replace(self, job=self.job.without(i))
        if len(self.job.lot) > 1:
            end = 1500 * (len(self.job.lot) - 1) + 450
            if self.at + self.width <= end and all(f.at + f.span <= end for f in self.job.faults):
                yield replace(self, job=replace(self.job, lot=self.job.lot[:-1]))
        if self.width > 1:
            for shift in (0, 1):
                yield replace(self, at=self.at + shift, width=self.width - 1)
        for i, f in enumerate(self.job.faults):
            if f.span > 1:
                for shift in (0, 1):
                    cut = Fault(f.kind, f.at + shift, f.span - 1)
                    yield replace(
                        self,
                        job=replace(
                            self.job, faults=(*self.job.faults[:i], cut, *self.job.faults[i + 1 :])
                        ),
                    )


@lru_cache(None)
def block(design, wait):
    return observed_block(guard(design, wait))


def launch(design, wait, t):
    return run(block(design, wait), t.job, t.at, t.width)


@lru_cache(None)
def has(design, wait, trial, symptom):
    trace = launch(design, wait, trial)
    wrong = any(e.code == 9 for e in trace.events)
    if symptom == "route":
        return wrong
    if symptom != "late" or wrong:
        return False
    result = inspect(trace)
    return result["home_ms"] is not None and result["home_ms"] > result["limit_ms"]


def shrink(design, wait, trial, symptom):
    if not has(design, wait, trial, symptom):
        raise ValueError("Missing starting failure")
    while True:
        next_trial = next((t for t in trial.steps() if has(design, wait, t, symptom)), None)
        if next_trial is None:
            return trial
        trial = next_trial


def read_records(folder):
    manifest = json.loads((folder / "manifest.json").read_text())
    for p in range(4, 26):
        buf = gzip.decompress((folder / f"raw/{p:02d}.json.gz").read_bytes())
        if digest(buf) != manifest["observations"][str(p)]:
            raise ValueError("Changed input")
        for doc in json.loads(buf):
            line = (p - 4) * 4 + 2 * doc["load"] + doc["law"]
            for label, record in doc["trials"].items():
                case = Case.from_dict(record["case"])
                width = record["width"]
                yield (line, doc["design"], label), Trial(case, doc["sample"] if width else 0, width)


def collect(folder, out):
    trials = dict(read_records(folder))
    sources = {}
    witnesses = {}
    with (folder / "audit.csv").open() as f:
        for item in csv.DictReader(f):
            if not item["failed"]:
                continue
            line = (int(item["period"]) - 4) * 4 + 2 * int(item["load"]) + int(item["law"])
            design, condition, rule = item["design"], item["condition"], item["rule"]
            trial = trials[line, design, condition]
            symptom = "route" if int(item["wrong"]) else "late"
            wait = int(item["intervals"])
            mini = shrink(design, wait, trial, symptom)
            repair = intervals(mini.job.scan)
            seed = dict(design=design, wait=wait, repair=repair, symptom=symptom, **mini.serialize())
            uid = digest(canonical(seed))[:20]
            key = f"{line}/{design}/{condition}/{rule}"
            if key in sources:
                raise ValueError("Duplicate observation")
            sources[key] = uid
            if uid not in witnesses:
                old = launch(design, wait, mini)
                new = launch(design, repair, mini)
                if inspect(old)["passed"] or not inspect(new)["passed"]:
                    raise ValueError("Reduced comparison fails to discriminate")
                witnesses[uid] = dict(**seed, original=tape(old), proposed=tape(new))
            if len(sources) % 100 == 0:
                print(len(sources), "failures reduced", len(witnesses), "distinct", flush=True)
    out.parent.mkdir(parents=True, exist_ok=True)
    data = canonical(dict(index=sources, witnesses=witnesses)).encode()
    out.write_bytes(gzip.compress(data, compresslevel=9, mtime=0))
    print(
        len(sources),
        "linked to",
        len(witnesses),
        "distinct reduced comparisons",
        digest(data),
        flush=True,
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, default=ROOT / "results/inspection")
    parser.add_argument("--out", type=Path, default=ROOT / "out/camera-minima.json.gz")
    args = parser.parse_args()
    collect(args.source, args.out)
