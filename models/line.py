"""Independent line for transfer testing. No C plant calls or event imports.

Time advances in ms. The drive has a first-order velocity response, a speed
dead band and load-dependent slip. The captured carrier settles against a
compliant stop before the exposure begins. Release, return and the bus run
on their own clocks. The tick order preserves the published input contract.
"""

from dataclasses import dataclass
from math import exp

from cellproof.cases import KINDS
from cellproof.runtime import Event, Row, Trace


@dataclass(frozen=True)
class Response:
    distance: float
    velocity: float


def response(v, target, tau, dt=1.0):
    """Closed form of dv/dt = (target-v)/tau on a constant input."""
    decay = exp(-dt / tau)
    return Response(target * dt + (v - target) * tau * (1.0 - decay), target + (v - target) * decay)


def numeric(v, target, tau, dt=1.0):
    """Independent fourth-order integration in four substeps."""
    x = 0.0
    h = dt / 4
    for _ in range(4):
        a = (target - v) / tau
        mid = v + a * h / 2
        b = (target - mid) / tau
        second = v + b * h / 2
        c = (target - second) / tau
        last = v + c * h
        d = (target - last) / tau
        x += h * (v + 2 * mid + 2 * second + last) / 6
        v += h * (a + 2 * b + 2 * c + d) / 6
    return Response(x, v)


def simulate_line(job, scan, *, step=response):
    if any(f.kind not in ("pause", "jam", "arm", "camera", "link") for f in job.faults):
        raise ValueError("Unsupported independent-line disturbance")
    n = len(job.lot)
    pending = {}
    delivered = {}
    command = [0] * 9
    image = [0] * 14
    next_poll = job.offset
    stamp = -1
    rows = []
    events = []
    ticket = 1
    x = velocity = 0.0
    contact = locked = False
    settle = exposure = 0
    complete = False
    busy = False
    elapsed = duration = release = tray = 0
    last_bin = receipt = 0
    bins = [0, 0]
    was_permitted = True
    disturbances = [set() for _ in range(job.deadline + 1)]
    for f in job.faults:
        for j in range(f.at, f.at + f.span):
            disturbances[j].add(f.kind)

    def quality():
        return int(bool(ticket) and job.lot[ticket - 1] == "R")

    def event(code, value=0, who=None):
        events.append(Event(t, code, ticket if who is None else who, value))

    t = 0
    event(0, quality())
    for t, faults in enumerate(disturbances):
        permit = "pause" not in faults
        arm = "arm" not in faults
        stuck = "jam" in faults
        if permit != was_permitted:
            event(12 if permit else 11, int(busy))
        was_permitted = permit
        # Both delay patterns depend on their issuing time, never the chosen program.
        if t in pending:
            command = pending.pop(t)
        if t == next_poll:
            next_poll = t + max(2, job.bus + ((t * 31 + ticket * 7) % 5) - 2)
            if "link" not in faults:
                delay = job.rx + ((17 * t + ticket) % 13)
                sample = [
                    0,
                    0,
                    int(x >= 229000 and not busy),
                    int(locked),
                    int(velocity > 0 or settle > 0),
                    int(complete),
                    int(complete and quality()),
                    1,
                    int(stuck),
                    int(arm),
                    int(busy),
                    last_bin,
                    ticket,
                    receipt,
                ]
                delivered.setdefault(t + delay, []).append((t, sample))
        for sample_time, sample in delivered.pop(t, ()):
            if sample_time > stamp:
                stamp, image = sample_time, sample
            else:
                event(10, stamp, sample_time)

        if t % job.scan == 0:
            age = t - stamp if stamp >= 0 else -1
            observed = [int(permit), int(0 <= age <= 42)] + image[2:]
            answer = scan(observed)
            if len(answer) != 9:
                raise ValueError("Wrong output count")
            row = Row()
            row.ms = t
            row.age = age
            row.part = ticket
            row.position = round(x)
            row.velocity = round(velocity)
            row.motion = 1000 * elapsed // duration if busy else 0
            row.deposited = receipt
            row.good, row.scrap = bins
            row.faults = sum(1 << KINDS.index(k) for k in faults)
            row.x[:] = observed
            row.y[:] = answer
            rows.append(row)
            lag = job.tx + (t // job.scan * 5) % 4
            if lag:
                pending[t + lag] = answer
            else:
                command = answer
        belt, servo, pick, divert, wanted = command[:5]
        if not busy and permit and arm and servo and pick and wanted > receipt:
            if not locked or wanted != ticket:
                event(6, round(x), wanted)
            else:
                if velocity or settle:
                    event(7, round(velocity))
                if not complete:
                    event(8, exposure)
                busy = True
                elapsed = 0
                tray = int(bool(divert))
                duration = job.cycle + 19 * tray + 7 * (ticket % 4)
                release = (duration * (63 + 11 * tray) + 99) // 100
                event(3, tray)
                contact = locked = complete = False
                exposure = settle = 0
        if busy and permit and servo and arm:
            elapsed += 1
            if elapsed == release:
                last_bin, receipt = tray, ticket
                bins[tray] += 1
                event(4, tray)
                if quality() != tray:
                    event(9, tray)
            if elapsed == duration:
                event(5)
                busy = False
                ticket = receipt + 1 if receipt < n else 0
                x = 0.0
                if ticket:
                    event(0, quality())

        # A blocked pallet cannot advance even when the rollers are moving.
        demand = job.speed if belt and permit and not busy and not stuck else 0
        tau = (21 + 4 * quality() + ticket % 5) if demand else job.brake
        if velocity or demand:
            result = step(velocity, demand, tau)
            velocity = result.velocity if demand or result.velocity >= 5 else 0.0
            if ticket and not busy and not contact and not stuck:
                slip = 0.91 - 0.015 * quality() + 0.007 * ((ticket * 3) % 5)
                x += result.distance * slip
                if x >= 240000:
                    x = 240000.0
                    contact = True
                    settle = 9 + 4 * quality() + ticket % 3
        if contact and not locked:
            settle -= 1
            if settle == 0:
                locked = True
                event(1, round(velocity))
        if locked and not complete:
            # A missing exposure or a rolling carrier forces a new image.
            exposure = exposure + 1 if not velocity and "camera" not in faults else 0
            if exposure >= job.dwell + 3 * (ticket % 3):
                complete = True
                event(2, quality())

    return Trace(job, (Row * len(rows))(*rows), (Event * len(events))(*events))
