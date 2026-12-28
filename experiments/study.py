"""Matched disturbance campaigns. Keep all checker feedback out of search."""

import argparse
import json
import os
import platform
import subprocess
import time
from dataclasses import replace
from hashlib import sha256
from pathlib import Path
from random import Random

from cellproof.cases import ROOT, Fault
from cellproof.diagnose import PROJECTS
from cellproof.repair import minimize, propose
from cellproof.runtime import canonical, compile_st, digest, project, save, simulate
from cellproof.screen import completion, screen

from .policies import BUDGET, FEATURES, METHODS, VIEWS, Scheduler, features, profile, solve, view

CLOCK = time.perf_counter_ns
CORES = (
    ROOT / "native/twin.c",
    ROOT / "native/scan.c",
    ROOT / "cellproof/cases.py",
    ROOT / "cellproof/runtime.py",
    ROOT / "cellproof/screen.py",
    ROOT / "cellproof/repair.py",
    ROOT / "experiments/policies.py",
    ROOT / "experiments/study.py",
)


def source_id():
    h = sha256()
    for path in CORES:
        h.update(path.read_bytes())
    for j in PROJECTS:
        h.update(project(j).encode())
    return h.hexdigest()


def environment():
    def version(argv):
        return subprocess.check_output(argv, text=True, stderr=subprocess.STDOUT).splitlines()[0]

    return dict(
        python=platform.python_version(),
        platform=platform.system(),
        cpu=platform.machine(),
        cc=version([os.getenv("CC", "cc"), "--version"]),
        z3=version([os.getenv("Z3", "z3"), "-version"]),
        mat_version=version([ROOT / "build/matiec/iec2c", "-v"]),
        model=source_id(),
        budget=BUDGET,
        methods=METHODS,
        views=VIEWS,
        features=FEATURES,
    )


def campaign(method, seed, name, source, module, base, target, calibration, plan, solver_ns, cal_ns):
    cpu0 = time.process_time_ns()
    start = CLOCK()
    scheduler = Scheduler(method, seed, base, calibration, plan)
    overhead = CLOCK() - start
    if method == "symbolic":
        overhead += solver_ns
    # Measurement includes planning, execution, coverage and feedback.
    # The target is deliberately absent until the scheduler finishes.
    tests = []
    viewed = set()
    for i in range(BUDGET):
        start = CLOCK()
        fault = scheduler.pick(i)
        trace = simulate(module, replace(base, faults=(fault,)))
        f = screen(trace)
        mask = features(trace)
        viewed.update(mask)
        scheduler.observe(fault, mask, f)
        spent = CLOCK() - start
        tests.append(
            dict(
                kind=fault.kind,
                at=fault.at,
                span=fault.span,
                discovery=f.code if f else "",
                first_ms=f.ms if f else None,
                coverage=sum(1 << j for j in mask),
                search_ns=spent,
                search_scans=len(trace.rows),
            )
        )
    start = CLOCK()
    neutral = simulate(module, target)
    f0 = screen(calibration)
    g0 = screen(neutral)
    base_check = CLOCK() - start
    choice = (-1, target, neutral) if f0 and g0 and f0.code == g0.code else None
    for i, test in enumerate(tests):
        start = CLOCK()
        fault = Fault(test["kind"], test["at"], test["span"])
        full = replace(target, faults=(fault,))
        t = simulate(module, full)
        confirmed = screen(t)
        test.update(
            target=confirmed.code if confirmed else "",
            confirmation_ns=CLOCK() - start,
            target_home_ms=completion(t),
            reference_scans=len(t.rows),
            plant_good=t.rows[-1].good,
            plant_reject=t.rows[-1].scrap,
            plc_good=t.rows[-1].y[5],
            plc_reject=t.rows[-1].y[6],
        )
        if choice is None and confirmed and test["discovery"] == confirmed.code:
            choice = (i, full, t)
    trial = dict(
        profile=seed,
        method=method,
        project=name,
        calibration_ns=cal_ns,
        calibration_check_ns=base_check,
        calibration_discovery=f0.code if f0 else "",
        calibration_target=g0.code if g0 else "",
        search_and_reference_cpu_ns=time.process_time_ns() - cpu0,
        calibration_ms=base.deadline,
        solver_ns=solver_ns if method == "symbolic" else 0,
        solver_calls=1 if method == "symbolic" else 0,
        first_model_positive=0
        if f0
        else next((i + 1 for i, t in enumerate(tests) if t["discovery"]), None),
        initialization_ns=overhead,
        tests=tests,
        coverage=len(viewed),
        proposal=None,
        discovery_ns=cal_ns + overhead + sum(t["search_ns"] for t in tests),
        replay_ns=base_check + sum(t["confirmation_ns"] for t in tests),
    )
    if choice is None:
        return trial, None
    i, incident, t = choice
    start = CLOCK()
    shrinking = []
    drafting = []
    mini, calls = minimize(module, incident, g0.code if i == -1 else tests[i]["target"], work=shrinking)
    shrink_ns = CLOCK() - start
    start = CLOCK()
    candidate, history = propose(source, incident, t, work=drafting)
    proposal_ns = CLOCK() - start
    proof = dict(
        index=i + 1,
        minimal=mini.to_dict(),
        shrink_calls=calls,
        shrink_ns=shrink_ns,
        shrink_ms=sum(shrinking),
        proposal_calls=len(drafting),
        proposal_ms=sum(drafting),
        proposal_ns=proposal_ns,
        edits=history,
        entry_digest=t.fingerprint(),
        candidate=digest(candidate.source) if candidate else None,
    )
    proof["prefix_ns"] = (
        cal_ns
        + base_check
        + overhead
        + sum(q["search_ns"] + q["confirmation_ns"] for q in tests[: i + 1])
    )
    trial["proposal"] = proof
    return trial, candidate


