"""Package only authored LaTeX. Build the extracted archive, never a local aux tree."""

import argparse
import hashlib
import os
import shutil
import subprocess
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

ROOT = Path(__file__).resolve().parents[1]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--render", action="store_true")
    which = parser.add_mutually_exclusive_group()
    which.add_argument("--replay", action="store_true", help="Build the sensor replay companion")
    which.add_argument("--inspection", action="store_true", help="Build the camera report study")
    which.add_argument("--restart", action="store_true", help="Build the restart information study")
    which.add_argument(
        "--attribution", action="store_true", help="Build the two-way state-exchange study"
    )
    args = parser.parse_args()
    folder = ROOT / "paper"
    name_root = "timing-repair"
    if args.replay:
        folder, name_root = folder / "replay", "sensor-replay"
    if args.inspection:
        folder, name_root = folder / "inspection", "camera-reports"
    if args.restart:
        folder, name_root = folder / "restart", "restart-state"
    if args.attribution:
        folder, name_root = folder / "attribution", "receipt-attribution"
    out = ROOT / "output"
    (out / "pdf").mkdir(parents=True, exist_ok=True)
    archive = out / (name_root + "-arxiv.zip")
    assets = {name: (folder / name).read_bytes() for name in ("main.tex", "tables.tex")}
    source = b"".join(assets.values())
    with ZipFile(archive, "w") as z:
        for name, b in assets.items():
            z.writestr(ZipInfo(name, (2026, 12, 27, 0, 0, 0)), b, compress_type=ZIP_DEFLATED)
    work = ROOT / "build/paper" / hashlib.sha256(source).hexdigest()[:12]
    work.mkdir(parents=True, exist_ok=True)
    with ZipFile(archive) as z:
        if z.namelist() != list(assets) or any(z.read(n) != b for n, b in assets.items()):
            raise ValueError("Unexpected submission contents")
        z.extractall(work)
    env = dict(os.environ, SOURCE_DATE_EPOCH="1798329600", FORCE_SOURCE_DATE="1", TZ="UTC")
    for n in range(3):
        with (work / f"pass-{n}.txt").open("wb") as log:
            subprocess.run(
                [
                    "pdflatex",
                    "-no-shell-escape",
                    "-interaction=nonstopmode",
                    "-halt-on-error",
                    "main.tex",
                ],
                cwd=work,
                env=env,
                stdout=log,
                stderr=subprocess.STDOUT,
                check=True,
            )
    warnings = [
        line
        for line in (work / "main.log").read_text(errors="replace").splitlines()
        if "Warning" in line or "Missing character" in line or "full " in line or line.startswith("!")
    ]
    print("Built", work, flush=True)
    print(*warnings, sep="\n")
    if any("undefined" in e.lower() or "Overfull" in e or "Missing character" in e for e in warnings):
        raise ValueError("Resolve typesetting warnings")
    pdf = out / "pdf" / (name_root + ".pdf")
    shutil.copyfile(work / "main.pdf", pdf)
    print(pdf.name, pdf.stat().st_size, hashlib.sha256(pdf.read_bytes()).hexdigest(), flush=True)
    if args.render:
        subprocess.run(["pdftoppm", "-png", "-r", "110", str(pdf), str(work / "page")], check=True)
        print(len(list(work.glob("page*.png"))), "pages rendered")


if __name__ == "__main__":
    main()
