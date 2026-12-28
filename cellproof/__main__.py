"""Run only trusted local Structured Text. Online devices are not supported."""

import argparse
import json
from pathlib import Path

from .cases import ROOT, Case
from .credit import probe
from .diagnose import PROJECTS, diagnose
from .library import INCIDENTS, LIBRARY, example
from .runtime import canonical, compile_st, digest, save, simulate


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
    play.add_argument("--project", choices=LIBRARY)
    play.add_argument("--case", type=Path)
    play.add_argument("--incidents", type=Path, default=INCIDENTS)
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

        doc = json.loads(args.case.read_text()) if args.case else {}
        if not isinstance(doc, dict):
            parser.error("The scenario must be a JSON object")
        exported = doc.get("project")
        name = args.project or exported or "restart"
        if name not in LIBRARY:
            parser.error("Unknown studio project. Use --project to select the controller.")
        compare_export = "original" in doc or "proposed" in doc
        if compare_export and (
            not {"scenario", "original", "proposed"} <= doc.keys() or exported != name
        ):
            parser.error("Expected a complete studio export for the selected project")
        entry = example(name, args.incidents)
        record = entry.record()
        case = Case.from_dict(doc.get("scenario", doc.get("case", doc)) if args.case else record["case"])
        verdicts = []
        for stage, src in [
            ("original", entry.source.read_text()),
            ("repaired", entry.proposed.read_text()),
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
            if compare_export:
                label = "original" if stage == "original" else "proposed"
                if digest(canonical(doc[label])) != trace.fingerprint():
                    raise SystemExit(stage + " differs from the exported trace")
            verdict = inspect(trace)
            verdicts.append(verdict["passed"])
            r = trace.rows[-1]
            finding = probe(trace)
            print(
                f"{stage:9s}  {'PASS' if verdict['passed'] else 'FAIL'}  physical G{r.good} R{r.scrap}"
                f"  PLC G{r.y[5]} R{r.y[6]}  home {verdict['home_ms']} ms"
            )
            if finding:
                print(f"  {finding.code} at {finding.ms} ms. {finding.detail}")
            if not verdict["passed"] and (not finding or finding.code == "rollback"):
                rule, why = min(verdict["failures"].items(), key=lambda item: item[1]["ms"])
                print(f"  {rule} at {why['ms']} ms. {why['reason']}")
        if compare_export:
            print("Both exported traces match native execution")
        if not verdicts[1] or (not args.case and verdicts[0]):
            raise SystemExit("Unexpected verification outcome")


if __name__ == "__main__":
    main()
