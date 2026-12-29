"""Bundle reviewed restore programs, inputs and reduction records for local use."""

import json

from cellproof.cases import ROOT, Case, Fault
from cellproof.retention import CODECS, POLICIES, program
from cellproof.runtime import digest
from checks.audit import EXPECTED


def cases(sources):
    base = ROOT / "results/restarts"
    summary = json.loads((base / "summary.json").read_text())
    manifest = json.loads((base / "inputs.json").read_text())
    limits = json.loads((base / "limits.json").read_text())
    forecast = json.loads((base / "prediction.json").read_text())
    if any(report["requirements"] != EXPECTED for report in (limits, forecast, summary)):
        raise ValueError("Restart verification rules differ")
    modes = {}
    for name in POLICIES:
        st = program(name)
        if digest(st) != manifest["programs"][name]:
            raise ValueError("Unreviewed restart program")
        if st not in sources:
            sources.append(st)
        modes[name] = sources.index(st)
    gallery = []
    example = json.loads((ROOT / "examples/restart-blackout.json").read_text())
    gallery.append(
        dict(title="15 ms packet loss", case=example["case"], cut=example["restart"], mode="late")
    )
    gallery.append(
        dict(
            title="Two rejects · same cut",
            case=Case((Fault("pause", 1240, 1),), lot="RR").to_dict(),
            cut=1240,
            mode="totals_first",
        )
    )
    for i, w in enumerate(limits["late_witnesses"]):
        gallery.append(
            dict(
                title=("Already credited" if i == 0 else "Still pending") + " · 580 ms",
                case=w["case"],
                cut=580,
                mode="late",
            )
        )
    labels = {
        "volatile": "Lost memory",
        "totals_first": "Totals written first",
        "ticket_first": "Ticket written first",
        "late": "Delayed save",
        "truncated": "Three-bit limit",
    }
    for name in labels:
        root = ROOT / "evidence/restarts/diagnoses" / name
        reduced = json.loads((root / "minimal.json").read_text())
        if name != "late":
            gallery.append(
                dict(title=labels[name], case=reduced["case"], cut=reduced["restart"], mode=name)
            )
    for witness in forecast["hits"]:
        gallery.append(
            dict(
                title="Reserved · " + witness["key"],
                case=witness["case"],
                cut=witness["at"],
                mode="late",
            )
        )
    cases = []
    for name in POLICIES:
        d = dict(name=name, program=modes[name])
        if name in CODECS:
            d["patch"] = (ROOT / f"controllers/restart/{name}.patch").read_text()
            d["source"] = program(name)
        cases.append(d)
    proof = [
        dict(lot=v["lot"], pause=v["pause_ms"], word=v["tray"], expected=v["required"])
        for v in limits["ledger_witnesses"]
        if v["inputs"][11] == 0
    ]
    return dict(policies=cases, examples=gallery, proof=proof)


def hooks(catalog):
    """Expose just the retained field or the three named legacy fields."""
    ids = list(dict.fromkeys(v["program"] for v in catalog["policies"]))
    legacy = ids[0]
    restore = [
        f"case {legacy}: cell.p{legacy}.GOOD.value=ledger[0]; cell.p{legacy}.SCRAP.value=ledger[1]; cell.p{legacy}.BOOKED.value=ledger[2]; return;"
    ]
    read = []
    for i in ids[1:]:
        restore.append(f"case {i}: cell.p{i}.MARKER.value=mark; return;")
        read.append(f"case {i}: return cell.p{i}.MARKER.value;")
    return (
        "static void cp_restore(void *p,const int *ledger,int mark) { (void)p; switch(selected){"
        + "".join(restore)
        + "} }\n"
        + "static int cp_mark(void *p) { (void)p; switch(selected){"
        + "".join(read)
        + "} return 0; }\n"
        + "static const int cp_model[]={"
        + ",".join(str(v["program"]) for v in catalog["policies"])
        + "};\n"
    )
