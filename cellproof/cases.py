"""Portable disturbances. Time is integer milliseconds from line start."""

import json
from dataclasses import asdict, dataclass, replace
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TRAIN = ("pause", "glint", "brake", "jam", "arm", "camera", "link")
HELD = ("bounce", "reflection", "inertia", "wedge", "brownout", "lens", "reorder", "occlusion")
KINDS = TRAIN + HELD


@dataclass(frozen=True, order=True)
class Fault:
    kind: str
    at: int
    span: int

    def __post_init__(self):
        if self.kind not in KINDS or any(type(v) is not int for v in (self.at, self.span)):
            raise ValueError("Expected a known disturbance and integer times")
        if self.at < 0 or self.span < 1 or self.span > 1500:
            raise ValueError("Invalid disturbance interval")


@dataclass(frozen=True)
class Case:
    faults: tuple[Fault, ...] = ()
    scan: int = 10
    bus: int = 7
    rx: int = 4
    tx: int = 3
    speed: int = 1000  # micrometres/ms, numerically mm/s
    brake: int = 8
    dwell: int = 32
    cycle: int = 360
    mismatch: int = 0
    lot: str = "GRG"
    offset: int = 0

    def __post_init__(self):
        if type(self.lot) is not str or not 1 <= len(self.lot) <= 6 or set(self.lot) - set("GR"):
            raise ValueError("Expected 1 to 6 pieces. G means good and R means reject.")
        for key, low, high in (
            ("scan", 4, 25),
            ("bus", 2, 21),
            ("rx", 0, 17),
            ("tx", 0, 14),
            ("speed", 550, 1500),
            ("brake", 3, 60),
            ("dwell", 10, 150),
            ("cycle", 210, 700),
            ("mismatch", 0, 1),
            ("offset", 0, 20),
        ):
            n = getattr(self, key)
            if type(n) is not int or not low <= n <= high:
                raise ValueError(f"{key} must be an integer in [{low}, {high}]")
        if len(self.faults) > 8 or any(
            not isinstance(f, Fault) or f.at + f.span > self.deadline for f in self.faults
        ):
            raise ValueError("Expected up to eight intervals inside the replay horizon")

    @property
    def deadline(self):
        return 1500 * len(self.lot) + 450

    def params(self):
        rejects = sum(1 << i for i, kind in enumerate(self.lot) if kind == "R")
        return (
            self.scan,
            self.bus,
            self.rx,
            self.tx,
            self.speed,
            self.brake,
            self.dwell,
            self.cycle,
            self.mismatch,
            len(self.lot),
            rejects,
            self.offset,
            self.deadline,
        )

    def without(self, index):
        return replace(self, faults=self.faults[:index] + self.faults[index + 1 :])

    def to_dict(self):
        return asdict(self)

    @classmethod
    def from_dict(cls, obj):
        obj = dict(obj)
        return cls(faults=tuple(Fault(**f) for f in obj.pop("faults", [])), **obj)

    @classmethod
    def load(cls, path):
        return cls.from_dict(json.loads(Path(path).read_text()))
