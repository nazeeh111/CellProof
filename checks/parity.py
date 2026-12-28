"""Compare every row and physical event from both backends, including custom clocks."""

import json
import subprocess
from random import Random

from cellproof.cases import KINDS, ROOT, Case, Fault
from cellproof.library import LIBRARY, example
from cellproof.runtime import canonical, compile_st, digest, simulate
from checks.audit import inspect
from checks.challenges import paired


def parity():
    r = Random(72411)
    cases = [c for _, c in paired(rounds=2)]
    for i in range(48):
        lot = "".join(r.choice("GR") for _ in range(r.randint(1, 6)))
        cases.append(
            Case(
                faults=tuple(
                    Fault(r.choice(KINDS), r.randint(0, 1350), r.randint(1, 350)) for _ in range(i % 5)
                ),
                scan=r.randint(4, 25),
                bus=r.randint(2, 21),
                tx=r.randint(0, 14),
                rx=r.randint(0, 17),
                speed=r.randint(550, 1500),
                brake=r.randint(3, 60),
                dwell=r.randint(10, 150),
                cycle=r.randint(210, 700),
                mismatch=i % 2,
                lot=lot,
                offset=r.randint(0, 20),
            )
        )
    cases.extend([Case(scan=4, lot="GRGGRR"), Case(scan=25, lot="R")])
    # Same program order as the first occurrence of each source in the gallery.
    programs = dict.fromkeys(
        path.read_text() for name in LIBRARY for path in [example(name).source, example(name).proposed]
    )
    modules = [compile_st(s) for s in programs]
    expected = []
    for c in cases:
        for module in modules:
            native = simulate(module, c)
            verdict = inspect(native)
            t = native.export()
            expected.append(
                digest(
                    canonical(
                        [
                            t["rows"],
                            t["events"],
                            ",".join(sorted(verdict["failures"])),
                            verdict["home_ms"],
                            verdict["limit_ms"],
                        ]
                    )
                )
            )
    code = """
const fs=require('node:fs'),crypto=require('node:crypto');
require('./studio/programs.js');require('./studio/engine.js');
const ids=new Set(CellData.incidents.flatMap(d=>d.variants));
for(const c of JSON.parse(fs.readFileSync(0,'utf8'))) for(const id of ids) {
 const t=CellSim.replay(id,c);
 const v=CellSim.review(t);
 console.log(crypto.createHash('sha256').update(JSON.stringify([t.rows,t.events,v.failures,v.home,v.limit])).digest('hex'));
}
"""
    raw = json.dumps([c.to_dict() for c in cases])
    got = subprocess.run(
        ["node", "-e", code], input=raw, cwd=ROOT, text=True, capture_output=True, check=True
    )
    if got.stdout.splitlines() != expected:
        raise ValueError("Native and WebAssembly traces differ")
    print(len(expected), "complete native and WebAssembly comparisons passed including requirements")


if __name__ == "__main__":
    parity()
