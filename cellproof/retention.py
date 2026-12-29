"""Synthesize a small retained field and explicit restart logic for SortCell.

The decoder runs inside the compiled function block. The harness models a
single surviving field. No vendor retention mechanism is assumed.
"""

import difflib
from collections import defaultdict

from .cases import ROOT

BASE = ROOT / "evidence/incidents/restart/proposed.st"
MAX_LOT = 6
CODECS = ("blind", "number", "tray")
POLICIES = ("volatile", "totals_first", "ticket_first", *CODECS, "late", "truncated")


def gray(i):
    return i ^ (i >> 1)


def symbol(codec, booked, rejects):
    if not 0 <= rejects <= booked <= MAX_LOT:
        raise ValueError("Not a six-ticket prefix")
    if codec == "blind":
        # The two reflected paths share their high bit. The missing upper
        # triangle means this cannot identify two reachable count pairs.
        low = gray(booked - rejects)
        high = int(f"{gray(rejects):05b}"[::-1], 2)
        return low ^ high
    imbalance = booked - 2 * rejects
    if codec == "number":
        return gray(6 + imbalance) ^ gray(6)
    if codec == "tray":
        # Close the 12-cycle by identifying the two extremes. A final
        # good deposit and a final reject distinguish the endpoints.
        i = imbalance % 12
        return gray(i) if i < 6 else 8 + gray(11 - i)
    raise ValueError("Unknown retention strategy")


def prefixes():
    for m in range(MAX_LOT + 1):
        for r in range(m + 1):
            yield m, r


def images(m, r):
    if m == 0 or m > r:
        yield m, 0
    if r:
        yield m, 1
    if m < MAX_LOT:
        yield m + 1, 0
        yield m + 1, 1


def table(codec):
    lookup = defaultdict(dict)
    width = CODECS.index(codec)
    for m, r in prefixes():
        key = symbol(codec, m, r)
        for img in images(m, r):
            info = img[:width]
            if lookup[key].setdefault(info, (m, r)) != (m, r):
                raise ValueError("Ambiguous restoration")
    return dict(sorted(lookup.items()))


def decode_lines(codec):
    yield "IF FirstCycle THEN"
    yield "    FirstCycle := FALSE;"
    yield "    Decoded := FALSE;"
    yield "    CASE Marker OF"
    for key, lookup in table(codec).items():
        yield f"        {key}:"
        groups = defaultdict(list)
        for observation, ledger in lookup.items():
            groups[ledger].append(observation)
        for i, ((m, r), allowed) in enumerate(groups.items()):
            if codec == "blind":
                yield f"            Booked := {m}; Scrap := {r}; Decoded := TRUE;"
                continue
            # Use the tray restrictions of the reachable images. The ID-only
            # decoder deliberately ignores that field during restoration.
            numbers = sorted({item[0] for item in allowed})
            options = []
            for n in numbers:
                check = f"(Receipt = {n})"
                if codec == "tray":
                    choices = [bit for number, bit in allowed if number == n]
                    if len(choices) == 1:
                        check = f"({check} AND {'' if choices[0] else 'NOT '}ReceiptReject)"
                options.append(check)
            keyword = "IF" if i == 0 else "ELSIF"
            yield f"            {keyword} {' OR '.join(options)} THEN"
            yield f"                Booked := {m}; Scrap := {r}; Decoded := TRUE;"
        if codec != "blind":
            yield "            END_IF;"
    yield "    END_CASE;"
    yield "    Good := Booked - Scrap;"
    yield "END_IF;"


def encode_lines(codec):
    yield "(* Persist this symbol at publication. No clock or order inputs. *)"
    yield "IF Decoded THEN"
    yield "    CASE (8 * Booked + Scrap) OF"
    for m, r in prefixes():
        yield f"        {8 * m + r}: Marker := {symbol(codec, m, r)};"
    yield "    END_CASE;"
    yield "END_IF;"


def source(codec, text=None):
    if codec not in CODECS:
        raise ValueError("Unknown restart model")
    baseline = BASE.read_text()
    if text is not None and text != baseline:
        raise ValueError("This edit requires the reviewed retained-receipt source")
    cut = "\nEND_VAR\n\n"
    if baseline.count(cut) != 1 or baseline.count("IF Permit AND FrameOK THEN") != 1:
        raise ValueError("Unexpected block")
    restore = "\n".join(decode_lines(codec))
    retain = f"""
    FirstCycle : BOOL := TRUE;
    Decoded : BOOL;
END_VAR
VAR RETAIN
    Marker : DINT := 0;
END_VAR

(* {codec} decoder. Only Marker is restored by the test runtime. *)
{restore}

"""
    result = baseline.replace(cut, retain)
    result = result.replace("IF Permit AND FrameOK THEN", "IF Permit AND FrameOK AND Decoded THEN")
    return result.replace(
        "END_FUNCTION_BLOCK", "\n" + "\n".join(encode_lines(codec)) + "\nEND_FUNCTION_BLOCK"
    )


def diff(codec):
    name = BASE.relative_to(ROOT).as_posix()
    return "".join(
        difflib.unified_diff(
            BASE.read_text().splitlines(True), source(codec).splitlines(True), "a/" + name, "b/" + name
        )
    )


def program(policy):
    if policy not in POLICIES:
        raise ValueError("Unknown restart policy")
    if policy in POLICIES[:3]:
        return BASE.read_text()
    return source("tray" if policy in ("late", "truncated") else policy)
