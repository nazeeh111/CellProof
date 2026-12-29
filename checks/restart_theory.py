"""Executable finite checks for the variable-order constructions.

This audits the algebra only. Compiled controller evidence ends at six parts.
The observation sets are generated independently of the controller generator.
"""

from cellproof.cases import ROOT
from cellproof.runtime import save
from checks.verify import require


def codes(cap, good, bad):
    def gray(n):
        return n ^ (n >> 1)

    imbalance = good - bad
    receipt = gray(imbalance + cap) ^ gray(cap)
    pos = imbalance % (2 * cap)
    width = (cap - 1).bit_length()
    tray = gray(pos) if pos < cap else 2**width + gray(2 * cap - 1 - pos)
    axes = cap.bit_length()
    bits = 2 * axes - int(cap < 2**axes - 1)
    rev = int(format(gray(bad), f"0{bits}b")[::-1], 2)
    return gray(good) ^ rev, receipt, tray


def check(cap):
    require(type(cap) is int and cap >= 1, "Positive cap required")
    markers = {}
    knowledge = [{}, {}, {}]
    for n in range(cap + 1):
        for b in range(n + 1):
            a = n - b
            prefix = (a, b)
            values = codes(cap, a, b)
            markers[prefix] = values
            available = []
            if n == 0 or a:
                available.append((n, 0))
            if b:
                available.append((n, 1))
            if n < cap:
                available.extend([(n + 1, 0), (n + 1, 1)])
            for obs in available:
                for i, code in enumerate(values):
                    states = knowledge[i].setdefault(obs[:i], {})
                    require(states.setdefault(code, prefix) == prefix, "Ambiguous decoding")
    edges = 0
    for (a, b), v in markers.items():
        for next_pair in [(a + 1, b), (a, b + 1)]:
            if next_pair not in markers:
                continue
            edges += 1
            require(
                all((x ^ y).bit_count() == 1 for x, y in zip(v, markers[next_pair], strict=True)),
                "Non-unit update",
            )
    sizes = [(cap + 1) * (cap + 2) // 2, 2 * cap + 1, 2 * cap]
    widths = []
    for i, k in enumerate(sizes):
        values = {v[i] for v in markers.values()}
        width = max(values).bit_length()
        require(max(map(len, knowledge[i].values())) == len(values) == k, "Alphabet differs")
        require((k - 1).bit_length() <= width <= (k - 1).bit_length() + int(i == 0), "Incorrect width")
        widths.append(width)
    require(edges == cap * (cap + 1) and markers[0, 0] == (0, 0, 0), "Unexpected prefix graph")
    return dict(cap=cap, symbols=sizes, widths=widths, transitions=edges)


if __name__ == "__main__":
    records = [check(n) for n in range(1, 65)]
    save(ROOT / "out/restart-theory.json", records)
    print(
        "Checked 64 finite instances of the marker formulas, with",
        sum(v["transitions"] for v in records),
        "edges each across three codes.",
    )
