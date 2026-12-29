"""Recreate a local scan process mid-order with only its simulated marker.

The parent hosts a simulated retained field, the receiver and the Modbus
connection. The child receives the marker at creation and then only 14 input
words per scan. A replacement worker never receives the previous counts.
"""

import argparse
import os
import subprocess
import sys
from pathlib import Path
from struct import Struct

from cellproof.cases import ROOT, Case, Fault
from cellproof.reboot import module, replay
from cellproof.runtime import Controller, Int, digest, save
from cellproof.wire import modbus_run
from checks.audit import EXPECTED, inspect
from checks.packets import audit_pcap
from checks.verify import require

REQUEST = Struct("<14i")
ANSWER = Struct("<10i")
NAMES = ("volatile", "blind", "number", "tray", "late")


def worker(name, mark):
    lib = module(name)
    plc = Controller(lib)
    lib.cp_load(plc.ptr, (Int * 3)(), mark)
    while True:
        msg = sys.stdin.buffer.read(REQUEST.size)
        if not msg:
            # Simulated controller process loss without shutdown handlers.
            # The parent has already captured the published scan, if any.
            os._exit(0)
        values = plc.scan(REQUEST.unpack(msg))
        sys.stdout.buffer.write(ANSWER.pack(*values, lib.cp_read(plc.ptr)))
        sys.stdout.buffer.flush()


class Supervisor:
    def __init__(self, name, cuts):
        self.name = name
        self.cuts = cuts
        self.index = 0
        self.instances = set()
        self.history = []
        self.used = []
        self.proc = None

    def open(self, mark):
        self.proc = subprocess.Popen(
            [sys.executable, "-m", "checks.restart_process", "--worker", self.name, "--mark", str(mark)],
            cwd=ROOT,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
        )
        require(self.proc.pid not in self.instances, "Worker identity repeated")
        self.instances.add(self.proc.pid)
        self.used.append([self.index, mark])

    def close(self):
        if self.proc is not None:
            child = self.proc
            self.proc = None
            try:
                child.stdin.close()
                require(child.wait(timeout=30) == 0, "Worker failed")
            finally:
                child.stdout.close()

    def __enter__(self):
        self.open(0)
        return self

    def __exit__(self, *error):
        self.close()

    def scan(self, x):
        if self.index in self.cuts:
            self.close()
            mark = self.history[-1] if self.history else 0
            if self.name == "late":
                mark = self.history[-2] if len(self.history) >= 2 else 0
            self.open(mark)
        self.proc.stdin.write(REQUEST.pack(*x))
        self.proc.stdin.flush()
        response = self.proc.stdout.read(ANSWER.size)
        require(len(response) == ANSWER.size, "Missing scan from process")
        *outputs, marker = ANSWER.unpack(response)
        self.index += 1
        self.history.append(marker)
        return outputs


def check(case, cuts, name):
    direct, markers = replay(case, name, cuts)
    parent = Supervisor(name, {t // case.scan for t in cuts})
    received, capture = modbus_run(module(name), case, controller=lambda _: parent)
    require(
        len(parent.instances) == len(cuts) + 1 and parent.history == markers[:], "Worker history differs"
    )
    require(
        direct.fingerprint() == received.fingerprint(), "Recreated process differs from native replay"
    )
    return dict(
        policy=name,
        case=case.to_dict(),
        cuts=cuts,
        started=len(parent.instances),
        words_supplied_by_scan=parent.used,
        trace=received.fingerprint(),
        audit=inspect(received),
        tcp=audit_pcap(capture, received),
        capture=digest(capture),
    ), capture


def run(out):
    out.mkdir(parents=True, exist_ok=True)
    tests = {}
    for name in NAMES:
        for label, job, cuts in [
            ("published", Case((Fault("pause", 580, 1),), lot="G"), [580]),
            ("pending", Case((Fault("pause", 570, 11),), lot="G"), [580]),
            ("several", Case(lot="RGRG", mismatch=1), [850, 1670, 2490, 3370]),
        ]:
            key = label + "-" + name
            answer, wire = check(job, cuts, name)
            tests[key] = answer
            if name in ("blind", "number", "tray"):
                require(answer["audit"]["passed"], "Correct state rejected")
            if label == "published" and name in ("volatile", "late"):
                require(not answer["audit"]["passed"], "Expected loss or late write was accepted")
            if label == "published" and name in ("volatile", "late", "tray"):
                (out / (key + ".pcap")).write_bytes(wire)
            print(
                key,
                answer["started"],
                "processes",
                answer["tcp"]["transactions"],
                "transactions",
                list(answer["audit"]["failures"]) or "pass",
                flush=True,
            )
    summary = dict(
        requirements=EXPECTED,
        scenarios=tests,
        workers=sum(row["started"] for row in tests.values()),
        transactions=sum(row["tcp"]["transactions"] for row in tests.values()),
        scans=sum(row["tcp"]["scans"] for row in tests.values()),
    )
    save(out / "process.json", summary)
    return summary


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--worker", choices=NAMES)
    parser.add_argument("--mark", type=int, default=0)
    parser.add_argument("--out", type=Path, default=ROOT / "out/restart-process")
    args = parser.parse_args()
    if args.worker:
        if not 0 <= args.mark < 32:
            parser.error("Out of range")
        worker(args.worker, args.mark)
    else:
        stats = run(args.out)
        print(
            stats["workers"], "processes", stats["scans"], "scans", stats["transactions"], "transactions"
        )
