"""Build an unmodified, pinned lwIP transport using its IPv4 loop interface."""

import os
import subprocess as sp
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / ".work/lwip"
REV = "77dcd25a72509eb83f72b033d219b1d40cd8eb95"


def build():
    if not (SRC / ".git").exists():
        SRC.mkdir(parents=True, exist_ok=True)
        sp.run(["git", "init", "-q", SRC], check=True)
    if sp.run(["git", "rev-parse", "--verify", "HEAD"], cwd=SRC, capture_output=True).returncode:
        sp.run(
            ["git", "fetch", "--depth=1", "https://github.com/lwip-tcpip/lwip.git", REV],
            cwd=SRC,
            check=True,
        )
        sp.run(["git", "checkout", "--detach", REV], cwd=SRC, check=True)
    if sp.check_output(["git", "rev-parse", "HEAD"], cwd=SRC, text=True).strip() != REV:
        raise SystemExit("Unexpected lwIP revision")
    sp.run(["git", "diff", "--quiet", "HEAD"], cwd=SRC, check=True)
    core = SRC / "src/core"
    names = "init def inet_chksum ip mem memp netif pbuf stats sys tcp tcp_in tcp_out timeouts ipv4/ip4 ipv4/ip4_addr"
    files = [core / (name + ".c") for name in names.split()]
    (ROOT / "build").mkdir(exist_ok=True)
    sp.run(
        [
            os.getenv("CC", "cc"),
            "-std=gnu11",
            "-O2",
            "-shared",
            "-fPIC",
            "-I",
            ROOT / "native/ip",
            "-I",
            SRC / "src/include",
            *files,
            ROOT / "native/ip/loopback.c",
            "-o",
            ROOT / "build/loopback.so",
        ],
        check=True,
    )


if __name__ == "__main__":
    build()
