"""Predict the one-scan-late storage hazard from received PLC inputs only."""


def vulnerable(images):
    """Indices where the previous credit is missing and cannot be replayed.

    The claim is conditional on a consecutive, stable single-receipt image.
    The caller supplies just the fourteen input words per scan, in order.
    """
    booked = 0
    last = 0
    advanced = False
    for i, x in enumerate(images):
        permit, fresh = x[0], x[1]
        n = x[13]
        if n < last or n > booked + 1 or (advanced and n != booked):
            raise ValueError("Input violates the single-outstanding-receipt premise")
        eligible = bool(permit and fresh)
        if advanced and not eligible:
            yield i
        advanced = eligible and n > booked
        if eligible:
            booked = n
        last = n
