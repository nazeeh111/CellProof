"""Post-hoc stress test of selected witnesses with no new search or refitting.

Start from the two published primary views. Keep every candidate, disturbance
and job parameter fixed. Swap only the reference plant law for the alternate.
Misses are retained in the denominator and never reclassified as successes.
"""

import argparse
import csv
import json
from dataclasses import replace
from pathlib import Path

from cellproof.cases import ROOT, Case, Fault
from cellproof.runtime import compile_st, digest, project, save, simulate
from cellproof.screen import screen
from checks.audit import EXPECTED, contract, inspect
from checks.study import NAMES, codes
from checks.verify import require
from experiments.report import read


def evaluate(base, out):
    contract()
    out.mkdir(parents=True, exist_ok=True)
    info = json.loads(read(base, "environment.json"))
    rows = []
    for seed in info["seeds"]:
        raw = read(base, f"discovery/{seed}.json")
        audit = json.loads(read(base, f"audit/{seed}.json"))
        require(digest(raw) == audit["discovery_sha256"], "Trial/decision mismatch")
        data = json.loads(raw)
        require(
            seed == audit["id"] == data["id"] and audit["requirements"] == EXPECTED,
            "Wrong profile or acceptance requirements",
        )
        target = Case.from_dict(data["reference"])
        require(target.mismatch == 0, "Expected the nominal law in the main comparison")
        for d, v in zip(data["trials"], audit["trials"], strict=True):
            require(all(d[k] == v[k] for k in ("view", "project", "method")), "Unpaired trial")
            if d["view"] not in ("joint", "collapsed"):
                continue
            result = dict(
                profile=seed,
                project=d["project"],
                policy=d["method"],
                view=d["view"],
                originally_accepted=int(v["accepted"]),
                index=None,
                signature=None,
                shifted=None,
                original_failures=None,
                edit_failures=None,
                retained=0,
                edit_pass=None,
            )
            if v["accepted"]:
                proof = d["proposal"]
                i = proof["index"]
                case = target
                signature = d["calibration_target"]
                if i:
                    choice = d["tests"][i - 1]
                    case = replace(target, faults=(Fault(choice["kind"], choice["at"], choice["span"]),))
                    signature = choice["target"]
                before = compile_st(project(d["project"]))
                entry = simulate(before, case)
                finding = screen(entry)
                require(
                    entry.fingerprint() == proof["entry_digest"]
                    and finding
                    and finding.code == signature
                    and not inspect(entry)["passed"],
                    "Original no longer matches",
                )
                require(
                    proof["candidate"] in audit["candidates"]
                    and audit["candidates"][proof["candidate"]]["ok"]
                    and v["replay"]["ok"],
                    "Missing candidate acceptance",
                )
                source = read(base, "proposals/" + proof["candidate"] + ".st")
                require(digest(source) == proof["candidate"], "Candidate drift")
                changed = replace(case, mismatch=1)
                faulty = simulate(before, changed)
                repaired = simulate(compile_st(source.decode()), changed)
                original_verdict = inspect(faulty)
                edit_verdict = inspect(repaired)
                symptom = screen(faulty)
                same = bool(symptom and symptom.code == signature and not original_verdict["passed"])
                result.update(
                    index=i,
                    signature=signature,
                    shifted=symptom.code if symptom else "",
                    original_failures=codes(original_verdict),
                    edit_failures=codes(edit_verdict),
                    retained=int(same and edit_verdict["passed"]),
                    edit_pass=int(edit_verdict["passed"]),
                )
            rows.append(result)
        print(seed, " complete", flush=True)
    totals = summarize(rows, info["seeds"], info["methods"])
    with (out / "transfer.csv").open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=rows[0].keys(), lineterminator="\n")
        w.writeheader()
        w.writerows(rows)
    save(out / "transfer.json", totals)
    return totals


def summarize(rows, seeds, methods):
    totals = {}
    pairs = {}
    for view in ("joint", "collapsed"):
        cases = [q for q in rows if q["view"] == view]
        totals[view] = dict(
            jobs=len(cases),
            accepted=sum(q["originally_accepted"] for q in cases),
            retained=sum(q["retained"] for q in cases),
            edited_failures=sum(q["edit_pass"] == 0 for q in cases),
            original_still_fails=sum(bool(q["original_failures"]) for q in cases),
        )
        for q in cases:
            k = q["profile"], q["project"], q["policy"]
            pair = pairs.setdefault(k, {})
            require(view not in pair, "Duplicate transfer record")
            pair[view] = q
    require(
        set(pairs) == {(s, n, m) for s in seeds for n in NAMES for m in methods}
        and all(len(p) == 2 for p in pairs.values()),
        "Incomplete transfer pairs",
    )
    both = [p for p in pairs.values() if all(r["originally_accepted"] for r in p.values())]
    totals["common_successes"] = {
        "jobs": len(both),
        **{v: sum(p[v]["retained"] for p in both) for v in ("joint", "collapsed")},
    }
    totals["by_project"] = {}
    for name in NAMES:
        totals["by_project"][name] = {}
        for view in ("joint", "collapsed"):
            subset = [p[view] for (s, n, m), p in pairs.items() if n == name]
            totals["by_project"][name][view] = {
                "accepted": sum(q["originally_accepted"] for q in subset),
                "retained": sum(q["retained"] for q in subset),
            }
    return totals


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, default=ROOT / "results/raw")
    parser.add_argument("--out", type=Path, default=ROOT / "out/transfer")
    a = parser.parse_args()
    print(evaluate(a.source, a.out))
