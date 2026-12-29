"""Recompute the receipt-attribution paper's tables from the reported trials."""

import gzip
import json
from collections import Counter
from itertools import combinations

from cellproof.cases import ROOT
from cellproof.runtime import digest
from checks.audit import EXPECTED
from checks.imported import frozen
from checks.verify import require

ARCHIVE = ROOT / "results/state"
EXAMPLES = ROOT / "evidence/imported"
RESERVE = ROOT / "results/imported"


def read(path):
    return json.loads(path.read_bytes())


def cases():
    # Independently enumerate all explanations from each recorded truth vector,
    # without consulting the search, proposal or variant generator.
    raw = gzip.decompress((ARCHIVE / "variants.jsonl.gz").read_bytes())
    head = read(ARCHIVE / "summary.json")
    require(digest(raw) == head["rows"] and head["requirements"] == EXPECTED, "Unverified truth panel")
    require(digest((ARCHIVE / "baseline.json").read_bytes()) == head["baseline"], "Changed control")
    rows = [json.loads(line) for line in raw.splitlines()]
    require(
        len(rows) == len({tuple(row["truth"]) for row in rows}) == 64,
        "Duplicate or missing truth vectors",
    )
    choices = Counter()
    directions = Counter()
    tied = 0
    for index, item in enumerate(rows):
        require(
            digest(item["source"]) == item["source_sha256"] and item["index"] == index,
            "Misidentified controller",
        )
        v = item["truth"]
        require(v[0] == 0 and v[7] == 1 and len(v) == 8 and set(v) == {0, 1}, "Endpoint mismatch")
        require(int("".join(str(x) for x in v[1:-1][::-1]), 2) == index, "Wrong interior labels")
        fields = item["bits"]
        success = [n for n in range(1, 8) if v[n] == 1 and v[7 - n] == 0]
        distance = min(n.bit_count() for n in success)
        predicted = {
            tuple(sorted(fields[k] for k in range(3) if n & (1 << k)))
            for n in success
            if n.bit_count() == distance
        }
        choices[distance] += 1
        tied += len(predicted) > 1
        tests = item["matched"]["tests"]
        actual = set()
        tried = []
        for trial in tests:
            changed = tuple(x["field"] for x in trial["changes"])
            tried.append(changed)
            a = trial["restore"]
            b = trial["introduce"]
            require(a["other_outputs"] and b["other_outputs"], "Unexpected motion or counter change")
            rest, ind = a["all_ids"], b["credited"] == 1
            require((rest and ind) == trial["bidirectional"], "Inconsistent exchange")
            directions[(rest, ind)] += 1
            if trial["bidirectional"]:
                actual.add(changed)
        require(
            actual == predicted and set(map(tuple, item["expected"])) == actual, "Disagreement over ties"
        )
        universe = sorted([*fields, "ACTIVE"])
        every = {vals for w in range(1, distance + 1) for vals in combinations(universe, w)}
        require(len(every) == len(tried) and set(tried) == every, "Incomplete test level")
    require(tied == 17 and choices == {1: 37, 2: 19, 3: 8}, "Unexpected minimum distribution")
    require(
        directions == {(True, True): 83, (True, False): 114, (False, True): 114, (False, False): 139},
        "Unexpected outcomes",
    )
    require(
        head["tied"] == tied and head["attempts"] == 450 and head["tapes_per_compiler"] == 900,
        "Summary disagrees",
    )
    return choices, directions


def macro(name, rows):
    return "\\newcommand{\\" + name + "}{%\n" + "\\\\\n".join(rows) + "\\\\%\n}\n"


