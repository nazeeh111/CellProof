"""Independent acceptance process. No discovery policy, repair code or oracle imports."""

import argparse
import difflib
import json
from pathlib import Path

from cellproof.cases import ROOT, Case
from cellproof.runtime import Controller, compile_st, digest, save, simulate

from .audit import EXPECTED, inspect
from .challenges import paired
from .packets import audit_pcap


def require(condition, why):
    if not condition:
        raise ValueError(why)


def original_tape(module, rows):
    with Controller(module) as plc:
        return [plc.scan(row[10:24]) for row in rows]


def validate(folder, suite, wire=False, output=None):
    d = json.loads((folder / "diagnosis.json").read_text())
    name = folder.name
    project = "controllers/Cell.st" if name == "restart" else f"controllers/specimens/{name}.st"
    require(name == d["project"] and d["source"] == project, "Wrong project")
    src = (ROOT / project).read_text()
    candidate = (folder / "proposed.st").read_text()
    diff = "".join(
        difflib.unified_diff(
            src.splitlines(True), candidate.splitlines(True), "a/" + project, "b/" + project
        )
    )
    require(
        diff and (folder / "controller.patch").read_text() == diff,
        "Patch does not produce the candidate",
    )
    require(
        (digest(src), digest(candidate), digest(diff))
        == (d["original_sha256"], d["proposed_sha256"], d["patch_sha256"]),
        "Source digest mismatch",
    )
    old, new = compile_st(src), compile_st(candidate)
    case = Case.from_dict(d["case"])
    mini = Case.load(folder / "minimal.json")
    require(mini == Case.from_dict(d["minimized"]), "Wrong reduced witness")
    trace = simulate(old, case)
    fixed = simulate(new, case)
    before = inspect(trace)
    after = inspect(fixed)
    require(not before["passed"] and after["passed"], f"Original comparison failed: {before} -> {after}")
    for key, run in [("original", trace), ("repaired", fixed)]:
        saved = json.loads((folder / (key + ".json")).read_text())
        require(
            saved == json.loads(json.dumps(run.export())) and run.fingerprint() == d[key + "_trace"],
            key + " trace drift",
        )
    saved = json.loads((folder / "original.json").read_text())
    expected = [r[24:] for r in saved["rows"]]
    require(original_tape(old, saved["rows"]) == expected, "Baseline changed on recorded inputs")
    replay = original_tape(new, saved["rows"])
    differences = [i for i, (a, b) in enumerate(zip(replay, expected)) if a != b]
    require(differences, "Patch has no effect on original input tape")
    if name == "restart":
        require(
            [r.x[:] for r in fixed.rows] == [r.x[:] for r in trace.rows],
            "Ledger repair changed physical inputs",
        )
        require(
            replay == [r.y[:] for r in fixed.rows]
            and [e.record() for e in trace.events] == [e.record() for e in fixed.events],
            "Ledger repair must preserve physical operations",
        )
    require(
        not inspect(simulate(old, mini))["passed"] and inspect(simulate(new, mini))["passed"],
        "Minimal replay failed",
    )
    tests = []
    for tag, c in suite:
        result = inspect(simulate(new, c))
        tests.append(dict(case_id=tag, scenario=c.to_dict(), **result))
        require(result["passed"], f"{name}/{tag}: {result}")
    audit = dict(
        project=name,
        requirements_sha256=EXPECTED,
        first_changed_scan=differences[0],
        recorded_inputs=len(expected),
        changed_outputs=len(differences),
        before=before,
        after=after,
        passed=len(tests),
        tests=tests,
    )
    if wire:
        from cellproof.wire import modbus_run

        audit["wire"] = {}
        for label, m, t in [("original", old, trace), ("repaired", new, fixed)]:
            streamed, packets = modbus_run(m, case)
            require(streamed.fingerprint() == t.fingerprint(), "Modbus replay differs")
            audit["wire"][label] = audit_pcap(packets, t)
            if output is not None:
                output.mkdir(parents=True, exist_ok=True)
                (output / (label + ".pcap")).write_bytes(packets)
    return audit


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--incidents", type=Path, default=ROOT / "evidence/incidents")
    cli.add_argument("--out", type=Path, default=ROOT / "out/verification")
    cli.add_argument(
        "--wire", action="store_true", help="also replay the selected case over TCP (default is restart)"
    )
    names = ("restart", "beam", "brake", "jam", "servo", "vision", "network")
    cli.add_argument("--project", choices=names, help="Check just one selected incident")
    cli.add_argument("--rounds", type=int, default=4)
    cli.add_argument("--seed", type=int, default=517901)
    args = cli.parse_args()
    require(args.rounds >= 2, "Include at least one mismatch per held family")
    suite = list(paired(args.seed, args.rounds))
    for name in [args.project] if args.project else names:
        audit = validate(
            args.incidents / name,
            suite,
            args.wire and (args.project is not None or name == "restart"),
            args.out,
        )
        save(args.out / (name + ".json"), audit)
        print(
            f"{name}  original failed  repair passed  {audit['passed']} reserved runs  "
            f"{audit['recorded_inputs']} recorded scans",
            flush=True,
        )
        if "wire" in audit:
            print(audit["wire"])


if __name__ == "__main__":
    main()
