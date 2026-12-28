"""Independent capture reader for the isolated IPv4/Modbus fixture."""

from struct import pack, unpack, unpack_from


def check(condition, why):
    if not condition:
        raise ValueError(why)


def checksum(data):
    if len(data) % 2:
        data += b"\0"
    total = sum(unpack(">" + str(len(data) // 2) + "H", data))
    while total >> 16:
        total = (total & 65535) + (total >> 16)
    return total


def audit_pcap(data, trace):
    check(unpack_from("<IHHIIII", data) == (0xA1B2C3D4, 2, 4, 0, 0, 1536, 101), "PCAP format")
    pos = 24
    seen_syn = set()
    fins = set()
    streams = [bytearray(), bytearray()]
    offsets = [0, 0]
    client = None
    n = 0
    while pos < len(data):
        _, _, size, actual = unpack_from("<IIII", data, pos)
        n += 1
        ip = data[pos + 16 : pos + 16 + size]
        pos += 16 + size
        check(
            size == actual == len(ip) and size >= 40 and ip[0] == 69 and ip[9] == 6, "Unexpected packet"
        )
        check(
            ip[12:20] == bytes([127, 0, 0, 1]) * 2 and unpack_from(">H", ip, 2)[0] == size,
            "Not isolated IPv4",
        )
        check(checksum(ip[:20]) == 65535, "IPv4 checksum")
        tcp = ip[20:]
        check(checksum(ip[12:20] + pack(">HH", 6, len(tcp)) + tcp) == 65535, "TCP checksum")
        src, dst, seq = unpack_from(">HHI", tcp)
        if not client:
            client = src
        check((src, dst) in ((502, client), (client, 502)), "Unexpected port")
        k = int(src == 502)
        flags = tcp[13]
        if flags & 2:
            check(k not in seen_syn, "Duplicate start")
            seen_syn.add(k)
            offsets[k] = seq + 1
        else:
            check(seq == offsets[k], "Missing or duplicated stream segment")
        payload = tcp[4 * (tcp[12] >> 4) :]
        streams[k].extend(payload)
        offsets[k] += len(payload) + int(bool(flags & 1))
        if flags & 1:
            fins.add(k)
        check(not flags & 4, "Aborted transfer")
    check(seen_syn == fins == {0, 1}, "Incomplete connection lifetime")
    for k, stream in enumerate(streams):
        pos = 0
        for i, row in enumerate(trace.rows):
            for f in range(2):
                tag, proto, length, unit = unpack_from(">HHHB", stream, pos)
                check((tag, proto, unit) == (2 * i + f + 1, 0, 1), "Transaction header")
                pdu = stream[pos + 7 : pos + 6 + length]
                pos += 6 + length
                if f == 0:
                    expected = pack(">BHH", 16, 0, 14)
                    if k == 0:
                        expected += pack(">B14H", 28, *row.x)
                else:
                    expected = pack(">BB9H", 3, 18, *row.y) if k else pack(">BHH", 3, 100, 9)
                check(pdu == expected, f"Invalid function or register values on scan {i}")
        check(pos == len(stream), "Unexpected trailing bytes")
    return dict(
        packets=n,
        scans=len(trace.rows),
        transactions=2 * len(trace.rows),
        request_bytes=len(streams[0]),
        response_bytes=len(streams[1]),
    )