def numeric_tables():
    sizes, directions = cases()
    meta = frozen()
    event_rows = []
    timing_rows = []
    holdout = []
    names = ["ParcelStation", "SortLane", "Weiche"]
    for key, label in zip(names, ("Cached", "One scan", "Timed"), strict=True):
        base = EXAMPLES / key
        doc = read(base / "record.json")
        data = read(base / "state.json")
        source = (ROOT / "examples/independent" / (key + ".st")).read_bytes()
        require(doc["source"].encode() == source, "Original source changed")
        native = read(RESERVE / (key + "-native.json"))
        require(
            native["requirements"] == EXPECTED
            and native["accepted"]
            and native["original_sha256"] == digest(source)
            and native["candidate_sha256"] == digest((base / "proposed.st").read_bytes()),
            "Trace review",
        )
        require(
            native["wrong_credit"] == doc["signature"] and native["same_motion_and_inputs"],
            "Wrong signature",
        )
        hit = doc["signature"]
        i = hit["at"] // doc["job"]["scan"]
        observation = doc["original"]["rows"][i]
        drop = next(e for e in doc["original"]["events"] if e[1] == "deposit" and e[2] == hit["ticket"])
        require(
            drop[0] < observation[0] - observation[1]
            and observation[23] == hit["ticket"]
            and observation[31] == hit["credited"],
            "Unmatched item",
        )
        pulse = doc["job"]["faults"][0]
        require(doc["job"]["lot"] == doc["initial"]["lot"][: len(doc["job"]["lot"])], "Prefix changed")
        event_rows.append(
            f"{label} & {doc['job']['lot']} & {drop[0]} & {pulse['at']} & {pulse['span']} & {hit['at']} & {hit['ticket']} $\\to$ {hit['credited']}"
        )
        t = native["transfer"]
        require(len(t) == 12 and all(r["control"] for r in t), "Timing control failed")
        measures = [
            str(sum(row[col] is True for row in t)) if all(row[col] is not None for row in t) else "---"
            for col in ("clock", "aligned", "expired")
        ]
        timing_rows.append(label + " & " + " & ".join(measures))
        require(
            len([test for test in data["tests"] if test["bidirectional"]]) == 1,
            "Unexpected explanations",
        )
        report = read(RESERVE / (key + "-challenge.json"))
        raw = gzip.decompress((RESERVE / (key + ".jsonl.gz")).read_bytes())
        require(
            report["raw"] == digest(raw)
            and report["seed"] == meta["seed"]
            and report["requirements"] == EXPECTED,
            "Wrong reserve data",
        )
        require(report["candidate"] == native["candidate_sha256"], "Different candidate")
        rows = list(map(json.loads, raw.splitlines()))
        counts = Counter(row["panel"] for row in rows)
        require(counts == {"orders": 252, "independent": 24, "reserved": 76}, "Panel incomplete")
        require(
            all(r["passed"] and r["tape"] and r["unchanged_motion"] for r in rows),
            "Failed independent check",
        )
        failures = [r for r in rows if not r["original"]["passed"]]
        require(
            all(
                r["original"]["final"][:2] == r["original"]["trays"] and "A04" in r["original"]["rules"]
                for r in failures
            ),
            "Other symptom",
        )
        numbers = Counter(r["panel"] for r in failures)
        holdout.append(
            label
            + " & "
            + " & ".join(str(numbers[k]) for k in ("reserved", "orders", "independent"))
            + " & "
            + str(len(rows))
        )
    return (
        "%% Generated by tools.attribution_data from the trial records\n"
        + macro("ExampleRows", event_rows)
        + macro("TimingRows", timing_rows)
        + macro("PanelRows", holdout)
        + macro(
            "SizeRows",
            [f"{n} & {sizes[n]} & {sum(sizes[k] for k in sizes if k <= n)}" for n in range(1, 4)],
        )
        + macro(
            "ExchangeRows",
            [
                f"{name} & {directions[a, b]}"
                for name, a, b in [
                    ("Both directions", True, True),
                    ("Restores only", True, False),
                    ("Introduces only", False, True),
                    ("Neither", False, False),
                ]
            ],
        )
    )


if __name__ == "__main__":
    (ROOT / "paper/attribution/tables.tex").write_text(numeric_tables())
