"""Paired, source-profile resampling for the frozen sensor-replay study."""

import argparse
import csv
import json
from collections import Counter, defaultdict
from pathlib import Path
from random import Random
from statistics import mean

from cellproof.cases import ROOT
from cellproof.runtime import digest, save
from checks.retime import FAMILIES, MODES, unpack
from checks.verify import require

RNG = 904213
RESAMPLES = 10000


def contrast(pairs):
    by = defaultdict(list)
    for pair in pairs:
        s = pair["milestone"]["profile"]
        by[s].append(int(pair["milestone"]["supported"]) - int(pair["clock"]["supported"]))
    groups = [(sum(vals), len(vals)) for _, vals in sorted(by.items())]
    require(len(groups) == 24, "Incomplete resampling units")
    r = Random(RNG)
    estimates = []
    for _ in range(RESAMPLES):
        sample = r.choices(groups, k=len(groups))
        estimates.append(sum(x for x, n in sample) / sum(n for x, n in sample))
    estimates.sort()
    return dict(
        fraction=sum(x for x, n in groups) / sum(n for x, n in groups),
        low=estimates[249],
        high=estimates[9749],
        equal_profiles=mean(x / n for x, n in groups),
        profiles_positive=sum(x > 0 for x, n in groups),
        profiles_negative=sum(x < 0 for x, n in groups),
        profiles_tied=sum(x == 0 for x, n in groups),
    )


def counts(pairs):
    totals = {m: sum(int(p[m]["supported"]) for p in pairs) for m in MODES}
    change = Counter(
        (a, b)
        for a, b in [(int(p["clock"]["supported"]), int(p["milestone"]["supported"])) for p in pairs]
    )
    return dict(
        n=len(pairs),
        **totals,
        both=change[1, 1],
        neither=change[0, 0],
        gains=change[0, 1],
        losses=change[1, 0],
    )


def read_all(base):
    audit = base / "audit.csv"
    verification = json.loads((base / "checks.json").read_text())
    require(digest(audit.read_bytes()) == verification["audit_sha256"], "Changed verdicts")
    origins = {}
    for seed in range(1200, 1224):
        source = unpack(base / f"source/{seed}.json.gz")
        for entry in source["entries"]:
            require(entry["id"] not in origins, "Repeated ID")
            origins[entry["id"]] = entry["origins"]
    by_family = {f: defaultdict(dict) for f in FAMILIES}
    with audit.open() as f:
        for d in csv.DictReader(f):
            pair = by_family[d["target"]][d["id"]]
            mode = d["policy"]
            require(mode not in pair and mode in MODES and d["id"] in origins, "Bad pairing")
            require(d["supported"] == str(int(d["reason"] == "supported")), "Verdict drift")
            require(len(origins[d["id"]]) == int(d["links"]), "Source multiplicity")
            if mode == "clock":
                require(d["onset_ms"] == d["source_ms"], "Clock moved")
            if d["signal"] != "clock" and d["onset_ms"]:
                require(
                    int(d["delay_ms"]) > 0
                    and int(d["observed_ms"]) + int(d["delay_ms"]) == int(d["onset_ms"]),
                    "Noncausal rule",
                )
            pair[mode] = d
    for family, items in by_family.items():
        require(items.keys() == origins.keys() and len(items) == 840, "Missing rows")
        for pair in items.values():
            require(set(pair) == set(MODES), "Unmatched policies")
            for k in (
                "profile",
                "project",
                "source_ms",
                "width_ms",
                "kind",
                "source_signature",
                "baseline_failures",
            ):
                require(len({p[k] for p in pair.values()}) == 1, "Scenario drift")
    return by_family, origins, verification["totals"]


def report(base):
    by_family, origins, account = read_all(base)
    result = dict(
        plan="experiments/replay-protocol.md",
        resamples=RESAMPLES,
        seed=RNG,
        accounting=account,
        targets={},
    )
    for family, group in by_family.items():
        pairs = list(group.values())
        projects = sorted({p["clock"]["project"] for p in pairs})
        stats = dict(
            total=counts(pairs),
            by_project={},
            reasons={},
            fallback={},
            changed_onsets={},
            missing_edit_triggers={},
            edited_failures={},
            by_source={},
            by_policy={},
        )
        for proj in projects:
            stats["by_project"][proj] = counts([p for p in pairs if p["clock"]["project"] == proj])
        for m in MODES:
            rows = [pair[m] for pair in pairs]
            stats["reasons"][m] = dict(Counter(p["reason"] for p in rows))
            stats["fallback"][m] = sum(m != "clock" and r["signal"] == "clock" for r in rows)
            stats["changed_onsets"][m] = sum(
                bool(r["onset_ms"]) and r["source_ms"] != r["onset_ms"] for r in rows
            )
            stats["missing_edit_triggers"][m] = sum(
                bool(r["onset_ms"]) and not r["edited_onset_ms"] for r in rows
            )
            stats["edited_failures"][m] = sum(bool(r["edited_failures"]) for r in rows)
        for key, names, column in [
            ("by_source", ("joint", "collapsed"), 2),
            ("by_policy", ("conventional", "coverage", "symbolic", "adaptive"), 1),
        ]:
            for name in names:
                stats[key][name] = counts(
                    [
                        group[uid]
                        for uid, links in origins.items()
                        for link in links
                        if link[column] == name
                    ]
                )
        result["targets"][family] = stats
    result["primary"] = contrast(list(by_family["retuned"].values()))
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, default=ROOT / "out/retime")
    parser.add_argument("--out", type=Path, default=ROOT / "out/retime/summary.json")
    args = parser.parse_args()
    result = report(args.source)
    save(args.out, result)
    for f, v in result["targets"].items():
        print(f, v["total"])
    print(result["primary"])
