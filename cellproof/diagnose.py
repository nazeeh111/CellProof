"""Generate self-contained incident folders. Verification is a separate command."""

from pathlib import Path

from .cases import TRAIN, Case, Fault
from .credit import investigate, probe
from .dispatch import decision, describe, propose_location
from .library import PROJECTS as PROJECTS
from .repair import alternatives, explanation, minimize, patch, propose
from .runtime import compile_st, digest, project, save, simulate
from .screen import screen


def discovery_cases():
    # Every project receives the same library of commissioning disturbances.
    for at, span in ((1000, 65), (100, 105), (240, 198), (365, 90), (710, 131), (1320, 160)):
        for kind in TRAIN:
            yield Case((Fault(kind, at, span),))


def diagnose(name, folder, case=None):
    if name not in PROJECTS:
        raise ValueError("Unknown controller")
    original = project(name)
    module = compile_st(original)
    if screen(simulate(module, Case())):
        raise RuntimeError("Nominal production already fails")
    monitor = probe if case is not None else screen
    for index, c in enumerate([case] if case else discovery_cases(), 1):
        trace = simulate(module, c)
        finding = monitor(trace)
        if finding:
            break
    else:
        raise ValueError("No fault found in the given budget")
    dispatch = decision(trace, finding)
    if finding.code == "rollback":
        small, calls, edit, trials, hypotheses = investigate(original, module, trace, finding)
    else:
        small, calls = minimize(module, c, finding.code)
        edit, trials = propose_location(original, trace, finding, small) if dispatch else (None, [])
        if edit is None:
            edit, previous = propose(original, c, trace)
            trials.extend(previous)
        if edit is None:
            raise ValueError("No passing proposal in this edit grammar")
        hypotheses = alternatives(module, c, trace)
    candidate = compile_st(edit.source)
    corrected = simulate(candidate, c)
    if monitor(corrected) or monitor(simulate(candidate, small)):
        raise RuntimeError("Candidate did not resolve both witnesses")
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    relative = "controllers/Cell.st" if name == "restart" else f"controllers/specimens/{name}.st"
    diff = patch(original, edit.source, relative)
    (folder / "controller.patch").write_text(diff)
    (folder / "proposed.st").write_text(edit.source)
    save(folder / "minimal.json", small.to_dict())
    save(folder / "original.json", trace.export(), compact=True)
    save(folder / "repaired.json", corrected.export(), compact=True)
    report = dict(
        project=name,
        source=relative,
        original_sha256=digest(original),
        proposed_sha256=digest(edit.source),
        patch_sha256=digest(diff),
        original_trace=trace.fingerprint(),
        repaired_trace=corrected.fingerprint(),
        case=c.to_dict(),
        failure=finding.to_dict(),
        explanation=describe(dispatch) if dispatch else explanation(trace, finding),
        minimized=small.to_dict(),
        minimization_runs=calls,
        discovery_runs=index,
        hypotheses=hypotheses,
        trials=trials,
        operation=edit.operation,
    )
    if dispatch:
        report["dispatch"] = dispatch
    save(folder / "diagnosis.json", report)
    return report
