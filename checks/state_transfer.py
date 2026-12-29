"""Independent matched-receipt experiments on trusted MATIEC source.

Only local scalar values from two observed executions can be exchanged.
No field name, offset, candidate value or native code is taken from a
regression file. No state is modified in the simulated closed loop.
"""

import argparse
import ctypes as c
import fcntl
import os
import re
from itertools import combinations
from pathlib import Path

from cellproof.adapter import INTS, compile_mapped, declarations, generate
from cellproof.cases import Case
from cellproof.runtime import ROOT, Controller, Int, Words, canonical, digest, executable, save, simulate
from checks.dropin import failure, read
from checks.verify import require

# Only these scalar fields of the pinned MATIEC standard library have a
# matching representation in the bounded WebAssembly compiler.
MEMBERS = {
    "TON": ["Q"],
    "TOF": ["Q"],
    "TP": ["Q"],
    "R_TRIG": ["Q", "M"],
    "F_TRIG": ["Q", "M"],
    "CTD": ["Q", "CV"],
    "CTU": ["Q", "CV"],
    "SR": ["Q1"],
    "RS": ["Q1"],
}


def fields(source, mapping, header):
    _, name, pins = generate(source, mapping)
    _, _, variables = declarations(source)
    layout = {
        field: typ for typ, field in re.findall(r"__DECLARE_(?:VAR|FB)\((\w+),(\w+)\)", header, re.ASCII)
    }
    names = []
    for key, (scope, typ) in variables.items():
        if scope != "VAR" or key in pins:
            continue
        require(layout.get(key) == typ, "Unknown private representation")
        if typ in INTS | {"BOOL"}:
            names.append(key)
        else:
            names.extend(key + "." + field for field in MEMBERS.get(typ, []))
    return name, sorted(names)


