"""Blind second pass over completed profiles. No search or edit imports."""

import argparse
import json
import os
import time
from dataclasses import replace
from functools import lru_cache
from pathlib import Path

from cellproof.cases import HELD, ROOT, Case, Fault
from cellproof.runtime import Controller, compile_st, digest, project, save, simulate

from .audit import EXPECTED, contract, inspect
from .challenges import paired
from .verify import require

CLOCK = time.perf_counter_ns
NAMES = ("restart", "beam", "brake", "jam", "servo", "vision", "network")


def laws(ref, name):
    # Reconstruct the protocol independently of the scheduler implementation.
    if name == "joint":
        return ref
    if name == "fixed_scan":
        return replace(ref, scan=10)
    if name == "synchronous":
        return replace(ref, bus=ref.scan, rx=0, tx=0, offset=0)
    if name == "nominal_motion":
        return replace(ref, speed=1000, brake=8, dwell=32, cycle=360)
    if name == "collapsed":
        return Case(bus=10, rx=0, tx=0, lot=ref.lot)
    raise ValueError(name)


def codes(verdict):
    return ",".join(sorted(verdict["failures"]))


def reserve(module, tests):
    start = CLOCK()
    output = []
    for tag, case in tests:
        run = simulate(module, case)
        result = inspect(run)
        output.append(
            dict(
                case=tag,
                failed=codes(result),
                home_ms=result["home_ms"],
                physical=[run.rows[-1].good, run.rows[-1].scrap],
                credited=run.rows[-1].y[5:7],
            )
        )
    return dict(ns=CLOCK() - start, ok=not any(t["failed"] for t in output), outcomes=output)


def recorded(scan_module, edited, original, corrected, strict):
    changed = False
    tape_same = True
    with Controller(scan_module) as old, Controller(edited) as new:
        for r, s in zip(original.rows, corrected.rows, strict=True):
            require(old.scan(r.x) == r.y[:], "Recorded input replay drift")
            y = new.scan(r.x)
            changed |= y != r.y[:]
            tape_same &= r.x[:] == s.x[:] and y == s.y[:]
    return changed and (not strict or (tape_same and bytes(original.events) == bytes(corrected.events)))


def qualify(source, edited, case, mini, original_hash, strict):
    start = CLOCK()
    before = simulate(source, case)
    fixed = simulate(edited, case)
    short = simulate(source, mini)
    short_fixed = simulate(edited, mini)
    require(before.fingerprint() == original_hash, "Discovery replay changed")
    decisions = [codes(inspect(t)) for t in (before, fixed, short, short_fixed)]
    closed_ns = CLOCK() - start
    start = CLOCK()
    tape = recorded(source, edited, before, fixed, strict)
    tape_ns = CLOCK() - start
    return dict(
        original=decisions[0],
        repaired=decisions[1],
        short_original=decisions[2],
        short_repaired=decisions[3],
        tape_ok=tape,
        tape_ns=tape_ns,
        tape_scans=2 * len(before.rows),
        closed_ns=closed_ns,
        ok=bool(tape and decisions[0] and decisions[2] and not decisions[1] and not decisions[3]),
        completion_ms=next((e.ms for e in reversed(fixed.events) if e.code == 5), None),
    )


