"""Build the seeded project corpus. Never imported by the repair search."""

from pathlib import Path

SOURCE = Path(__file__).resolve().parent
# A common source with a single interruption defect. Revert that injection
# before adding each other one. Search only sees an individual .st file.
INJECTIONS = {
    "beam": (
        "IF NOT Located THEN",
        "IF Beam AND NOT Seated THEN\n            Ticket := PartID;\n            Pick := Servo;\n        ELSIF NOT Located THEN",
    ),
    "brake": ("Stopped := NOT Moving;", "Stopped := NOT Moving OR (BrakeScans >= 6);"),
    "jam": ("ELSIF DriveOK THEN", "ELSIF DriveOK AND (PartID = 0) THEN"),
    "servo": ("ELSIF ArmOK THEN", "ELSIF ArmOK AND NOT Busy THEN"),
    "vision": ("Ready := ImageOK;", "Ready := ImageOK OR (WaitScans >= 10);"),
    "network": ("IF Permit AND FrameOK THEN", "IF Permit AND (FrameOK OR Moving) THEN"),
}


def main():
    source = (SOURCE / "Cell.st").read_text()
    target = SOURCE / "specimens"
    target.mkdir(exist_ok=True)
    source = source.replace("IF NOT Permit AND Busy THEN\n    Booked := 0;\nEND_IF;\n\n", "")
    for name, (old, new) in INJECTIONS.items():
        if source.count(old) != 1:
            raise ValueError(old)
        (target / f"{name}.st").write_text(source.replace(old, new))


if __name__ == "__main__":
    main()
