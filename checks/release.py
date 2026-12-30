"""Validate committed materials, independently apply every edit, and check static outputs."""

import base64
import json
import os
from subprocess import run
from zipfile import ZipFile

from cellproof.cases import ROOT, Case
from cellproof.runtime import compile_st, digest, project, simulate
from checks.packets import audit_pcap
from tools.attribution_data import numeric_tables as attribution_tables
from tools.controller_projects import BUNDLE, verified
from tools.inspection_data import numeric_tables as inspection_tables
from tools.pack_studio import make_page
from tools.paper_data import numeric_tables
from tools.portable import equivalents, portable, sample_programs
from tools.replay_data import numeric_tables as replay_tables
from tools.restart_data import numeric_tables as restart_tables


def need(ok, message):
    if not ok:
        raise ValueError(message)


def applied(base, delta, expected, path, label):
    # Isolated file application. No developer or user branch is modified.
    work = ROOT / "build/patch-check" / label
    src = work / path
    src.parent.mkdir(parents=True, exist_ok=True)
    src.write_bytes(base.read_bytes())
    env = dict(os.environ, GIT_CEILING_DIRECTORIES=str(work.parent))
    run(["git", "apply", "--check", delta], cwd=work, check=True, env=env)
    run(["git", "apply", delta], cwd=work, check=True, env=env)
    need(src.read_bytes() == expected.read_bytes(), f"Unexpected diff result for {label}")


