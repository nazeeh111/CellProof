"""Check an engineer-authored SortCell change against frozen evidence and new cases."""

import argparse
import json
import secrets
from pathlib import Path

from cellproof.cases import ROOT, Case
from cellproof.library import LIBRARY, example
from cellproof.runtime import compile_st, digest, save, simulate

from .audit import EXPECTED, inspect
from .challenges import paired
from .verify import original_tape, require


def evaluate(name, code, seed, rounds=4):
    entry = example(name)
    require(2 <= rounds <= 100, "Use 2 to 100 pairs per reserved family")
    folder = entry.folder
    archived = entry.record()
    original = entry.source.read_text()
    require(
        digest(original) == archived["original_sha256"], "Original program differs from archived source"
    )
    old, new = compile_st(original), compile_st(code)
    saved = json.loads((folder / "original.json").read_text())
    incident = Case.from_dict(archived["case"])
    baseline = simulate(old, incident)
    require(
        baseline.fingerprint() == archived["original_trace"]
        and saved == json.loads(json.dumps(baseline.export())),
        "Baseline drift",
    )
    require(not inspect(baseline)["passed"], "Expected failing original")
    rows = saved["rows"]
    reference = original_tape(old, rows)
    require(reference == [r[24:] for r in rows], "Archived PLC outputs do not replay")
    replay = original_tape(new, rows)
    divergence = [r[0] for r, a, b in zip(rows, reference, replay, strict=True) if a != b]
    closed = simulate(new, incident)
    unchanged = bytes(closed.events) == bytes(baseline.events) and all(
        a.x[:] == b.x[:] for a, b in zip(closed.rows, baseline.rows, strict=True)
    )
    accounting = name in ("restart", "edge")
    ledger_ok = not accounting or (unchanged and replay == [r.y[:] for r in closed.rows])
    jobs = [
        ("original", incident),
        ("minimal", Case.load(folder / "minimal.json")),
        *paired(seed, rounds),
    ]
    audits = [
        {"label": label, "scenario": job.to_dict(), **inspect(simulate(new, job))} for label, job in jobs
    ]
    return dict(
        accepted=bool(divergence and ledger_ok and all(a["passed"] for a in audits)),
        seed=seed,
        rounds=rounds,
        controller=name,
        candidate_sha256=digest(code),
        requirements=EXPECTED,
        original_trace=baseline.fingerprint(),
        edited_trace=closed.fingerprint(),
        first_changed_ms=divergence[0] if divergence else None,
        changed_scans=len(divergence),
        ledger_history_preserved=ledger_ok if accounting else None,
        identical_plant_and_inputs=unchanged,
        tests=audits,
    )


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("candidate", type=Path, help="Trusted local source, compiled to native code")
    p.add_argument("--project", choices=LIBRARY, default="restart")
    p.add_argument("--seed", type=int)
    p.add_argument("--rounds", type=int, default=4)
    p.add_argument("--out", type=Path)
    a = p.parse_args()
    code = a.candidate.read_text()
    seed = secrets.randbits(31) if a.seed is None else a.seed
    result = evaluate(a.project, code, seed, a.rounds)
    dest = a.out or ROOT / "out" / f"review-{result['candidate_sha256'][:12]}-{seed}.json"
    save(dest, result)
    failed = [r["label"] for r in result["tests"] if not r["passed"]]
    print(
        "Accepted" if result["accepted"] else "Rejected",
        len(result["tests"]),
        "tests,",
        len(failed),
        "failed, seed",
        seed,
    )
    print("Evidence", dest)
    if not result["accepted"]:
        if failed:
            print("First failure", failed[0])
        raise SystemExit(1)


if __name__ == "__main__":
    main()
