"""Native binding for a trusted, unmodified Structured Text file and a named signal map.

Generate only port assignments. MATIEC compiles the engineer's complete source.
No C fragment or executable is ever loaded from a supplied regression file.
"""

import ctypes as c
import fcntl
import os
import re
from functools import lru_cache

from .cases import ROOT
from .runtime import INPUTS, OUTPUTS, Int, Words, canonical, digest, executable

INTS = set("SINT USINT INT UINT DINT UDINT BYTE WORD DWORD".split())


def identifier(name):
    if not isinstance(name, str) or not re.fullmatch(r"[A-Za-z_]\w*", name, re.ASCII):
        raise ValueError("Invalid IEC identifier")
    return name.upper()


def lexical_source(text, *, preserve_blocks=False):
    """Read the symbolic subset's comments in order, without joining tokens.

    The pinned MATIEC build does not consume an initial UTF-8 signature or
    double-slash remarks. The archived source and every location inside its
    program remain unchanged. For the compiler, mask line comments only and
    enable MATIEC's nested IEC comment handling.
    """
    text = text.removeprefix("\ufeff")
    out = []
    i = 0
    while i < len(text):
        if text.startswith("//", i):
            end = text.find("\n", i)
            if end < 0:
                end = len(text)
            out.append("".join(c if c == "\r" else " " for c in text[i:end]))
            i = end
        elif text.startswith("(*", i):
            j = i + 2
            depth = 1
            while j < len(text) and depth:
                if text.startswith("(*", j):
                    depth += 1
                    j += 2
                elif text.startswith("*)", j):
                    depth -= 1
                    j += 2
                else:
                    j += 1
            if depth:
                raise ValueError("Unclosed IEC comment")
            out.append(text[i:j] if preserve_blocks else " ")
            i = j
        else:
            out.append(text[i])
            i += 1
    return "".join(out)


def declarations(text):
    # Scope and direction are obtained independently of the browser's code
    # generator. The emitted POUS.h is also checked before compiling C.
    clean = lexical_source(text)
    header = re.match(r"\s*(PROGRAM|FUNCTION_BLOCK)\s+([A-Za-z_]\w*)\b", clean, re.I)
    if not header:
        raise ValueError("Expected a cyclic PROGRAM or FUNCTION_BLOCK")
    kind, pou = header.groups()
    fields = {}
    for match in re.finditer(
        r"\b(VAR_INPUT|VAR_OUTPUT|VAR)\b\s*(?:(RETAIN|NON_RETAIN|CONSTANT)\b)?(.*?)\bEND_VAR\b",
        clean,
        re.S | re.I,
    ):
        scope, storage, body = match.groups()
        if (storage or "").upper() == "CONSTANT":
            continue
        for group in body.split(";"):
            if not group.strip():
                continue
            part = re.fullmatch(r"\s*([\w,\s]+?)\s*:\s*(\w+)\s*(?::=.*)?", group, re.S)
            if not part:
                raise ValueError("Unsupported port declaration")
            for field in part[1].split(","):
                name = identifier(field.strip())
                if name in fields:
                    raise ValueError("Ambiguous signal")
                fields[name] = (scope.upper(), part[2].upper())
    return kind.upper(), identifier(pou), fields


def generate(text, mapping):
    kind, pou, ports = declarations(text)
    if mapping.get("format") != "cellproof.signals.v1" or mapping["kind"] != kind:
        raise ValueError("Wrong program or mapping type")
    if set(mapping) != set("format pou kind signals constants".split()):
        raise ValueError("Unknown map fields")
    identifier(mapping["pou"])
    signals = mapping["signals"]
    if set(signals) - set(INPUTS + OUTPUTS):
        raise ValueError("Unknown signal in map")
    seen = {}
    load = []
    read = []

    def take(name, out):
        key = identifier(name)
        if key in seen or key not in ports:
            raise ValueError("Repeated or missing port " + key)
        scope, typ = ports[key]
        if not out and kind == "FUNCTION_BLOCK" and scope == "VAR":
            raise ValueError("Cannot drive private state")
        if scope != "VAR" and (scope == "VAR_OUTPUT") != out:
            raise ValueError("Reversed port " + key)
        seen[key] = typ
        return key, typ

    for out, roles in ((False, INPUTS), (True, OUTPUTS)):
        for i, role in enumerate(roles):
            if role not in signals:
                if out:
                    raise ValueError("Missing output " + role)
                continue
            link = signals[role]
            if set(link) != {"name", "type", "invert"}:
                raise ValueError("Bad map entry")
            pin, typ = take(link["name"], out)
            logical = i < (4 if out else 12)
            idle = role == "phase" and typ == "BOOL"
            invert = link["invert"]
            if (
                typ != link["type"]
                or type(invert) is not bool
                or (not logical and not idle and (typ not in INTS or invert))
                or (logical and typ != "BOOL")
            ):
                raise ValueError("Type mismatch for " + pin)
            active = "!" if invert else ""
            if out:
                option = " ? 5 : 0" if idle else ""
                read.append(f"    y[{i}] = {active}p->{pin}.value{option};")
            else:
                load.append(f"    p->{pin}.value = {active}x[{i}];")
    for field, value in sorted(mapping["constants"].items()):
        pin, typ = take(field, False)
        if type(value) is not int or value not in (0, 1) or typ not in INTS | {"BOOL"}:
            raise ValueError("Bad input constant")
        load.append(f"    p->{pin}.value = {value};")
    missing = [name for name, (scope, _) in ports.items() if scope == "VAR_INPUT" and name not in seen]
    if missing:
        raise ValueError(f"Unbound input(s) {missing}")
    alias = "CP_ADAPTED_" + pou
    lines = [
        "// MATIEC process-image adapter. Compile with -DCP_SCAN_MS=<period in ms>.",
        "// The original Structured Text is compiled separately and never rewritten.",
        "#include <stdlib.h>",
        '#include "iec_std_lib.h"',
        '#include "accessor.h"',
        '#include "POUS.h"',
        '#include "POUS.c"',
        "TIME __CURRENT_TIME;",
        f"typedef struct {{ {pou}_data__ plc; int ms; }} {alias};",
        "void *cp_create(void) {",
        f"    {alias} *a = calloc(1, sizeof *a);",
        f"    if (a) {pou}_init__(&a->plc, 0);",
        "    return a;",
        "}",
        "void cp_destroy(void *a) { free(a); }",
        "void cp_scan(void *state, const int *x, int *y) {",
        f"    {alias} *a = state;",
        f"    {pou}_data__ *p = &a->plc;",
        "    __CURRENT_TIME.tv_sec = a->ms / 1000;",
        "    __CURRENT_TIME.tv_nsec = (a->ms % 1000) * 1000000;",
        *load,
        f"    {pou}_body__(p);",
        *read,
        "    a->ms += CP_SCAN_MS;",
        "}",
        "",
    ]
    return "\n".join(lines), pou, seen


