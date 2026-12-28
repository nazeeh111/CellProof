"""Build a pinned MATIEC compiler with just Python, git, C++17, Flex and Bison."""

import concurrent.futures
import os
import re
from pathlib import Path
from subprocess import check_output, run

REV = "dd35fae5004b5c678a8e31d0afe96fd504f7166b"
ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / ".work" / "matiec"
OUT = ROOT / "build" / "matiec"
CXX = os.environ.get("CXX", "c++")


def build():
    if not (SRC / ".git").exists():
        SRC.mkdir(parents=True, exist_ok=True)
        run(["git", "init", "-q", str(SRC)], check=True)
    rev = run(["git", "rev-parse", "--verify", "HEAD"], cwd=SRC, capture_output=True, text=True)
    if rev.returncode:
        run(
            ["git", "fetch", "--depth=1", "https://github.com/beremiz/matiec.git", REV],
            cwd=SRC,
            check=True,
        )
        run(["git", "checkout", "--detach", REV], cwd=SRC, check=True)
    if check_output(["git", "rev-parse", "HEAD"], cwd=SRC, text=True).strip() != REV:
        raise SystemExit("Unexpected MATIEC revision. Move .work/matiec aside and retry.")
    run(["git", "diff", "--quiet", "HEAD"], cwd=SRC, check=True)
    (OUT / "config").mkdir(parents=True, exist_ok=True)
    config = (SRC / "cmake/config.h.in").read_text()
    for key, val in dict(
        PROJECT_NAME="matiec",
        PROJECT_VERSION="0.1",
        MATIEC_INSTALL_LIBDIR="",
        MATIEC_RELATIVE_LIBDIR="../share/matiec/lib",
        CMAKE_CURRENT_SOURCE_DIR=SRC.as_posix(),
    ).items():
        config = config.replace("@" + key + "@", val)
    (OUT / "config/config.h").write_text(config)
    grammar = (SRC / "stage1_2/iec_bison.yy").read_text()
    prefix = ""
    if re.search(r"\b2\.3\b", check_output(["bison", "--version"], text=True).splitlines()[0]):
        # Apple ships Bison 2.3. Move the location typedef to the generated
        # header. The parser already includes that header in its prologue.
        pre, rest = grammar.split("\n%code requires {", 1)
        prefix, post = rest.split("\n}\n", 1)
        grammar = pre + "\n" + post
    (OUT / "iec_bison.yy").write_text(grammar)
    run(["bison", "-d", "-o", "iec_bison.cc", "iec_bison.yy"], cwd=OUT, check=True)
    header = OUT / "iec_bison.hh"
    if prefix:
        header.write_text(prefix + "\n" + header.read_text())
    run(
        ["flex", "--warn", "--nounistd", "-o", "iec_flex.cc", str(SRC / "stage1_2/iec_flex.ll")],
        cwd=OUT,
        check=True,
    )
    manifest = (
        (SRC / "CMakeLists.txt")
        .read_text()
        .split("add_library(matiec_frontend OBJECT")[1]
        .split("add_dependencies(")[0]
    )
    sources = [SRC / s for s in re.findall(r"^\s*([a-zA-Z0-9_/]+\.cc)", manifest, re.M)]
    sources += [
        OUT / "iec_bison.cc",
        OUT / "iec_flex.cc",
        SRC / "stage4/stage4.cc",
        SRC / "stage4/generate_c/generate_c.cc",
        SRC / "main.cc",
    ]

    # The upstream CMake target relaxes just the generated parser on GCC.
    is_gcc = "clang" not in check_output([CXX, "--version"], text=True).lower()
    relaxed = {"iec_bison.cc", "iec_flex.cc", "create_enumtype_conversion_functions.cc", "stage1_2.cc"}

    def compile_one(src):
        obj = OUT / (src.stem + ".o")
        if obj.is_file() and obj.stat().st_mtime > src.stat().st_mtime:
            return obj
        run(
            [
                CXX,
                "-std=c++17",
                "-O1",
                *(
                    ["-fpermissive", "-Wno-free-nonheap-object"]
                    if is_gcc and src.name in relaxed
                    else []
                ),
                "-Wno-overloaded-virtual",
                "-Wno-unused-value",
                "-DMATIEC_CMAKE_BUILD",
                '-DHGVERSION="' + REV[:12] + '"',
                "-DYY_BUF_SIZE=65536",
                '-DDEFAULT_LIBDIR="' + str(SRC / "lib") + '"',
                "-I" + str(OUT),
                "-I" + str(SRC / "stage1_2"),
                "-c",
                str(src),
                "-o",
                str(obj),
            ],
            check=True,
        )
        return obj

    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
        objects = list(pool.map(compile_one, sources))
    run([CXX, *objects, "-o", OUT / "iec2c"], check=True)
    run([OUT / "iec2c", "-v"], check=True)


if __name__ == "__main__":
    build()
