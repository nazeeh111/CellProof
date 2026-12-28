"""Summarize the raw matched campaigns. Python standard library only."""

import argparse
import csv
import gzip
import json
from collections import Counter, defaultdict
from hashlib import sha256
from pathlib import Path
from random import Random
from statistics import mean, median

from cellproof.cases import ROOT
from cellproof.runtime import save
from checks.audit import EXPECTED


def read(base, name):
    path = base / name
    return (
        gzip.decompress(Path(str(path) + ".gz").read_bytes())
        if not path.is_file()
        else path.read_bytes()
    )


def load(base):
    info = json.loads(read(base, "environment.json"))
    rows = []
    storage = []
    for s in info["seeds"]:
        raw = read(base, f"discovery/{s}.json")
        logged = json.loads(read(base, f"audit/{s}.json"))
        if sha256(raw).hexdigest() != logged["discovery_sha256"] or logged["requirements"] != EXPECTED:
            raise ValueError("Record mismatch")
        trials = json.loads(raw)
        storage.append(logged)
        obs = logged["baseline"]
        for t, a in zip(trials["trials"], logged["trials"], strict=True):
            if any(t[k] != a[k] for k in ("project", "method", "view")):
                raise ValueError("Pairing error")
            proof = t["proposal"]
            ok = a["accepted"]
            positive = not obs[t["project"]]["ok"]
            tests = t["tests"]
            prefix = proof["index"] if proof else 14
            receipt = a.get("replay", {})
            cost = a["cost_ns"] / 1e6

            def count(key):
                return sum(bool(z[key]) for z in tests)

            hold = logged["candidates"].get(proof["candidate"] if proof else "", {})
            if (
                hold
                and sha256(read(base, "proposals/" + proof["candidate"] + ".st")).hexdigest()
                != proof["candidate"]
            ):
                raise ValueError("Changed candidate")
            screen_negative = sum(
                bool(d) and not q["discovery"] for d, q in zip(a["model_contract"], tests)
            )
            ref_negative = sum(
                bool(d) and not q["target"] for d, q in zip(a["reference_contract"], tests)
            )
            rt = receipt.get("completion_ms")
            first = t["first_model_positive"]
            rows.append(
                dict(
                    profile=s,
                    method=t["method"],
                    project=t["project"],
                    view=t["view"],
                    nominal=int(bool(a["nominal_model_contract"])),
                    nominal_target=int(bool(a["nominal_reference_contract"])),
                    nominal_screen=int(bool(t["calibration_discovery"])),
                    reserved_positive=int(positive),
                    screen_positive=count("discovery"),
                    reference_positive=count("target"),
                    model_false_clear=sum(not z["discovery"] and bool(z["target"]) for z in tests),
                    model_false_alarm=sum(bool(z["discovery"]) and not z["target"] for z in tests),
                    discovery_contract_negative_alerts=screen_negative,
                    reference_contract_negative_alerts=ref_negative,
                    model_contract_fail=sum(map(bool, a["model_contract"])),
                    target_contract_fail=sum(map(bool, a["reference_contract"])),
                    first_alert=first if first is not None else -1,
                    confirmed=int(proof is not None),
                    strict=int(a["strict"]),
                    accepted=int(ok),
                    missed=int(positive and not ok),
                    false_assurance=int(positive and first is None),
                    unaccepted=int(bool(proof) and not ok),
                    capped=prefix if ok else 15,
                    first_only=prefix if a["strict"] else 15,
                    at120=int(ok and a["calls"] <= 120),
                    at140=int(ok and a["calls"] <= 140),
                    coverage=t["coverage"],
                    coverage_pct=100 * t["coverage"] / len(info["features"]),
                    throughput=3000 / rt if ok and rt else 0,
                    useful_rate=mean(
                        [
                            3000 / z["target_home_ms"] if not f and z["target_home_ms"] else 0
                            for z, f in zip(tests, a["reference_contract"])
                        ]
                    ),
                    calibration_ms=(t["calibration_ns"] + t["calibration_check_ns"]) / 1e6,
                    planning_ms=t["initialization_ns"] / 1e6,
                    search_ms=t["discovery_ns"] / 1e6,
                    reference_ms=t["replay_ns"] / 1e6,
                    prefix_ms=(proof["prefix_ns"] / 1e6 if proof else cost),
                    reduction_ms=proof["shrink_ns"] / 1e6 if proof else 0,
                    reduction_calls=proof["shrink_calls"] if proof else 0,
                    drafting_ms=proof["proposal_ns"] / 1e6 if proof else 0,
                    drafting_calls=proof["proposal_calls"] if proof else 0,
                    holdout_ms=hold.get("ns", 0) / 1e6,
                    closed_ms=receipt.get("closed_ns", 0) / 1e6,
                    tape_ms=receipt.get("tape_ns", 0) / 1e6,
                    tape_scans=receipt.get("tape_scans", 0),
                    cost_ms=cost,
                    calls=a["calls"],
                    sim_ms=a["sim_ms"],
                    full_search_calls=a["full_search_calls"],
                    full_search_sim_ms=a["full_search_ms"],
                )
            )
    return info, rows, storage


