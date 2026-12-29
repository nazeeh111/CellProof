"""Distinguish observationally equivalent programs by transporting private state.

Generate all Boolean predicates of three co-updated latches with fixed
truth values at 000 and 111. The checker predicts every counterfactual by
a truth table, independently of the two compilers and the subset search.
"""

import argparse
import gzip
import json
import subprocess
from collections import Counter
from itertools import combinations, permutations
from pathlib import Path

from cellproof.runtime import ROOT, canonical, digest, save
from checks.audit import EXPECTED
from checks.state_transfer import audit
from checks.verify import require

SOURCE = ROOT / "examples/independent/SortLane.st"
NAMES = list(permutations(range(3)))


def names(index):
    suffixes = NAMES[index % 6]
    return tuple(f"K_{(index * 73 + suffixes[i] * 37 + 201) % 997:03d}" for i in range(3))


def table(index):
    return (0, *(index >> k & 1 for k in range(6)), 1)


def program(index):
    source = SOURCE.read_text()
    bits = names(index)
    enabled = []
    for mask, out in enumerate(table(index)):
        if out:
            literals = [key if mask >> j & 1 else "NOT " + key for j, key in enumerate(bits)]
            enabled.append("(" + " AND ".join(literals) + ")")
    replacements = {
        "suspended, active : BOOL;": ", ".join(sorted(bits)) + ", active : BOOL;",
        "IF suspended THEN": "IF " + " OR ".join(enabled) + " THEN",
        "suspended := NOT active;": "\n".join(key + " := NOT active;" for key in bits),
    }
    for before, after in replacements.items():
        require(source.count(before) == 1, "Unexpected parent controller")
        source = source.replace(before, after)
    return source


def predicted(index, fields):
    words = names(index)
    mask = sum(1 << j for j, word in enumerate(words) if word in fields)
    values = table(index)
    return not values[7 - mask], bool(values[mask])


def check(index, test):
    keys = sorted(["ACTIVE", *names(index)])
    require(
        test["private_words"] == 6 and test["differences"] == 4, "Unexpected private field differences"
    )
    accepted = []
    for k in range(1, 4):
        successful = [list(group) for group in combinations(keys, k) if all(predicted(index, group))]
        if successful:
            accepted = successful
            break
    require(accepted, "No solution in full latch vector")
    expected = [list(g) for size in range(1, k + 1) for g in combinations(keys, size)]
    trials = test["tests"]
    groups = [[c["field"] for c in trial["changes"]] for trial in trials]
    require(groups == expected, "Missing or unexpected comparison")
    for selected, row in zip(groups, trials, strict=True):
        a, b = predicted(index, selected)
        for entry in row["changes"]:
            require(
                [entry["healthy"], entry["incident"]]
                == ([1, 0] if entry["field"] == "ACTIVE" else [0, 1]),
                "Unexpected matched state",
            )
        for outcome, flip, when, posted, all_ids in [
            (row["restore"], a, test["incident_ms"], 1 + int(a), a),
            (row["introduce"], b, test["healthy_ms"], 2 - int(b), not b),
        ]:
            require(
                outcome
                == dict(
                    credited=posted,
                    first_ms=when if flip else None,
                    changed_scans=int(flip),
                    all_ids=all_ids,
                    other_outputs=True,
                ),
                "Boolean truth prediction differs from replay",
            )
        require(row["bidirectional"] == (a and b), "Qualification disagreement")
    require(
        accepted == [key for key, r in zip(groups, trials, strict=True) if r["bidirectional"]],
        "Incomplete minimum set",
    )
    return accepted


def run(folder):
    folder.mkdir(parents=True, exist_ok=True)
    programs = [program(k) for k in range(64)]
    engine = subprocess.run(
        ["node", "experiments/state.mjs"],
        cwd=ROOT,
        input=json.dumps(programs),
        capture_output=True,
        text=True,
    )
    require(engine.returncode == 0, "WebAssembly comparison failed: " + engine.stderr[:2500])
    comparison = json.loads(engine.stdout)
    ref = comparison["reference"]
    require(
        ref["source"] == SOURCE.read_text()
        and ref["signature"]["ticket"] == 2
        and ref["signature"]["credited"] == 1,
        "Wrong receipt",
    )
    audit(ref, ref["source"])
    save(folder / "baseline.json", ref, compact=True)
    sizes = Counter()
    outcomes = Counter()
    records = []
    total = tied = directions = 0
    for index, (source, web) in enumerate(zip(programs, comparison["results"], strict=True)):
        doc = dict(ref, source=source)
        native = audit(doc, source)
        require(native == web, "Native and browser state records differ at " + str(index))
        minimum = check(index, native)
        sizes[len(minimum[0])] += 1
        tied += len(minimum) > 1
        for item in native["tests"]:
            a = item["restore"]["all_ids"]
            b = not item["introduce"]["all_ids"]
            outcomes[
                "both" if a and b else "restores_only" if a else "introduces_only" if b else "neither"
            ] += 1
            total += 1
            directions += int(a or b)
        records.append(
            dict(
                index=index,
                source=source,
                source_sha256=digest(source),
                bits=names(index),
                truth=table(index),
                expected=minimum,
                matched=native,
            )
        )
        if index % 8 == 7:
            print(index + 1, "compiled variants checked", flush=True)
    require(sizes == {1: 37, 2: 19, 3: 8} and total == 450, "Unexpected cardinality distribution")
    raw = "".join(canonical(row) + "\n" for row in records).encode()
    (folder / "variants.jsonl.gz").write_bytes(gzip.compress(raw, mtime=0))
    result = dict(
        requirements=EXPECTED,
        parent=digest(SOURCE.read_bytes()),
        baseline=digest((folder / "baseline.json").read_bytes()),
        rows=digest(raw),
        programs=len(records),
        attempts=total,
        tapes_per_compiler=2 * total,
        minimum_fields=dict(sizes),
        tied=tied,
        outcomes=dict(outcomes),
        either_direction=directions,
        scans_per_tape=len(ref["original"]["rows"]),
    )
    save(folder / "summary.json", result)
    print(result, flush=True)
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=ROOT / "out/state")
    parser.add_argument("--compare", action="store_true")
    args = parser.parse_args()
    run(args.out)
    if args.compare:
        for name in ("baseline.json", "summary.json", "variants.jsonl.gz"):
            p, q = (args.out / name).read_bytes(), (ROOT / "results/state" / name).read_bytes()
            if name.endswith(".gz"):
                p, q = gzip.decompress(p), gzip.decompress(q)
            require(p == q, "Archived state challenge differs in " + name)