def module(source, mapping, period):
    # An independent library includes the generated adapter without changing
    # its bytes or any ST statements. Accessors are generated only for named
    # scalar declarations in the trusted original and never for mapped I/O.
    original = compile_mapped(source, mapping, period)
    folder = Path(original._name).parent
    name, slots = fields(source, mapping, (folder / "POUS.h").read_text())
    lines = [
        '#include "adapter.c"',
        "void cp_snapshot(void *s, int *words, int write_index) {",
        f"    {name}_data__ *p = &((CP_ADAPTED_{name} *)s)->plc;",
    ]
    for i, pin in enumerate(slots):
        lines.append(f"    if (write_index == {i}) p->{pin}.value = words[{i}];")
        lines.append(f"    else words[{i}] = p->{pin}.value;")
    lines.append("}")
    program = "\n".join(lines) + "\n"
    dest = folder / ("shadow-" + digest(program)[:18] + ".so")
    with (folder / "compile.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        if not dest.exists():
            generated = dest.with_suffix(".c")
            generated.write_text(program)
            executable(
                [
                    os.environ.get("CC", "cc"),
                    "-std=gnu11",
                    "-O2",
                    "-fPIC",
                    "-shared",
                    "-I",
                    ROOT / ".work/matiec/lib/C",
                    "-I",
                    ".",
                    f"-DCP_SCAN_MS={period}",
                    generated,
                    "-lm",
                    "-o",
                    dest.with_suffix(".tmp"),
                ],
                folder,
            )
            os.replace(dest.with_suffix(".tmp"), dest)
    lib = c.CDLL(str(dest))
    for fn, signature, ret in [
        ("cp_create", [], c.c_void_p),
        ("cp_destroy", [c.c_void_p], None),
        ("cp_scan", [c.c_void_p, Words, Words], None),
        ("cp_snapshot", [c.c_void_p, Words, Int], None),
    ]:
        op = getattr(lib, fn)
        op.argtypes = signature
        op.restype = ret
    return lib, slots


def run(lib, slots, trace, index, exchange=None):
    cursor = changes = 0
    clean = other = True
    first = None
    state = (Int * len(slots))()
    with Controller(lib) as plc:
        for i, r in enumerate(trace.rows):
            if i == index:
                lib.cp_snapshot(plc.ptr, state, -1)
                if exchange:
                    for field, value in exchange.items():
                        state[field] = value
                        lib.cp_snapshot(plc.ptr, state, field)
            out = plc.scan(r.x[:])
            if i == index:
                booked = out[7]
            if r.x[0] and r.x[1]:
                cursor = r.x[13]
            clean &= out[7] == cursor
            other &= out[:7] == r.y[:7] and out[8] == r.y[8]
            if out != r.y[:]:
                changes += 1
                if first is None:
                    first = r.ms
    if not exchange:
        require(not changes, "Instrumented native replay changed the reference")
        return list(state)
    return dict(
        first_ms=first, changed_scans=changes, credited=booked, all_ids=clean, other_outputs=other
    )


def audit(doc, source):
    require(doc["source"] == source, "Wrong trusted original")
    job = Case.from_dict(doc["job"])
    mapping = doc["mapping"]
    original = compile_mapped(source, mapping, job.scan)
    from dataclasses import replace

    good = simulate(original, replace(job, faults=()))
    bad = simulate(original, job)
    for t, slot in ((good, "control"), (bad, "original")):
        require(canonical(t.export()) == canonical(doc[slot]), "Reference does not match native job")
    sig = failure(good, bad)
    require(sig and sig == doc["signature"], "Different failure")
    ticket = sig["ticket"]
    i, j = (
        next(k for k, r in enumerate(t.rows) if r.x[0] and r.x[1] and r.x[13] == ticket)
        for t in [good, bad]
    )
    require(bad.rows[j].ms == sig["at"], "Unmatched credit")
    lib, slots = module(source, mapping, job.scan)
    left = run(lib, slots, good, i)
    right = run(lib, slots, bad, j)
    different = [k for k, (u, v) in enumerate(zip(left, right, strict=True)) if u != v]

    def experiment(positions):
        restore = run(lib, slots, bad, j, {k: left[k] for k in positions})
        introduce = run(lib, slots, good, i, {k: right[k] for k in positions})
        repaired = (
            restore["all_ids"] and restore["other_outputs"] and restore["first_ms"] == bad.rows[j].ms
        )
        recurring = (
            introduce["other_outputs"]
            and introduce["credited"] == sig["credited"]
            and introduce["first_ms"] == good.rows[i].ms
        )
        return dict(
            changes=[dict(field=slots[k], healthy=left[k], incident=right[k]) for k in positions],
            restore=restore,
            introduce=introduce,
            bidirectional=bool(repaired and recurring),
        )

    trials = [experiment([k]) for k in different[:24]]
    depth = len(different) if len(different) <= 6 else 2 if len(different) <= 10 else 1
    for width in range(2, depth + 1):
        if any(trial["bidirectional"] for trial in trials):
            break
        trials.extend(experiment(group) for group in combinations(different, width))
    return dict(
        ticket=ticket,
        healthy_ms=good.rows[i].ms,
        incident_ms=bad.rows[j].ms,
        private_words=len(slots),
        differences=len(different),
        pairs=sum(len(row["changes"]) == 2 for row in trials),
        tests=trials,
    )


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("record", type=Path)
    cli.add_argument(
        "--original", type=Path, required=True, help="Trusted local source, verified byte for byte"
    )
    cli.add_argument("--out", type=Path, default=ROOT / "out/state-transfer.json")
    args = cli.parse_args()
    report = audit(read(args.record), args.original.read_bytes().decode("utf-8"))
    save(args.out, report)
    print(
        report["private_words"],
        "private scalar values,",
        report["differences"],
        "different before the matched credit",
    )
    for trial in report["tests"]:
        print(
            " + ".join(t["field"] for t in trial["changes"]),
            "carries the error both ways"
            if trial["bidirectional"]
            else "does not carry the error both ways",
        )
