"""Verify one-step minimality, replay both control loops, and export a camera witness."""

import argparse
import csv
import difflib
import gzip
import json
from collections import Counter
from dataclasses import replace
from pathlib import Path

from cellproof.cases import ROOT, Case
from cellproof.inspection import observed_block, run
from cellproof.runtime import canonical, digest, save
from checks.audit import EXPECTED, inspect
from checks.inspection import programs, replay, required
from checks.release import applied
from checks.verify import original_tape, require

ARCHIVE = ROOT / "results/camera-minima.json.gz"
BASE = ROOT / "results/inspection"


def smaller(job, at, width):
    # Enumerate the allowed moves independently. A single tick can only be deleted.
    if width:
        yield job, 0, 0
        if width >= 2:
            yield job, at + 1, width - 1
            yield job, at, width - 1
    for i, item in enumerate(job.faults):
        yield job.without(i), at, width
        if item.span >= 2:
            for start in (item.at + 1, item.at):
                faults = list(job.faults)
                faults[i] = replace(item, at=start, span=item.span - 1)
                yield replace(job, faults=tuple(faults)), at, width
    if len(job.lot) > 1:
        try:
            shortened = replace(job, lot=job.lot[:-1])
        except ValueError:
            return
        if at + width <= shortened.deadline:
            yield shortened, at, width


def contained(smaller, larger):
    return (
        smaller.kind == larger.kind
        and larger.at <= smaller.at
        and smaller.at + smaller.span <= larger.at + larger.span
    )


def check_links(archive, base):
    index, witnesses = archive["index"], archive["witnesses"]
    require(set(index.values()) == set(witnesses), "Extra or missing reduction")
    used = set()
    by_error = Counter()
    group = {}
    for p in range(4, 26):
        for d in json.loads(gzip.decompress((base / f"raw/{p:02d}.json.gz").read_bytes())):
            line = (p - 4) * 4 + d["load"] * 2 + d["law"]
            for cond, tr in d["trials"].items():
                group[line, d["design"], cond] = d["sample"], tr
    with (base / "audit.csv").open() as f:
        for r in csv.DictReader(f):
            if not r["failed"]:
                continue
            line = (int(r["period"]) - 4) * 4 + int(r["load"]) * 2 + int(r["law"])
            ref = (line, r["design"], r["condition"])
            key = "/".join(map(str, (*ref, r["rule"])))
            require(key in index and key not in used, "Unlinked panel failure")
            used.add(key)
            at, trial = group[ref]
            w = witnesses[index[key]]
            original = Case.from_dict(trial["case"])
            mini = Case.from_dict(w["case"])
            require(
                original.lot.startswith(mini.lot)
                and replace(mini, faults=original.faults, lot=original.lot) == original,
                "Changed work order or clock",
            )
            require(
                len({x.kind for x in mini.faults}) == len(mini.faults)
                and all(any(contained(a, b) for b in original.faults) for a in mini.faults),
                "Unrelated background disturbance",
            )
            require(
                (w["width"] == 0 and w["at"] == 0)
                or (at <= w["at"] and w["at"] + w["width"] <= at + trial["width"]),
                "Changed measurement",
            )
            issue = "route" if int(r["wrong"]) else "late"
            require(
                (w["design"], w["wait"], w["repair"], w["symptom"])
                == (r["design"], int(r["intervals"]), required(original.scan), issue),
                "Wrong reduction target",
            )
            require(issue == "route" or int(r["home_ms"]) > int(r["limit_ms"]), "Different failure")
            by_error[issue] += 1
    require(used == set(index), "Extra result credited")
    return dict(by_error)


def signature(tr):
    if any(e.code == 9 for e in tr.events):
        return "route"
    status = inspect(tr)
    if status["home_ms"] and status["home_ms"] > status["limit_ms"]:
        return "late"
    return None


def files(base, design, wait, repair):
    stand = base / "programs" / design
    return [stand / f"wait-{n:02d}.st" for n in (wait, repair)]


