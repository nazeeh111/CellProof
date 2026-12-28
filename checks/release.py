"""Validate committed materials, independently apply every edit, and check static outputs."""

import json
import os
from subprocess import run
from zipfile import ZipFile

from cellproof.cases import ROOT, Case
from cellproof.runtime import compile_st, digest, project, simulate
from checks.packets import audit_pcap
from tools.controller_projects import BUNDLE, verified
from tools.pack_studio import make_page
from tools.paper_data import numeric_tables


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
    need((ROOT / "paper/tables.tex").read_text() == numeric_tables(), "Stale paper tables")
    with ZipFile(ROOT / "output/timing-repair-arxiv.zip") as z:
        need(sorted(z.namelist()) == ["main.tex", "tables.tex"], "Unexpected submission payload")
        for name in z.namelist():
            need(z.read(name) == (ROOT / "paper" / name).read_bytes(), "Submission source differs")
    need((ROOT / "output/CellProof.html").read_text() == make_page(), "Stale offline studio")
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
    mcap = ROOT / "evidence/ros2"
    need(
        digest((mcap / "recorded.mcap").read_bytes())
        == json.loads((mcap / "recorded.json").read_text())["sha256"],
        "MCAP drift",
    )
    print(
        "Verified seven benchmark edits, two example chains, configured IEC projects, both captures, tables, source archive, offline studio and MCAP digest."
    )


if __name__ == "__main__":
    verify()
