"""Compare a new benchmark against every semantic observation in the release.

Timestamps, charged compute times and their enclosing byte digests may change.
The original test choices, scan counts, failures, decisions and traces may not.
"""

import argparse
import json
from hashlib import sha256
from pathlib import Path

from cellproof.cases import ROOT
from cellproof.runtime import canonical
from experiments.report import read


def semantic(item):
    if isinstance(item, dict):
        return {
            k: semantic(v)
            for k, v in item.items()
            if not (k.endswith("_ns") or k in ("ns", "discovery_sha256"))
        }
    if isinstance(item, list):
        return [semantic(t) for t in item]
    return item


def difference(a, b, here=""):
    if type(a) is not type(b):
        return here + " types differ"
    if a == b:
        return ""
    if isinstance(a, dict):
        if set(a) != set(b):
            return here + " missing or extra keys"
        for k in a:
            if a[k] != b[k]:
                return difference(a[k], b[k], here + "/" + k)
    if isinstance(a, list):
        if len(a) != len(b):
            return here + " lengths differ"
        for i, (u, v) in enumerate(zip(a, b)):
            if u != v:
                return difference(u, v, here + "/" + str(i))
    return f"{here}: {a} != {b}"


def compare(candidate, reference=ROOT / "results/raw", allow_partial=False):
    a = json.loads(read(reference, "environment.json"))
    b = json.loads(read(candidate, "environment.json"))
    for k in ("budget", "features", "methods", "views", "model"):
        if a[k] != b[k]:
            raise ValueError(f"Different input {k}")
    if (
        not b["seeds"]
        or (not allow_partial and a["seeds"] != b["seeds"])
        or not set(b["seeds"]) <= set(a["seeds"])
    ):
        raise ValueError("Incomplete or unmatched profile set")
    jobs = 0
    log = sha256()
    for seed in b["seeds"]:
        records = []
        for src in (reference, candidate):
            data = read(src, f"discovery/{seed}.json")
            audit = json.loads(read(src, f"audit/{seed}.json"))
            if sha256(data).hexdigest() != audit["discovery_sha256"]:
                raise ValueError(f"Wrong audit input {seed}")
            for key in audit["candidates"]:
                if sha256(read(src, f"proposals/{key}.st")).hexdigest() != key:
                    raise ValueError("Source mismatch")
            records.append(semantic([json.loads(data), audit]))
        err = difference(*records)
        if err:
            raise ValueError(f"Profile {seed} differed at {err}")
        log.update(canonical(records[0]).encode())
        jobs += len(records[0][0]["trials"])
    return {
        "profiles": len(b["seeds"]),
        "campaigns": jobs,
        "proposals": jobs * b["budget"],
        "semantic_sha256": log.hexdigest(),
    }


if __name__ == "__main__":
    cmd = argparse.ArgumentParser(description=__doc__)
    cmd.add_argument("directory", type=Path)
    cmd.add_argument("--allow-partial", action="store_true")
    args = cmd.parse_args()
    print(json.dumps(compare(args.directory, allow_partial=args.allow_partial), indent=2))