def verify():
    # Git apply from a subdirectory of a worktree may ignore paths outside
    # that subdirectory. Isolate each patch check from the parent repository.
    base = ROOT / "evidence/incidents"
    for folder in sorted(base.iterdir()):
        if not folder.is_dir():
            continue
        d = json.loads((folder / "diagnosis.json").read_text())
        name = folder.name
        target = d["source"]
        need(
            target
            == ("controllers/Cell.st" if name == "restart" else f"controllers/specimens/{name}.st"),
            "Wrong patch target",
        )
        applied(ROOT / target, folder / "controller.patch", folder / "proposed.st", target, name)
        if name == "restart":
            case = Case.from_dict(d["case"])
            for key, code in [
                ("original", project(name)),
                ("repaired", (folder / "proposed.st").read_text()),
            ]:
                receipt = audit_pcap(
                    (folder / (key + ".pcap")).read_bytes(), simulate(compile_st(code), case)
                )
                need(receipt["transactions"] == 992, "Truncated restart capture")
    optics = ROOT / "evidence/optical"
    folder = optics / "beam"
    target = "controllers/specimens/beam.st"
    applied(ROOT / target, folder / "controller.patch", folder / "proposed.st", target, "optical")
    case = Case.load(ROOT / "examples/coasting-eye.json")
    recorded = json.loads((folder / "diagnosis.json").read_text())["case"]
    need(case == Case.from_dict(recorded), "Wrong pulse")
    optical_audit = json.loads((optics / "verification/beam.json").read_text())
    for kind, source in (("original", ROOT / target), ("repaired", folder / "proposed.st")):
        receipt = audit_pcap(
            (optics / "verification" / (kind + ".pcap")).read_bytes(),
            simulate(compile_st(source.read_text()), case),
        )
        need(receipt["transactions"] == 662, "Truncated photoeye capture")
        need(receipt == optical_audit["wire"][kind], "Optical capture differs from report")
    for tag, count in [("compound", 4), ("edge", 1)]:
        folder = ROOT / "evidence" / tag
        source = ROOT / "examples" / (tag + ".st")
        need(source.read_bytes() == (folder / "original.st").read_bytes(), "Input differs")
        before = source
        for n in range(1, count + 1):
            step = folder / f"step-{n:02d}"
            after = step / "proposed.st"
            applied(before, step / "change.patch", after, "controller.st", f"{tag}-{n}")
            before = after
        applied(source, folder / "combined.patch", folder / "proposed.st", "controller.st", tag)
    for location, name_root, derive in (
        ("paper", "timing-repair", numeric_tables),
        ("paper/replay", "sensor-replay", replay_tables),
        ("paper/inspection", "camera-reports", inspection_tables),
        ("paper/restart", "restart-state", restart_tables),
        ("paper/attribution", "receipt-attribution", attribution_tables),
    ):
        folder = ROOT / location
        need((folder / "tables.tex").read_text() == derive(), f"Stale tables in {location}")
        with ZipFile(ROOT / "output" / (name_root + "-arxiv.zip")) as z:
            need(sorted(z.namelist()) == ["main.tex", "tables.tex"], "Unexpected submission payload")
            for name in z.namelist():
                need(z.read(name) == (folder / name).read_bytes(), f"Submission differs in {location}")
        pdf = (ROOT / "output/pdf" / (name_root + ".pdf")).read_bytes()
        need(pdf.startswith(b"%PDF-") and pdf.rstrip().endswith(b"%%EOF"), f"Missing PDF for {location}")
    need((ROOT / "output/CellProof.html").read_text() == make_page(), "Stale offline studio")
    js = (ROOT / "studio/programs.js").read_text().split("globalThis.CellData=", 1)[1]
    bundle = json.loads(js.strip().removesuffix(";"))
    need(
        bundle["importExamples"] == sample_programs() and bundle["equalIO"] == equivalents(),
        "Source examples changed",
    )
    need((bundle["testPage"], bundle["ci"]) == portable(bundle), "Frozen checker changed")
    from checks.imported import NAMES, frozen, rebuild
    from checks.live import verify as readback

    frozen()
    fixtures = [(ROOT / "output/regressions", name, rebuild(name)[0]) for name in NAMES]
    for trigger in ("pause", "link"):
        late = json.loads((ROOT / "evidence/orders" / trigger / "record.json").read_bytes())
        need(late["signature"]["kind"] == trigger, "Wrong order regression")
        fixtures.append((ROOT / "output/orders", "FirstCycle", late))
    for directory, name, doc in fixtures:
        fixture = base64.b64encode(
            json.dumps(doc, ensure_ascii=False, separators=(",", ":")).encode()
        ).decode()
        for suffix, template, marker in [
            ("html", "testPage", "REPLACE_TICKET_DATA"),
            ("mjs", "ci", "REPLACE_CI_DATA"),
        ]:
            src = base64.b64decode(bundle[template]).decode()
            path = directory / (name + "-" + doc["signature"]["kind"] + "." + suffix)
            need(
                src.count(marker) == 1 and path.read_text() == src.replace(marker, fixture),
                "Stale standalone test " + name,
            )
    readback()
    check = json.loads((ROOT / "evidence/scheduled.json").read_text())
    need(
        check["wrong_period_rejected"] and check["bundle"] == digest(BUNDLE.read_bytes()),
        "Configuration validation differs from bundled sources",
    )
    files = verified()
    for key, report in check["jobs"].items():
        # Apply the bundled patch to its own stand-alone full configuration.
        work = ROOT / "build/task-patch" / key
        work.mkdir(parents=True, exist_ok=True)
        for item in ("original.st", "repaired.st", "change.patch"):
            (work / item).write_bytes(files[key + "/" + item])
        for stage in ("original", "repaired"):
            need(
                digest(files[key + "/" + stage + ".st"]) == report[stage]["source"],
                "Scheduled task differs from verified source",
            )
        applied(
            work / "original.st",
            work / "change.patch",
            work / "repaired.st",
            "original.st",
            "task-" + key,
        )
    camera = ROOT / "results/inspection"
    proof = json.loads((camera / "demo/verification.json").read_text())
    bundle = ROOT / "output/inspection-projects.zip"
    need(proof["bundle"] == digest(bundle.read_bytes()), "Changed inspection package")
    with ZipFile(bundle) as z:
        for project_name in ("restart", "edge"):
            directory = ROOT / "build/camera-patch" / project_name
            directory.mkdir(parents=True, exist_ok=True)
            for tag in ("original.st", "change.patch", "repaired.st"):
                (directory / tag).write_bytes(z.read(project_name + "/" + tag))
            applied(
                directory / "original.st",
                directory / "change.patch",
                directory / "repaired.st",
                "original.st",
                "camera-config-" + project_name,
            )
            for key in ("original", "two-scans", "repaired"):
                name = project_name + "/" + key
                need(
                    proof["tasks"][name]["task"] == digest(z.read(name + ".st")),
                    "Changed camera project",
                )
    mcap = ROOT / "evidence/ros2"
    need(
        digest((mcap / "recorded.mcap").read_bytes())
        == json.loads((mcap / "recorded.json").read_text())["sha256"],
        "MCAP drift",
    )
    print(
        "Verified seven benchmark edits, the optical diagnosis, two example chains, configured IEC projects, five papers, offline studio, five source regressions, middleware readbacks and MCAP digest."
    )


if __name__ == "__main__":
    verify()
