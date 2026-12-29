"""Find a restart counterexample and propose a controller and storage change.

The proposed marker is meaningful only with the stated simulated storage
profile. No device writes or controller downloads are implemented.
"""

import argparse
import difflib
import json
from dataclasses import replace
from pathlib import Path

from .cases import Case, Fault
from .reboot import probes, replay
from .retention import BASE, CODECS, POLICIES, program, table
from .runtime import compile_st, digest, save, simulate

FAULTS = (*POLICIES[:3], *POLICIES[6:])
CAUSE = {
    "volatile": "Every counter starts at zero. A register holding only the latest receipt cannot reconstruct earlier grades.",
    "totals_first": "The saved totals include the new release. The ticket ID is still one behind, so the next scan can credit it again.",
    "ticket_first": "The saved ID already covers the receipt. The saved tray totals precede it, so the next scan skips a credit.",
    "late": "The output was published one scan ahead of its saved marker. A paused recovery scan has to preserve the previous booking.",
    "truncated": "The recovery input discarded the high bit of the saved marker. Different prefixes can then supply the same observation.",
}


def select(bits, image, on_time):
    """Prefer fewer sensor dependencies, then fewer possible field values."""
    if (
        type(bits) is not int
        or bits < 0
        or bits > 32
        or image not in CODECS
        or type(on_time) is not bool
    ):
        raise ValueError("Invalid retention capabilities")
    if not on_time:
        return None
    for name in CODECS[: CODECS.index(image) + 1]:
        if max(table(name)).bit_length() <= bits:
            return name
    return None


def storage(mode):
    if mode in CODECS:
        return dict(survives="Marker", bits=max(table(mode)).bit_length(), delay_scans=0)
    if mode in ("late", "truncated"):
        return dict(
            survives="Marker", bits=3 if mode == "truncated" else 4, delay_scans=int(mode == "late")
        )
    return dict(
        survives={
            "volatile": "nothing",
            "totals_first": "new totals and previous ID",
            "ticket_first": "new ID and previous totals",
        }[mode]
    )


def candidates(ref):
    for lot in ("G", "R", "GG", "GR", "RG", "RR", "GRGRGR"):
        case = Case(lot=lot)
        yield case
        seen = set()
        for r in simulate(ref, case).rows:
            ticket = r.x[13]
            if ticket and ticket not in seen:
                seen.add(ticket)
                yield replace(case, faults=(Fault("pause", r.ms + case.scan, 1),))


def symptom(run, ref):
    if bytes(run.events) != bytes(ref.events):
        return "motion"
    expected = ref.rows[-1].y[5:7]
    actual = run.rows[-1].y[5:7]
    if sum(actual) != sum(expected):
        return "excess" if sum(actual) > sum(expected) else "loss"
    if actual != expected:
        return "grade"
    if bytes(run.rows) != bytes(ref.rows):
        return "transient"
    return None


def search(mode):
    if mode not in FAULTS:
        raise ValueError("Unknown restart fault")
    wanted = {
        "volatile": "loss",
        "totals_first": "excess",
        "ticket_first": "loss",
        "late": "transient",
        "truncated": "grade",
    }[mode]
    block = compile_st(BASE.read_text())
    tested = checked = orders = 0
    for case in candidates(block):
        ref = simulate(block, case)
        masks, _ = probes(ref, mode)
        orders += 1
        checked += len(masks) - 1
        for i, mask in enumerate(masks):
            if not mask & 1:
                continue
            tested += 1
            t = case.scan * i
            trace, _ = replay(case, mode, [t])
            if symptom(trace, ref) == wanted:
                return (
                    case,
                    t,
                    wanted,
                    dict(reference_jobs=orders, boundary_probes=checked, full_replays=tested),
                )
    raise ValueError("No example of the requested signature")


def neighbors(case, cut):
    # One cut. Removing that cut recovers the control by construction.
    if len(case.lot) > 1 and cut <= case.deadline - 1500:
        yield replace(case, lot=case.lot[:-1]), cut
    for i, f in enumerate(case.faults):
        yield case.without(i), cut
        if f.span > 1:
            for step in (0, 1):
                smaller = Fault(f.kind, f.at + step, f.span - 1)
                yield replace(case, faults=case.faults[:i] + (smaller,) + case.faults[i + 1 :]), cut
    for t in range(case.scan, cut, case.scan):
        yield case, t


