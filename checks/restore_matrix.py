"""Independent finite-state checks. Infer each encoder from compiled behavior.

No code-generation formula, search policy or plant implementation is used
to construct the information sets or audit the first-scan transitions.
"""

import argparse
import ctypes as c
import os
from collections import defaultdict
from itertools import product
from pathlib import Path

from cellproof.cases import ROOT
from cellproof.reboot import build
from cellproof.runtime import Controller, Int, Words, digest, executable, save
from checks.verify import require

ORDER = ("blind", "number", "tray")


def visible():
    # Enumerate histories directly, including either last disposition.
    histories = {}
    labels = defaultdict(set)
    for n in range(7):
        for order in product((0, 1), repeat=n):
            for booked in {n, max(n - 1, 0)}:
                r = sum(order[:booked])
                b = order[-1] if order else 0
                labels[booked, r].add((n, b))
                histories.setdefault((booked, r, n, b), "".join("GR"[bit] for bit in order))
    return sorted(histories.items()), labels


def observe(lib):
    table = {}
    total = 0
    for n in range(7):
        for order in product((0, 1), repeat=n):
            with Controller(lib) as plc:
                out = plc.scan([1, 1] + [0] * 12)
                require(out[5:8] == [0, 0, 0] and lib.cp_read(plc.ptr) == 0, "Bad initialization")
                table[0, 0] = 0
                for i, bin_id in enumerate(order, 1):
                    x = [1, 1] + [0] * 9 + [bin_id, 0, i]
                    y = plc.scan(x)
                    r = sum(order[:i])
                    require(y[5:8] == [i - r, r, i], "Clean prefix failed")
                    mark = lib.cp_read(plc.ptr)
                    require(table.setdefault((i, r), mark) == mark, "Encoder depends on prefix ordering")
                    total += 1
    require(len(table) == 28 and total == 642, "Missing prefixes")
    return table


def mixed(a, b):
    # Enumerate bit combinations once, without assuming a bit write order.
    different = a ^ b
    return {a ^ v for v in range(1 << different.bit_length()) if not v & ~different}


def writes(code):
    edges = []
    for (n, r), mark in sorted(code.items()):
        if n == 6:
            continue
        for drop in (0, 1):
            other = code[n + 1, r + drop]
            variants = mixed(mark, other)
            edges.append(
                dict(
                    booked=n,
                    rejects=r,
                    tray=drop,
                    old=mark,
                    new=other,
                    bits=(mark ^ other).bit_count(),
                    intermediate=sorted(variants - {mark, other}),
                )
            )
    return edges


def harness(lib):
    folder = Path(lib._name).parent
    path = ROOT / "checks/restore_matrix.c"
    binary = folder / ("matrix-" + digest(path.read_bytes())[:16] + ".so")
    if not binary.exists():
        executable(
            [
                os.getenv("CC", "cc"),
                "-O2",
                "-std=gnu11",
                "-fPIC",
                "-shared",
                "-I",
                ROOT / ".work/matiec/lib/C",
                "-I",
                ".",
                path,
                "-o",
                "matrix.tmp",
            ],
            folder,
        )
        os.replace(folder / "matrix.tmp", binary)
    audit = c.CDLL(str(binary))
    audit.cp_cross.argtypes = [Int, Int, Int, Int, Words, Words]
    audit.cp_cross.restype = Int
    return audit


def validate(name, text):
    width = ORDER.index(name)
    lib = build(text, True)
    code = observe(lib)
    histories, options = visible()
    by_msg = defaultdict(dict)
    for (m, r, n, bin_id), history in histories:
        observation = (n, bin_id)[:width]
        group = by_msg[observation]
        entry = dict(prefix=[m, r], word=code[m, r], order=history)
        group.setdefault((m, r), entry)
    largest = max(by_msg, key=lambda key: len(by_msg[key]))
    bound = len(by_msg[largest])
    for group in by_msg.values():
        require(len({x["word"] for x in group.values()}) == len(group), "Ambiguous same-image histories")
    require(len(set(code.values())) == bound, "Suboptimal alphabet")
    require(max(code.values()).bit_length() == (bound - 1).bit_length(), "Overwide symbols")
    edges = writes(code)
    require(
        len(edges) == 42 and all(e["bits"] == 1 and not e["intermediate"] for e in edges), "Torn update"
    )
    audit = harness(lib)
    tags = (Int * 49)(*([-1] * 49))
    for (n, r), v in code.items():
        tags[7 * n + r] = v
    witness = (Int * 5)()
    total = 0
    for (m, r, n, bit), _ in histories:
        k = audit.cp_cross(m, r, n, bit, tags, witness)
        require(
            k == 14336,
            f"Mismatch on restart {m, r, n, bit}, flags/part/index/expected/actual {list(witness)}",
        )
        total += k
    return dict(
        program=digest(text),
        alphabet=bound,
        bits=(bound - 1).bit_length(),
        largest_observation=largest,
        mandatory=list(by_msg[largest].values()),
        legal_tuples=len(histories),
        compiled_first_scans=total,
        prefixes=[
            dict(booked=m, rejects=r, word=code[m, r], images=sorted(options[m, r]))
            for m, r in sorted(code)
        ],
        edges=edges,
    )


def report(folder):
    data = {name: validate(name, (folder / (name + ".st")).read_text()) for name in ORDER}
    _, opts = visible()
    for title, base in [
        ("binary_fields", {(n, r): 8 * (n - r) + r for n, r in opts}),
        ("triangle", {(n, r): n * (n + 1) // 2 + r for n, r in opts}),
    ]:
        edges = writes(base)
        data[title] = dict(
            edges=edges,
            tearable=sum(bool(e["intermediate"]) for e in edges),
            hybrids=sum(len(e["intermediate"]) for e in edges),
        )
    return data


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, default=ROOT / "controllers/restart")
    parser.add_argument("--out", type=Path, default=ROOT / "out/restore-matrix.json")
    args = parser.parse_args()
    results = report(args.source)
    save(args.out, results)
    for name, values in results.items():
        print(name, {k: v for k, v in values.items() if isinstance(v, int)})
