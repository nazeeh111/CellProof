"""Map the frozen benchmark and the separate receipt experiment to the same replay API."""

import json
from dataclasses import dataclass
from pathlib import Path

from .cases import ROOT
from .runtime import canonical, digest

INCIDENTS = ROOT / "evidence/incidents"
PROJECTS = ("restart", "beam", "brake", "jam", "servo", "vision", "network")
LIBRARY = (*PROJECTS, "edge")


@dataclass(frozen=True)
class Example:
    source: Path
    folder: Path
    patch: Path
    audit: Path

    @property
    def proposed(self):
        return self.folder / "proposed.st"

    def record(self):
        if self.source.name != "edge.st":
            return json.loads((self.folder / "diagnosis.json").read_text())
        # This case was produced by the general commissioning command and
        # independently qualified by checks.job, outside the matched trial.
        job = json.loads((self.folder.parent / "job.json").read_text())
        (step,) = job["steps"]
        fixed = json.loads((self.folder / "repaired.json").read_text())
        return dict(
            project="edge",
            source="examples/edge.st",
            case=step["case"],
            failure=step["finding"],
            explanation=step["explanation"],
            hypotheses=json.loads((self.folder / "interventions.json").read_text()),
            minimized=json.loads((self.folder / "minimal.json").read_text()),
            operation=step["edit"],
            original_sha256=job["original"],
            proposed_sha256=job["candidate"],
            original_trace=step["trace"],
            repaired_trace=digest(canonical(fixed)),
        )


def example(name, incidents=INCIDENTS):
    if name not in LIBRARY:
        raise ValueError("Unknown example")
    if name == "edge":
        if incidents != INCIDENTS:
            raise ValueError("The edge case has its own checks.job archive")
        folder = ROOT / "evidence/edge/step-01"
        return Example(
            ROOT / "examples/edge.st",
            folder,
            folder / "change.patch",
            ROOT / "evidence/edge-verdict.json",
        )
    folder = incidents / name
    source = ROOT / "controllers" / ("Cell.st" if name == "restart" else f"specimens/{name}.st")
    return Example(
        source, folder, folder / "controller.patch", ROOT / "evidence/verification" / (name + ".json")
    )
