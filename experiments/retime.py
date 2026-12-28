"""Freeze the previously accepted selections, then execute reactive tests online.

No target results enter trigger construction. A distinct command recomputes
the triggers and certifies the outcomes under the frozen requirements.
"""

import argparse
import ctypes
import gzip
import json
import os
from dataclasses import replace
from functools import lru_cache
from pathlib import Path
from random import Random

from cellproof.cases import ROOT, Case, Fault
from cellproof.library import example
from cellproof.runtime import Event, Row, canonical, compile_st, digest, simulate
from cellproof.triggers import POLICIES, Rule, engine, learn_from, play
from checks.witnesses import profile

TARGETS = ("retuned", "alternate", "startup")
SEEDS = tuple(range(1200, 1224))
PLAN = "1f60fdcc51b92bc00228f4acef0b4f4739601315"
DEFAULT = ROOT / "out/retime"


def target_set(seed, source):
    r = Random(445613 + 1109 * seed)
    return dict(
        retuned=Case(
            scan=r.randint(5, 18),
            bus=r.randint(3, 17),
            rx=r.randint(0, 14),
            tx=r.randint(0, 12),
            speed=r.randint(800, 1280),
            brake=r.randint(10, 30),
            dwell=r.randint(25, 64),
            cycle=r.randint(315, 494),
            offset=r.randint(0, 8),
            mismatch=1,
            lot=source.lot,
        ),
        alternate=replace(source, mismatch=1),
        startup=replace(source, faults=(Fault("pause", 0, 80 + (73 * seed) % 181),)),
    )


def witness_id(seed, name, fault):
    return f"{seed}-{name}-{fault.kind}-{fault.at}-{fault.span}"


def freeze(seed):
    calibrated = []
    selected = {}
    base = None
    for (name, method, view), case, _, code, proof in profile(seed):
        if view not in ("joint", "collapsed"):
            continue
        origin = [name, method, view, proof["index"]]
        if not case.faults:
            calibrated.append(origin)
            continue
        (fault,) = case.faults
        if base is None:
            base = replace(case, faults=())
        if case.without(0) != base:
            raise ValueError("Unpaired source")
        key = witness_id(seed, name, fault)
        if key not in selected:
            entry = example(name)
            src = entry.source.read_text()
            q = simulate(compile_st(src), case)
            selected[key] = dict(
                id=key,
                project=name,
                source=digest(src),
                trial=q.fingerprint(),
                candidate=digest(entry.proposed.read_bytes()),
                signature=code,
                disturbance=vars(fault),
                origins=[],
                rules={k: learn_from(q, k).to_dict() for k in POLICIES},
            )
        row = selected[key]
        if (row["trial"], row["candidate"], row["signature"]) != (
            proof["entry_digest"],
            proof["candidate"],
            code,
        ):
            raise ValueError("Conflicting archived case")
        row["origins"].append(origin)
    return dict(
        seed=seed, nominal=base.to_dict(), calibrations=calibrated, entries=list(selected.values())
    )


def write_new(path, data):
    if path.exists():
        if path.read_bytes() != data:
            raise ValueError(f"Existing output differs at {path}")
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    part = path.with_suffix(".pending")
    part.write_bytes(data)
    os.replace(part, path)


def pack(obj):
    return gzip.compress(canonical(obj).encode(), compresslevel=6, mtime=0)


def get(base, key):
    return json.loads(gzip.decompress((base / key).read_bytes()))


def signature(trace):
    """The native scan ABI has no padding here. Records are little endian."""
    if (ctypes.sizeof(Row), ctypes.sizeof(Event)) != (132, 16) or os.sys.byteorder != "little":
        raise RuntimeError("Requires little-endian 32-bit ABI words")
    return [len(trace.rows), len(trace.events), digest(bytes(trace.rows)), digest(bytes(trace.events))]


def execute(frozen):
    seed = frozen["seed"]
    nominal = Case.from_dict(frozen["nominal"])
    targets = target_set(seed, nominal)
    result = []

    @lru_cache(None)
    def fire(code, base, rule):
        trial = play(engine(code), base, rule)
        return [trial.observed, trial.onset, *signature(trial.run)]

    for row in frozen["entries"]:
        entry = example(row["project"])
        code, edit = entry.source.read_text(), entry.proposed.read_text()
        if (digest(code), digest(edit)) != (row["source"], row["candidate"]):
            raise ValueError("Controller drift")
        time = Fault(**row["disturbance"])
        old = simulate(compile_st(code), replace(nominal, faults=(time,)))
        if old.fingerprint() != row["trial"]:
            raise ValueError("Changed source event")
        observation = dict(id=row["id"])
        for strategy, params in row["rules"].items():
            rule = Rule(**params)
            reference = fire(code, nominal, rule)
            if reference[1] != time.at or reference[2:] != signature(old):
                raise ValueError("Rule changed the original timing or observations")
            observation[strategy] = dict(nominal=reference)
            for label, case in targets.items():
                observation[strategy][label] = [fire(p, case, rule) for p in (code, edit)]
        result.append(observation)
    used = fire.cache_info()
    return dict(
        seed=seed,
        targets={n: v.to_dict() for n, v in targets.items()},
        records=result,
        requests=used.hits + used.misses,
        executions=used.misses,
    )


def run(base):
    # Complete the selection and compile every trigger before creating a target.
    files = {}
    for seed in SEEDS:
        key = f"source/{seed}.json.gz"
        data = freeze(seed)
        path = base / key
        if path.exists():
            if get(base, key) != json.loads(canonical(data)):
                raise ValueError("Frozen source records differ")
        else:
            write_new(path, pack(data))
        files[key] = digest(canonical(data))
        print("Frozen", seed, len(data["entries"]), flush=True)
    code_id = digest(
        b"".join(
            (ROOT / f).read_bytes()
            for f in [
                "cellproof/triggers.py",
                "native/trigger.c",
                "native/trigger.h",
                "native/twin.c",
                "native/scan.c",
                "experiments/retime.py",
                "experiments/replay-protocol.md",
            ]
        )
    )
    manifest = dict(plan=PLAN, implementation=code_id, policies=POLICIES, targets=TARGETS, sources=files)
    write_new(base / "plan.json", (json.dumps(manifest, sort_keys=True, indent=2) + "\n").encode())
    for seed in SEEDS:
        key = f"source/{seed}.json.gz"
        path = base / f"live/{seed}.json.gz"
        if path.exists():
            doc = get(base, f"live/{seed}.json.gz")
            if doc["seed"] != seed or doc["source"] != files[key] or doc["implementation"] != code_id:
                raise ValueError("Stale run")
        else:
            doc = execute(get(base, key))
            doc.update(source=files[key], implementation=code_id)
            write_new(path, pack(doc))
        print("Executed", seed, doc["executions"], "of", doc["requests"], flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=DEFAULT)
    run(parser.parse_args().out)