def summarize(rows):
    result = {"n": len(rows)}
    for k in (
        "nominal",
        "nominal_screen",
        "reserved_positive",
        "confirmed",
        "accepted",
        "strict",
        "missed",
        "false_assurance",
        "model_false_clear",
        "model_false_alarm",
        "unaccepted",
        "at120",
        "at140",
        "screen_positive",
        "reference_positive",
        "discovery_contract_negative_alerts",
        "reference_contract_negative_alerts",
        "model_contract_fail",
        "target_contract_fail",
    ):
        result[k] = sum(t[k] for t in rows)
    for k in ("capped", "first_only", "coverage_pct", "calls", "sim_ms", "useful_rate"):
        result[k] = round(mean(t[k] for t in rows), 5)
    for k in ("cost_ms", "search_ms", "reference_ms", "planning_ms"):
        result["median_" + k] = round(median(t[k] for t in rows), 4)
    good = [r for r in rows if r["accepted"]]
    result["accepted_median_ms"] = round(median(t["cost_ms"] for t in good), 4) if good else None
    result["accepted_throughput"] = round(mean(t["throughput"] for t in good), 5) if good else None
    return result


def contrast(rows, method=None, metric="capped", restrict=False):
    bad = {(t["profile"], t["project"]) for t in rows if t["nominal"]}
    diffs = defaultdict(dict)
    for r in rows:
        if method and r["method"] != method:
            continue
        if restrict and (r["profile"], r["project"]) in bad:
            continue
        key = (r["profile"], r["method"], r["project"])
        diffs[key][r["view"]] = r[metric]
    groups = defaultdict(list)
    for key, d in diffs.items():
        groups[key[0]].append(d["collapsed"] - d["joint"])
    cluster = [mean(g) for g in groups.values()]
    rng = Random(428341)
    b = sorted(sum(rng.choices(cluster, k=len(cluster))) / len(cluster) for _ in range(10000))
    score = [x for v in groups.values() for x in v]
    return dict(
        pairs=len(diffs),
        estimate=round(mean(cluster), 6),
        low=round(b[249], 6),
        high=round(b[9749], 6),
        better=sum(x > 0 for x in score),
        worse=sum(x < 0 for x in score),
        tied=score.count(0),
    )


def paired_laws(storage):
    out = {}
    for kind in ["baseline", "candidates"]:
        counts = Counter()
        for profile in storage:
            for record in profile[kind].values():
                outcomes = record["outcomes"]
                for a, b in zip(outcomes[::2], outcomes[1::2], strict=True):
                    if a["case"][:-1] != b["case"][:-1]:
                        raise ValueError("Mismatched pairs")
                    counts[
                        ("both" if b["failed"] else "nominal")
                        if a["failed"]
                        else ("alternate" if b["failed"] else "neither")
                    ] += 1
        out[kind] = dict(counts)
    return out


def write_csv(path, rows):
    with path.open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=rows[0].keys(), lineterminator="\n")
        w.writeheader()
        w.writerows(rows)


def archive(source, out, info):
    root = out / "raw"
    for name in ["environment.json"] + [
        f"{p}/{s}.json" for s in info["seeds"] for p in ["discovery", "audit"]
    ]:
        data = read(source, name)
        target = root / (name + (".gz" if "/" in name else ""))
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(gzip.compress(data, compresslevel=9, mtime=0) if "/" in name else data)
    (root / "proposals").mkdir(exist_ok=True)
    for p in (source / "proposals").glob("*.st"):
        (root / "proposals" / p.name).write_bytes(p.read_bytes())


def report(source, out, bundle=False):
    info, rows, checks = load(source)
    out.mkdir(parents=True, exist_ok=True)
    if bundle:
        archive(source, out, info)
    summary = []
    for v in info["views"]:
        for method in [*info["methods"], "pooled"]:
            subset = [
                r for r in rows if r["view"] == v and (method == "pooled" or r["method"] == method)
            ]
            summary.append({"view": v, "method": method, **summarize(subset)})
    result = dict(
        all=summarize(rows),
        laws=paired_laws(checks),
        sensitivity=contrast(rows, restrict=True),
        first_only=contrast(rows, metric="first_only"),
        primary=contrast(rows),
        by_policy={m: contrast(rows, m) for m in info["methods"]},
        nominal_pairs=len({(r["profile"], r["project"]) for r in rows if r["nominal"]}),
        independent_inputs=sum(s["independent_inputs"] for s in checks),
    )
    save(out / "comparison.json", result)
    write_csv(out / "summary.csv", summary)
    write_csv(out / "campaigns.csv", rows)
    print(json.dumps(result, indent=2))
    return rows


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--source", type=Path, default=ROOT / "results/raw")
    p.add_argument("--out", type=Path, default=ROOT / "out/report")
    p.add_argument("--bundle", action="store_true")
    args = p.parse_args()
    report(args.source, args.out, args.bundle)
