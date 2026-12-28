"""Run only trusted local Structured Text. Online devices are not supported."""

import argparse
import json
from pathlib import Path

from .cases import ROOT, Case
from .diagnose import PROJECTS, diagnose
from .runtime import compile_st, project, save, simulate
from .screen import screen


def scenario(path):
    """Accept a plain fixture, trace, or an offline studio export."""
    saved = json.loads(path.read_text())
    return Case.from_dict(saved.get("scenario", saved.get("case", saved)))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="cmd", required=True)
    find = sub.add_parser("find", help="search each project, minimize and propose edits")
    find.add_argument("--project", choices=PROJECTS)
    find.add_argument("--case", type=Path, help="diagnose an explicit disturbance file")
    find.add_argument("--out", type=Path, default=ROOT / "out/incidents")
    play = sub.add_parser("replay", help="compare the original program and proposal")
    play.add_argument("--project", choices=PROJECTS, default="restart")
    play.add_argument("--case", type=Path)
    play.add_argument("--incidents", type=Path, default=ROOT / "evidence/incidents")
    play.add_argument("--wire", action="store_true")
    run = sub.add_parser("run", help="run one trusted local SortCell function block")
    run.add_argument("controller", type=Path)
    run.add_argument("case", type=Path)
    run.add_argument("--out", type=Path, default=ROOT / "out/trace.json")
    args = parser.parse_args()
    if args.cmd == "find":
        if args.case and not args.project:
            parser.error("--case needs --project")
        for name in [args.project] if args.project else PROJECTS:
            d = diagnose(name, args.out / name, scenario(args.case) if args.case else None)
            print(name, d["failure"]["code"], d["explanation"])
            print("Proposed:", d["operation"])
    elif args.cmd == "run":
        from checks.audit import inspect

        trace = simulate(compile_st(args.controller.read_text()), scenario(args.case))
        save(args.out, trace.export())
        verdict = inspect(trace)
        print(verdict)
        if not verdict["passed"]:
            raise SystemExit(1)
    else:
        from checks.audit import inspect

        folder = args.incidents / args.project
        record = json.loads((folder / "diagnosis.json").read_text())
        case = scenario(args.case) if args.case else Case.from_dict(record["case"])
        verdicts = []
        for stage, src in [
            ("original", project(args.project)),
            ("repaired", (folder / "proposed.st").read_text()),
        ]:
            module = compile_st(src)
            trace = simulate(module, case)
            if args.wire:
                from checks.packets import audit_pcap

                from .wire import modbus_run

                received, packets = modbus_run(module, case)
                if received.fingerprint() != trace.fingerprint():
                    raise SystemExit("Transport mismatch")
                print("TCP", audit_pcap(packets, trace))
            if not args.case and trace.fingerprint() != record[stage + "_trace"]:
                raise SystemExit(stage + " replay drift")
            verdict = inspect(trace)
            verdicts.append(verdict["passed"])
            r = trace.rows[-1]
            finding = screen(trace)
            print(
                f"{stage:9s}  {'PASS' if verdict['passed'] else 'FAIL'}  physical G{r.good} R{r.scrap}"
                f"  PLC G{r.y[5]} R{r.y[6]}  home {verdict['home_ms']} ms"
            )
            if finding:
                print(f"  {finding.code} at {finding.ms} ms. {finding.detail}")
        if not verdicts[1] or (not args.case and verdicts[0]):
            raise SystemExit("Unexpected verification outcome")


if __name__ == "__main__":
    main()
