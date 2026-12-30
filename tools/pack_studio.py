"""Produce a single file with only hashed local scripts, fonts and offline exports."""

import base64
import hashlib
import json
import re
from pathlib import Path

from cellproof.library import LIBRARY, example

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "studio"
OUTPUT = ROOT / "output/CellProof.html"


def encode(data):
    return base64.b64encode(data).decode("ascii")


def make_page():
    doc = (WEB / "index.html").read_text()
    css = (WEB / "studio.css").read_text()
    license_text = (WEB / "fonts/LICENSE.txt").read_text().replace("--", "- -")

    def font(m):
        name = m.group(1)
        return 'url("data:font/woff2;base64,' + encode((WEB / "fonts" / name).read_bytes()) + '")'

    css, n = re.subn(r"""url\(["']?fonts/([a-zA-Z0-9-]+\.woff2)["']?\)""", font, css)
    if n != 4:
        raise ValueError("Expected all four open fonts")
    doc = re.sub(
        r'<link rel="stylesheet" href="studio.css"\s*/?>', lambda _: "<style>" + css + "</style>", doc
    )
    files = [
        ROOT / "models/mechanical/sorter.step",
        ROOT / "checks/contract.json",
        ROOT / "output/controller-projects.zip",
        ROOT / "output/restart-projects.zip",
        ROOT / "output/inspection-projects.zip",
        ROOT / "evidence/optical/verification/beam.json",
    ]
    for name in LIBRARY:
        entry = example(name)
        files.extend((entry.source, entry.proposed, entry.audit))
    resources = {"../" + p.relative_to(ROOT).as_posix(): encode(p.read_bytes()) for p in files}
    scripts = ["globalThis.OfflineFiles=" + json.dumps(resources, separators=(",", ":")) + ";"]

    def collect(match):
        scripts.append((WEB / match.group(1)).read_text())
        return ""

    doc, n = re.subn(r'<script src="([a-z]+\.js)"></script>', collect, doc)
    if n != 17 or any("</script" in s.lower() for s in scripts):
        raise ValueError("Unexpected script or end tag")
    hashes = " ".join("'sha256-" + encode(hashlib.sha256(s.encode()).digest()) + "'" for s in scripts)
    doc = doc.replace(
        "script-src 'self' 'wasm-unsafe-eval'", "script-src " + hashes + " 'wasm-unsafe-eval'"
    )
    doc = doc.replace(
        "default-src 'self' data: blob:", "default-src 'none'; font-src data:; img-src data: blob:"
    )
    doc = doc.replace("style-src 'self' 'unsafe-inline'", "style-src 'unsafe-inline'")
    if 'src="' in doc or 'href="studio.css"' in doc or "script-src " + hashes not in doc:
        raise ValueError("The packaged page has external dependencies")
    body = "\n".join("<script>" + s + "</script>" for s in scripts)
    doc = doc.replace("</body>", body + "\n</body>")
    return doc.replace("</head>", "<!-- Font notice\n" + license_text + "-->\n</head>")


if __name__ == "__main__":
    OUTPUT.parent.mkdir(exist_ok=True)
    OUTPUT.write_text(make_page())
    print("Wrote", OUTPUT.name, OUTPUT.stat().st_size, "bytes")