@lru_cache(None)
def compiler_digest():
    return digest((ROOT / "build/matiec/iec2c").read_bytes())


@lru_cache(32)
def _build(text, bindings, scan):
    import json

    if type(scan) is not int or not 4 <= scan <= 25:
        raise ValueError("Unsupported cyclic period")
    code, name, pins = generate(text, json.loads(bindings))
    prepared = lexical_source(text, preserve_blocks=True)
    compiler = ROOT / "build/matiec/iec2c"
    if not compiler.is_file():
        raise ValueError("Run make bootstrap before compiling a native controller.")
    twin = ROOT / "native/twin.c"
    lib = ROOT / ".work/matiec/lib"
    key = digest(
        canonical(
            [
                digest(text),
                digest(prepared),
                digest(code),
                scan,
                compiler_digest(),
                digest(twin.read_bytes()),
                "nested-v1",
            ]
        )
    )
    folder = ROOT / "build/imported" / key
    folder.mkdir(parents=True, exist_ok=True)
    so = folder / "program.so"
    with (folder / "compile.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        if not so.is_file():
            (folder / "controller.st").write_bytes(text.encode())
            unit = "controller.st"
            if prepared != text:
                unit = "compiler-input.st"
                (folder / unit).write_bytes(prepared.encode())
            executable([compiler, "-n", "-I", lib, "-T", ".", unit], folder)
            if (folder / "LOCATED_VARIABLES.h").read_bytes().strip():
                raise ValueError("Located I/O is outside the offline fixture")
            header = (folder / "POUS.h").read_text()
            groups = re.findall(r"__DECLARE_(?:FB|PROGRAM)_TYPE\((\w+),", header)
            if groups != [name]:
                raise ValueError("Expected one controller body")
            actual = {field: typ for typ, field in re.findall(r"__DECLARE_VAR\((\w+),(\w+)\)", header)}
            if not all(actual.get(k) == v for k, v in pins.items()):
                raise ValueError("Compiled binding differs")
            (folder / "adapter.c").write_text(code)
            executable(
                [
                    os.environ.get("CC", "cc"),
                    "-O2",
                    "-std=gnu11",
                    "-fPIC",
                    "-shared",
                    "-I",
                    lib / "C",
                    "-I",
                    ".",
                    f"-DCP_SCAN_MS={scan}",
                    "adapter.c",
                    twin,
                    "-lm",
                    "-o",
                    "program.tmp",
                ],
                folder,
            )
            os.replace(folder / "program.tmp", so)
        if (folder / "controller.st").read_bytes() != text.encode() or (
            folder / "adapter.c"
        ).read_text() != code:
            raise ValueError("Stale native wrapper")
    result = c.CDLL(str(so))
    for fn, args, out in [
        ("cp_create", [], c.c_void_p),
        ("cp_scan", [c.c_void_p, Words, Words], None),
        ("cp_destroy", [c.c_void_p], None),
    ]:
        func = getattr(result, fn)
        func.argtypes = args
        func.restype = out
    # The existing plant's ABI, with no alternate execution model.
    from .runtime import Event, Exchange, Row

    result.cp_run.argtypes = [Words, Words, Int, c.POINTER(Row), c.POINTER(Event), Exchange, Words]
    result.cp_run.restype = Int
    return result


def compile_mapped(text, mapping, period):
    return _build(text, canonical(mapping), period)