def run_profile(seed, modules, path):
    target = profile(seed)
    profiles = []
    views = list(VIEWS)
    rng = Random(seed * 3217)
    rng.shuffle(views)
    for v in views:
        base = view(target, v)
        # Only identical calibration traces may share a symbolic schedule.
        # A fault-free cycle can expose a premature timer on a fast scan.
        starts = {}
        plans = {}
        for name, m in modules.items():
            start = CLOCK()
            cal = simulate(m, base)
            cal_ns = CLOCK() - start
            key = bytes(cal.rows)
            if key not in plans:
                start = CLOCK()
                plan = solve(base, cal, seed)
                plans[key] = plan, CLOCK() - start
            starts[name] = (cal, cal_ns, *plans[key])
        jobs = [(name, method) for name in PROJECTS for method in METHODS]
        rng.shuffle(jobs)
        for name, method in jobs:
            cal, cal_ns, plan, solver_ns = starts[name]
            trial, candidate = campaign(
                method,
                seed,
                name,
                project(name),
                modules[name],
                base,
                target,
                cal,
                plan,
                solver_ns,
                cal_ns,
            )
            trial["view"] = v
            if candidate:
                p = path / "proposals" / (digest(candidate.source) + ".st")
                if not p.exists():
                    p.write_text(candidate.source)
                if p.read_text() != candidate.source:
                    raise ValueError("Proposal cache mismatch")
            profiles.append(trial)
    return dict(id=seed, reference=target.to_dict(), trials=profiles)


def run(path, seeds):
    path = Path(path)
    (path / "proposals").mkdir(parents=True, exist_ok=True)
    (path / "discovery").mkdir(exist_ok=True)
    info = environment()
    info.update(seeds=seeds)
    manifest = path / "environment.json"
    if manifest.exists() and canonical(json.loads(manifest.read_text())) != canonical(info):
        raise ValueError("Run manifest changed. Use a different result directory.")
    save(manifest, info)
    modules = {j: compile_st(project(j)) for j in PROJECTS}
    # Warm the controller cache. Charge the execution time of accepted
    # proposals separately from their one-time native compilation cost.
    for j in PROJECTS:
        simulate(modules[j], profile(seeds[0]))
    for seed in seeds:
        out = path / "discovery" / f"{seed}.json"
        if out.is_file():
            old = json.loads(out.read_text())
            if old["id"] != seed or len(old["trials"]) != len(PROJECTS) * len(METHODS) * len(VIEWS):
                raise ValueError(f"Incomplete profile {seed}")
            print(f"{seed} complete on disk", flush=True)
            continue
        started = CLOCK()
        result = run_profile(seed, modules, path)
        save(out.with_suffix(".partial"), result, compact=True)
        os.replace(out.with_suffix(".partial"), out)
        print(f"{seed} {len(result['trials'])} campaigns {(CLOCK() - started) / 1e9:.2f} s", flush=True)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", type=Path, default=ROOT / "out/study")
    p.add_argument("--n", type=int, choices=range(1, 25), default=24, metavar="1..24")
    args = p.parse_args()
    run(args.out, list(range(1200, 1200 + args.n)))