def audit_profile(doc, path, manifest):
    seed = doc["id"]
    ref = Case.from_dict(doc["reference"])
    # A distinct suite per profile. A whole transfer law pair is always kept together.
    tests = list(paired(730000 + seed))
    horizon = sum(c.deadline for _, c in tests)
    subjects = {n: compile_st(project(n)) for n in NAMES}
    originals = {name: reserve(m, tests) for name, m in subjects.items()}
    accepted = {}
    candidates = {}

    def candidate(key):
        if key not in candidates:
            require(len(key) == 64 and all(ch in "0123456789abcdef" for ch in key), "Invalid digest")
            code = (path / "proposals" / (key + ".st")).read_text()
            require(digest(code) == key, "Edited source differs from frozen proposal")
            candidates[key] = compile_st(code)
            accepted[key] = reserve(candidates[key], tests)
        return candidates[key]

    @lru_cache(None)
    def blind(name, case):
        return codes(inspect(simulate(subjects[name], case)))

    results = []
    seen = set()
    for trial in doc["trials"]:
        name, which, method = (trial[k] for k in ("project", "view", "method"))
        require(
            trial["profile"] == seed and (name, which, method) not in seen, "Duplicate or unpaired job"
        )
        seen.add((name, which, method))
        base = laws(ref, which)
        tests_raw = trial["tests"]
        require(len(tests_raw) == manifest["budget"] == 14, "Trial did not spend the matched budget")
        dflags = []
        rflags = []
        first_positive = 0 if trial["calibration_discovery"] else None
        first_transfer = None
        if first_positive == 0 and trial["calibration_discovery"] == trial["calibration_target"]:
            first_transfer = 0
            incident = ref
        for i, t in enumerate(tests_raw, 1):
            fault = Fault(t["kind"], t["at"], t["span"])
            require(fault.kind not in HELD, "Exposed a reserved fault to the proposer")
            dc = replace(base, faults=(fault,))
            rc = replace(ref, faults=(fault,))
            dflags.append(blind(name, dc))
            rflags.append(blind(name, rc))
            if t["discovery"]:
                first_positive = i if first_positive is None else first_positive
                if t["discovery"] == t["target"] and first_transfer is None:
                    first_transfer = i
                    incident = rc
        require(first_positive == trial["first_model_positive"], "First model-positive mismatch")
        proof = trial["proposal"]
        require(first_transfer == (proof["index"] if proof else None), "Incorrect witness selection")
        receipt = dict(
            project=name,
            view=which,
            method=method,
            nominal_model_contract=blind(name, base),
            nominal_reference_contract=blind(name, ref),
            model_contract=dflags,
            reference_contract=rflags,
            accepted=False,
            strict=False,
            full_search_calls=2 + 2 * len(tests_raw),
            full_search_ms=(2 + 2 * len(tests_raw)) * ref.deadline,
            calls=2 + 2 * len(tests_raw),
            sim_ms=(2 + 2 * len(tests_raw)) * ref.deadline,
            cost_ns=trial["discovery_ns"] + trial["replay_ns"],
        )
        if proof:
            calls = 2 + 2 * first_transfer + proof["shrink_calls"] + proof["proposal_calls"]
            sim_ms = (2 + 2 * first_transfer) * ref.deadline + proof["shrink_ms"] + proof["proposal_ms"]
            ns = proof["prefix_ns"] + proof["shrink_ns"] + proof["proposal_ns"]
            if proof["candidate"]:
                key = proof["candidate"]
                compiled = candidate(key)
                hold = accepted[key]
                mini = Case.from_dict(proof["minimal"])
                outcome = qualify(
                    subjects[name], compiled, incident, mini, proof["entry_digest"], name == "restart"
                )
                receipt["replay"] = outcome
                receipt["accepted"] = bool(outcome["ok"] and hold["ok"])
                receipt["strict"] = receipt["accepted"] and first_positive == first_transfer
                calls += 4 + len(tests)
                sim_ms += 2 * (ref.deadline + mini.deadline) + horizon
                ns += outcome["closed_ns"] + outcome["tape_ns"] + hold["ns"]
            receipt.update(calls=calls, sim_ms=sim_ms, cost_ns=ns)
        results.append(receipt)
    require(
        seen == {(n, v, m) for n in NAMES for v in manifest["views"] for m in manifest["methods"]},
        "Incomplete factorial design",
    )
    return dict(
        id=seed,
        requirements=EXPECTED,
        reserved={tag: c.to_dict() for tag, c in tests},
        baseline=originals,
        candidates=accepted,
        trials=results,
        independent_inputs=blind.cache_info().misses,
    )


def verify(path):
    contract()
    info = json.loads((path / "environment.json").read_text())
    output = path / "audit"
    output.mkdir(exist_ok=True)
    for seed in info["seeds"]:
        source = path / "discovery" / f"{seed}.json"
        dest = output / source.name
        data = source.read_bytes()
        if dest.exists():
            existing = json.loads(dest.read_text())
            require(
                existing["discovery_sha256"] == digest(data) and existing["requirements"] == EXPECTED,
                "Previous audit no longer matches discovery inputs",
            )
            print(seed, "verified record present", flush=True)
            continue
        start = CLOCK()
        report = audit_profile(json.loads(data), path, info)
        report["discovery_sha256"] = digest(data)
        save(dest.with_suffix(".partial"), report, compact=True)
        os.replace(dest.with_suffix(".partial"), dest)
        print(
            seed,
            sum(r["accepted"] for r in report["trials"]),
            report["independent_inputs"],
            f"{(CLOCK() - start) / 1e9:.1f} s",
            flush=True,
        )
    contract()


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", type=Path, default=ROOT / "out/study")
    verify(p.parse_args().out)
