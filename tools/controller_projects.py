"""Bundle complete, unaddressed 10 ms IEC configurations for the simulated jobs."""

import difflib
import io
import json
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

from cellproof.cases import ROOT, Case
from cellproof.library import LIBRARY, example

BUNDLE = ROOT / "output/controller-projects.zip"


def contents():
    files = {
        "README.md": (ROOT / "controllers/README.md").read_bytes(),
        "LICENSE": (ROOT / "LICENSE").read_bytes(),
    }
    task = (ROOT / "controllers/Task.st").read_text()
    for name in LIBRARY:
        entry = example(name)
        case = Case.from_dict(entry.record()["case"])
        if case.scan != 10:
            raise ValueError("Task declaration and archived period differ")
        a, b = [path.read_text().rstrip() + "\n\n" + task for path in (entry.source, entry.proposed)]
        patch = difflib.unified_diff(
            a.splitlines(True), b.splitlines(True), "a/original.st", "b/original.st"
        )
        files[name + "/original.st"] = a.encode()
        files[name + "/repaired.st"] = b.encode()
        files[name + "/change.patch"] = "".join(patch).encode()
        files[name + "/scenario.json"] = (
            json.dumps(case.to_dict(), indent=2, sort_keys=True) + "\n"
        ).encode()
    return files


def package():
    data = io.BytesIO()
    with ZipFile(data, "w") as z:
        for key, payload in contents().items():
            z.writestr(ZipInfo(key, (2026, 12, 27, 0, 0, 0)), payload, compress_type=ZIP_DEFLATED)
    return data.getvalue()


def verified():
    expected = contents()
    with ZipFile(BUNDLE) as z:
        if z.namelist() != list(expected) or any(z.read(k) != v for k, v in expected.items()):
            raise ValueError("Controller bundle differs from editable projects")
        return {k: z.read(k) for k in expected}


if __name__ == "__main__":
    BUNDLE.parent.mkdir(exist_ok=True)
    BUNDLE.write_bytes(package())
    print(len(verified()), "source files in", BUNDLE.name)
