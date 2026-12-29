"""Compile the same generated POU bodies and native twin to a freestanding WASM."""

import json
import os
import subprocess
from base64 import b64encode
from pathlib import Path

from cellproof.cases import KINDS, ROOT, Case
from cellproof.library import LIBRARY, example
from cellproof.runtime import EVENTS, INPUTS, OUTPUTS, PHYSICAL, compile_st, digest
from cellproof.triggers import MILESTONES
from checks.audit import contract
from models.motion import specification
from tools.inspection_web import cases as camera_cases
from tools.portable import write
from tools.restart_web import cases as restart_cases
from tools.restart_web import hooks
from tools.timing_examples import catalog, photoeye

WEB = ROOT / "studio"


def generate():
    sources = []
    records = []
    for name in LIBRARY:
        entry = example(name)
        verified = json.loads(entry.audit.read_text())
        original = entry.source.read_text()
        proposed = entry.proposed.read_text()
        record = entry.record()
        if name == "edge":
            (decision,) = verified["chain"]
            if not (
                verified["accepted"]
                and decision["accepted"]
                and verified["candidate"] == digest(proposed)
                and verified["original"] == digest(original)
            ):
                raise ValueError("Different receipt evidence")
            # Only the independently generated law pairs are reserved.
            checks = [t for t in verified["tests"] if t["label"] not in ("development", "minimal")]
            verified = dict(
                after=decision["repaired"], before=decision["original"], passed=len(checks), tests=checks
            )
        record.update(
            source=entry.source.relative_to(ROOT).as_posix(),
            folder=entry.folder.relative_to(ROOT).as_posix(),
            audit=entry.audit.relative_to(ROOT).as_posix(),
        )
        if (digest(original), digest(proposed)) != (
            record["original_sha256"],
            record["proposed_sha256"],
        ):
            raise ValueError("Review evidence before rebuilding the browser bundle")
        record["patch"] = entry.patch.read_text()
        if (
            not verified["after"]["passed"]
            or verified["before"]["passed"]
            or verified["passed"] != 76
            or verified["passed"] != len(verified["tests"])
            or not all(t["passed"] for t in verified["tests"])
        ):
            raise ValueError("Qualification evidence changed")
        record["qualified"] = verified["passed"]
        record["failedRules"] = verified["before"]["failures"]
        record["variants"] = []
        for source in [original, proposed]:
            if source not in sources:
                sources.append(source)
            record["variants"].append(sources.index(source))
        records.append(record)

    gallery_size = len(sources)
    camera = camera_cases(sources)
    restart = restart_cases(sources)
    # A private generated type and scan wrapper for each program let the
    # gallery use controllers with different internal variables. Only the
    # 14 input and 9 output fields must agree.
    native = (ROOT / "native/scan.c").read_text()
    io = native[native.index("void cp_scan(") :]
    units = []
    members, initializers, scans = [], [], []
    for i, source in enumerate(sources):
        work = Path(compile_st(source)._name).parent
        declarations, code = [(work / f).read_text().split("#endif", 1)[1] for f in ("POUS.h", "POUS.c")]
        unit = f"PROGRAM_{i}"
        wrapper = io.replace("void cp_scan(", f"static void call_{i}(")
        units.append((declarations + code + wrapper).replace("SORTCELL", unit))
        members.append(f"{unit}_data__ p{i};")
        initializers.append(f"case {i}: {unit}_init__(&cell.p{i},0); return &cell.p{i};")
        scans.append(f"case {i}: call_{i}(state,x,y); return;")
    harness = (
        "static union {" + "".join(members) + "} cell;\n"
        "void *cp_create(void) { memset(&cell,0,sizeof(cell)); switch(selected){"
        + "".join(initializers)
        + "} return NULL;}\n"
        "void cp_destroy(void *state) { (void)state; }\n"
        "void cp_scan(void *state,const int *x,int *y) { switch(selected){" + "".join(scans) + "} }\n"
    )
    plant = (ROOT / "native/twin.c").read_text()
    plant = "\n".join(row for row in plant.splitlines() if not row.startswith("#include"))
    top = "\n".join(
        [
            '#include "runtime.h"',
            *units,
            harness,
            hooks(restart),
            plant,
            (ROOT / "native/reboot.h").read_text(),
            (ROOT / "native/trigger.h").read_text(),
            (ROOT / "native/inspection.h").read_text(),
            f"#define N_PROGRAMS {len(units)}",
            '#include "wrapper.c"',
        ]
    )
    build = ROOT / "build"
    (build / "studio.c").write_text(top)
    wasm = build / "programs.wasm"
    cc = os.getenv("WASI_CC", str(ROOT / ".work/wasi/bin/clang"))
    exports = [
        "args",
        "replay",
        "event_count",
        "events",
        "rows",
        "react",
        "hit_time",
        "fire_time",
        "camera",
        "reboot",
        "restart_words",
        "restart_masks",
        "adapter_slot",
        "custom_run",
    ]
    subprocess.run(
        [
            cc,
            "--target=wasm32-wasip1",
            "-O3",
            "-ffreestanding",
            "-nostdlib",
            "-fno-builtin",
            "-Wl,--no-entry",
            "-Wl,--strip-all",
            "-Wl,--export-memory",
            "-Wl,--export-table",
            *["-Wl,--export=" + x for x in exports],
            "-I",
            WEB,
            build / "studio.c",
            "-o",
            wasm,
        ],
        check=True,
    )
    blob = dict(
        incidents=records,
        gallerySize=gallery_size,
        axes=specification(),
        camera=camera,
        restart=restart,
        defaults=Case().to_dict(),
        windows=json.loads((ROOT / "results/windows/windows.json").read_text()),
        kinds=KINDS,
        milestones=MILESTONES,
        contract=contract(),
        comparisons=catalog(),
        photoeye=photoeye(),
        events=EVENTS,
        fields=PHYSICAL + ["in." + x for x in INPUTS] + ["out." + x for x in OUTPUTS],
        image=b64encode(wasm.read_bytes()).decode("ascii"),
    )
    write(blob)
    print(len(units), "unique controllers,", len(wasm.read_bytes()), "WASM bytes")


if __name__ == "__main__":
    generate()