def minimize(mode, case, cut, target):
    ref = compile_st(BASE.read_text())
    count = 0
    while True:
        for next_case, t in neighbors(case, cut):
            count += 1
            base = simulate(ref, next_case)
            if symptom(replay(next_case, mode, [t])[0], base) == target:
                case, cut = next_case, t
                break
        else:
            return case, cut, count


def timeline(values):
    return [[i, x] for i, x in enumerate(values) if not i or x != values[i - 1]]


def snapshot(case, when):
    if when != "every" and (
        type(when) is not int or when < case.scan or when % case.scan or when > case.deadline
    ):
        raise ValueError("Use a positive scan time or every")
    cuts = range(case.scan, case.deadline + 1, case.scan) if when == "every" else [when]
    modes = {}
    for mode in POLICIES:
        trace, saved = replay(case, mode, cuts)
        modes[mode] = dict(commands=timeline([r.y[:] for r in trace.rows]), markers=timeline(saved))
    return dict(format="cellproof.restart.v1", case=case.to_dict(), restart=when, modes=modes)


def make_patch(before, after, target):
    return "".join(
        difflib.unified_diff(
            before.splitlines(True), after.splitlines(True), "a/" + target, "b/" + target
        )
    )


def emit(dest, mode, codec):
    if dest.exists() and any(dest.iterdir()):
        raise ValueError(f"Use an empty destination for {mode}")
    case, cut, signature, cost = search(mode)
    minimal, when, tests = minimize(mode, case, cut, signature)
    base = simulate(compile_st(BASE.read_text()), minimal)
    original, old_words = replay(minimal, mode, [when])
    edited, new_words = replay(minimal, codec, [when])
    require_same = bytes(base.rows) == bytes(edited.rows) and bytes(base.events) == bytes(edited.events)
    if not require_same or symptom(original, base) != signature:
        raise ValueError("Candidate did not restore the complete incident")
    dest.mkdir(parents=True, exist_ok=True)
    st = program(mode)
    new = program(codec)
    for name, language in [("original", st), ("proposed", new)]:
        (dest / (name + ".st")).write_text(language)
    old_settings = json.dumps(storage(mode), indent=2, sort_keys=True) + "\n"
    new_settings = json.dumps(storage(codec), indent=2, sort_keys=True) + "\n"
    (dest / "storage.json").write_text(old_settings)
    (dest / "proposed-storage.json").write_text(new_settings)
    patch = make_patch(st, new, "original.st") + make_patch(old_settings, new_settings, "storage.json")
    (dest / "change.patch").write_text(patch)
    save(dest / "minimal.json", snapshot(minimal, when), compact=True)
    save(dest / "original.json", original.export(), compact=True)
    save(dest / "proposed.json", edited.export(), compact=True)
    probes_done = []
    for name in POLICIES:
        run, _ = replay(minimal, name, [when])
        probes_done.append(dict(policy=name, signature=symptom(run, base), final=run.rows[-1].y[5:8]))
    i = when // minimal.scan
    note = dict(
        fault=mode,
        symptom=signature,
        initial=case.to_dict(),
        initial_cut_ms=cut,
        explanation=CAUSE[mode],
        cost=cost,
        reduction_trials=tests,
        alternatives=probes_done,
        restore=codec,
        requires=storage(codec),
        source=digest(st),
        edit=digest(new),
        patch=digest(patch),
        incident=original.fingerprint(),
        comparison=edited.fingerprint(),
        previous=base.rows[i - 1].y[5:8],
        observed=base.rows[i].x[:],
        actual=original.rows[i].y[5:8],
        required=base.rows[i].y[5:8],
        written_before=[old_words[i - 1], new_words[i - 1]],
        cut_ms=when,
    )
    save(dest / "review.json", note)
    return note


def run(dest, bits=4, image="tray", on_time=True):
    choice = select(bits, image, on_time)
    if not choice:
        raise ValueError("No supported exact restore with the stated storage and input guarantees")
    if dest.exists() and any(dest.iterdir()):
        raise ValueError("Choose a fresh output directory")
    for mode in FAULTS:
        target = "tray" if image == "tray" and mode in ("late", "truncated") else choice
        note = emit(dest / mode, mode, target)
        print(mode, note["symptom"], note["cut_ms"], "ms", target, flush=True)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--out", type=Path, required=True)
    cli.add_argument(
        "--bits", type=int, default=4, help="Available useful bits in the proposed marker field"
    )
    cli.add_argument("--image", choices=CODECS, default="tray", help="Maximum permitted restore inputs")
    cli.add_argument("--late", action="store_true", help="Only a delayed marker can be guaranteed")
    args = cli.parse_args()
    run(args.out, args.bits, args.image, not args.late)
