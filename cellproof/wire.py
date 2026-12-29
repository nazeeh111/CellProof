"""Modbus TCP on an isolated lwIP loop interface. No host socket or physical NIC."""

import ctypes as c
from struct import pack, unpack
from threading import Lock

from .runtime import INPUTS, OUTPUTS, ROOT, Controller, simulate

UNIT = 1
NI, NO = len(INPUTS), len(OUTPUTS)
_session = Lock()
Observer = c.CFUNCTYPE(None, c.c_void_p, c.c_int, c.c_uint)


def adu(seq, pdu):
    return pack(">HHHB", seq, 0, len(pdu) + 1, UNIT) + pdu


def decode(data, expected):
    if not 8 <= len(data) <= 260:
        raise ValueError("Invalid application data unit size")
    seq, proto, length, unit = unpack(">HHHB", data[:7])
    if seq != expected or proto or unit != UNIT or length != len(data) - 6:
        raise ValueError("Invalid Modbus TCP header")
    return data[7:]


def transact(plc, pdu, image):
    fn = pdu[0]
    if fn == 16:
        if len(pdu) != 6 + 2 * NI or pdu[1:6] != pack(">HHB", 0, NI, 2 * NI):
            return bytes([144, 3])
        values = unpack(f">{NI}H", pdu[6:])
        if any(n > 1 for n in values[:12]):
            return bytes([144, 3])
        image[:] = plc.scan(values)
        return pdu[:5]
    if fn == 3:
        if pdu[1:] != pack(">HH", 100, NO):
            return bytes([131, 2])
        return pack(f">BB{NO}H", 3, 2 * NO, *image)
    return bytes([fn | 128, 1])


def modbus_run(module, case, *, controller=Controller):
    """Move the same process image through lwIP, including on a process restart."""
    transport = c.CDLL(str(ROOT / "build/loopback.so"))
    transport.cp_open.argtypes = [Observer]
    transport.cp_send.argtypes = [c.c_int, c.c_char_p, c.c_int, c.c_void_p]
    transport.cp_close.restype = None
    errors = []
    image = [0] * NO
    seq = 0
    # PCAP, DLT_RAW. The transport clock is independent of simulated plant time.
    packets = bytearray(pack("<IHHIIII", 0xA1B2C3D4, 2, 4, 0, 0, 1536, 101))

    @Observer
    def observe(ptr, n, tick):
        packets.extend(pack("<IIII", tick // 1000, tick % 1000 * 1000, n, n))
        packets.extend(c.string_at(ptr, n))

    def send(data, to_server):
        buf = c.create_string_buffer(260)
        n = transport.cp_send(to_server, data, len(data), buf)
        if n != len(data):
            raise ConnectionError(f"lwIP failed to deliver {len(data)} bytes ({n})")
        return buf.raw[:n]

    def request(pdu):
        nonlocal seq
        seq += 1
        received = decode(send(adu(seq, pdu), 1), seq)
        reply = transact(plc, received, image)
        return decode(send(adu(seq, reply), 0), seq)

    def scan(_, x, y):
        try:
            write = pack(f">BHHB{NI}H", 16, 0, NI, 2 * NI, *x[:NI])
            if request(write) != write[:5]:
                raise ValueError("FC16 rejected")
            reply = request(pack(">BHH", 3, 100, NO))
            if reply[:2] != bytes([3, NO * 2]):
                raise ValueError("FC03 rejected")
            for i, value in enumerate(unpack(f">{NO}H", reply[2:])):
                y[i] = value
            return 0
        except Exception as exc:
            errors.append(exc)
            return 1

    with _session, controller(module) as plc:
        try:
            rc = transport.cp_open(observe)
            if rc:
                raise ConnectionError(f"lwIP TCP connection failed ({rc})")
            trace = simulate(module, case, scan)
        finally:
            transport.cp_close()
            if errors:
                raise errors[0]
    if seq != 2 * len(trace.rows) or len(packets) <= 24:
        raise RuntimeError("Incomplete transaction log")
    return trace, bytes(packets)
