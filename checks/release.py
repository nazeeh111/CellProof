"""Validate committed materials, independently apply every edit, and check static outputs."""

import json
import os
from subprocess import run
from zipfile import ZipFile

from cellproof.cases import ROOT, Case
from cellproof.runtime import compile_st, digest, project, simulate
from checks.packets import audit_pcap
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
    folder = ROOT / "evidence/compound"
    before = folder / "original.st"
    for n in range(1, 5):
        step = folder / f"step-{n:02d}"
        after = step / "proposed.st"
        applied(before, step / "change.patch", after, "controller.st", f"multi-{n}")
        before = after
    applied(
        folder / "original.st",
        folder / "combined.patch",
        folder / "proposed.st",
        "controller.st",
        "multi",
    )
    need((ROOT / "paper/tables.tex").read_text() == numeric_tables(), "Stale paper tables")
    with ZipFile(ROOT / "output/timing-repair-arxiv.zip") as z:
        need(sorted(z.namelist()) == ["main.tex", "tables.tex"], "Unexpected submission payload")
        for name in z.namelist():
            need(z.read(name) == (ROOT / "paper" / name).read_bytes(), "Submission source differs")
    need((ROOT / "output/CellProof.html").read_text() == make_page(), "Stale offline studio")
    mcap = ROOT / "evidence/ros2"
    need(
        digest((mcap / "recorded.mcap").read_bytes())
        == json.loads((mcap / "recorded.json").read_text())["sha256"],
        "MCAP drift",
    )
    print(
        "Verified seven single edits, four chained edits, combined patch, both captures, tables, source archive, offline studio and MCAP digest."
    )


if __name__ == "__main__":
    verify()