def comparison(base, uid, item, compiled):
    seed = {k: v for k, v in item.items() if k not in ("original", "proposed")}
    require(uid == digest(canonical(seed))[:20], "Moved reduction")
    d, n, m = item["design"], item["wait"], item["repair"]
    case = Case.from_dict(item["case"])
    at, width = item["at"], item["width"]
    traces = []
    for k, key in ((n, "original"), (m, "proposed")):
        tr = replay(compiled[d, k], case, at, width, item[key], k)
        traces.append(tr)
    prior, edited = traces
    require(
        signature(prior) == item["symptom"]
        and not inspect(prior)["passed"]
        and inspect(edited)["passed"],
        "No discriminating witness",
    )
    controller, proposal = files(base, d, n, m)
    patch = "".join(
        difflib.unified_diff(
            controller.read_text().splitlines(True),
            proposal.read_text().splitlines(True),
            "a/controller.st",
            "b/controller.st",
        )
    )
    require(patch, "No source change")
    tape = [r.record() for r in prior.rows]
    nominal = original_tape(compiled[d, n], tape)
    changed = original_tape(compiled[d, m], tape)
    require(
        nominal == [r.y[:] for r in prior.rows] and nominal != changed, "No effect on recorded inputs"
    )
    changes = sum(a != b for a, b in zip(nominal, changed, strict=True))
    count = 0
    for smaller_job, s, w in smaller(case, at, width):
        neighbor = run(observed_block(controller.read_text()), smaller_job, s, w)
        require(signature(neighbor) != item["symptom"], "Reducible " + uid)
        count += 1
    return prior, edited, patch, count, changes


def verify(base, archive):
    raw = gzip.decompress(archive.read_bytes())
    doc = json.loads(raw)
    errors = check_links(doc, base)
    compiled = programs(base, json.loads((base / "manifest.json").read_text()))
    counts = Counter()
    checked = 0
    tape_scans = altered = 0
    for i, (uid, item) in enumerate(doc["witnesses"].items(), 1):
        prior, _, _, n, effects = comparison(base, uid, item, compiled)
        tape_scans += len(prior.rows)
        altered += effects
        counts[item["symptom"]] += 1
        checked += n
        if i % 100 == 0:
            print(i, "reduced pairs checked", flush=True)
    return dict(
        requirements=EXPECTED,
        data=digest(raw),
        linked=errors,
        distinct=dict(counts),
        moves=checked,
        recorded_inputs=tape_scans,
        changed_outputs=altered,
        pairs=len(doc["witnesses"]),
    )


def extract(line, design, condition, rule, directory):
    raw = gzip.decompress(ARCHIVE.read_bytes())
    receipt = json.loads((ROOT / "evidence/camera-minima.json").read_text())
    require(
        digest(raw) == receipt["data"] and receipt["requirements"] == EXPECTED, "Reduction archive drift"
    )
    doc = json.loads(raw)
    key = f"{line}/{design}/{condition}/{rule}"
    require(key in doc["index"], "No failing comparison in the bounded panel for this selection")
    uid = doc["index"][key]
    item = doc["witnesses"][uid]
    n, m = item["wait"], item["repair"]
    compiled = programs(
        BASE, json.loads((BASE / "manifest.json").read_text()), {(design, n), (design, m)}
    )
    old, new, delta, moves, effects = comparison(BASE, uid, item, compiled)
    before, after = files(BASE, design, n, m)
    require(not directory.exists(), "Use a new output directory")
    directory.mkdir(parents=True)
    (directory / "controller.st").write_bytes(before.read_bytes())
    (directory / "proposed.st").write_bytes(after.read_bytes())
    (directory / "controller.patch").write_text(delta)
    applied(before, (directory / "controller.patch").resolve(), after, "controller.st", "camera-" + uid)
    save(
        directory / "minimal.json",
        dict(
            case=old.case.to_dict(), at=item["at"], width=item["width"], design=design, wait=n, repair=m
        ),
    )
    save(directory / "original.json", old.export(), compact=True)
    save(directory / "repaired.json", new.export(), compact=True)
    save(
        directory / "verification.json",
        dict(
            index=key,
            id=uid,
            symptom=item["symptom"],
            smaller_cases=moves,
            requirements=EXPECTED,
            original=inspect(old),
            edited=inspect(new),
            original_sha256=old.fingerprint(),
            edited_sha256=new.fingerprint(),
            changed_outputs=effects,
        ),
    )
    return uid


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--base", type=Path, default=BASE)
    cli.add_argument("--archive", type=Path, default=ARCHIVE)
    cli.add_argument("--out", type=Path, default=ROOT / "out/camera-minima.json")
    args = cli.parse_args()
    proof = verify(args.base, args.archive)
    save(args.out, proof)
    print(proof)
