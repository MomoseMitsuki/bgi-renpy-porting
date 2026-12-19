#!/usr/bin/env python3
"""Map a BGI engine crash trace onto source lines in the .bpd disassembly.

The engine prints traces like:

    Thread [ 1 ] , Program [ bitmap._bp ] , SP [ $00002E30 ]
    IP in program [ $00000C07 ] , Instruction [ $9010 ]
    Error Code [ $00000000 ]
    ( ipl._bp - $000018FA )
    ( title._bp - $00000056 )
    ( scrdrv._bp - $00000EF2 )
    ( bitmap._bp - $0000012F )

The disassembler emits `L%05x:` labels and those labels ARE byte addresses, so an
IP can be located by bracketing it between two labels. This works on the .bpd TEXT
alone -- no ._bp binary needed (useful when only the text was kept).

`--frame` values may also be given directly:

    map_trace.py --bpd-dir <dir> --frame bitmap._bp:0xC07 --code 0x9010

Instruction decoding needs the toolkit's opcode table. Without it the tool still
does the IP -> line mapping (the valuable part) and prints the raw code.

ASCII-only stdout; --out writes UTF-8.
"""

from __future__ import annotations

import argparse
import os
import re
import sys

RE_LABEL = re.compile(r"^L([0-9a-fA-F]{5,}):")
RE_ADDEND = re.compile(r"^#label-addend L([0-9a-fA-F]{5,}) ([+-]\d+)")
RE_TRACE_IP = re.compile(
    r"IP in program \[\s*\$(?P<ip>[0-9a-fA-F]+)\s*\]\s*,?\s*Instruction \[\s*\$(?P<code>[0-9a-fA-F]+)\s*\]"
)
RE_TRACE_PROG = re.compile(r"Program \[\s*(?P<prog>[\w\.]+?)\s*\]")
RE_TRACE_FRAME = re.compile(r"\(\s*(?P<prog>[\w\.]+?)\s*-\s*\$(?P<ip>[0-9a-fA-F]+)\s*\)")
RE_CALL = re.compile(r"^\s*([a-zA-Z_][\w]*)\s*\(")


def read_lines(path):
    with open(path, "r", encoding="utf-8", errors="replace") as fh:
        return [re.sub(r"^[0-9a-fA-F]{6} ", "", l.rstrip("\n")) for l in fh]


def bpd_path(bpd_dir, prog):
    if not re.fullmatch(r"[\w.-]+", prog):
        return None
    base = re.sub(r"\._bp$", "", prog, flags=re.I)
    for suffix in ("._bp.bpd", ".bpd", "._bp.bpd.txt", ".bpd.txt", "._bp.txt"):
        p = os.path.join(bpd_dir, base + suffix)
        if os.path.isfile(p):
            return p
    return None


def labels_of(lines):
    """[(addr, lineno)] for real labels only, plus addend labels separately."""
    real, addend = [], []
    for i, line in enumerate(lines, 1):
        m = RE_LABEL.match(line)
        if m:
            real.append((int(m.group(1), 16), i))
        m = RE_ADDEND.match(line)
        if m:
            addend.append((int(m.group(1), 16), i, int(m.group(2))))
    return real, addend


def find_bpop(start_dir):
    """Walk up from start_dir looking for the toolkit's opcode table."""
    cur = os.path.abspath(start_dir)
    for _ in range(8):
        for rel in (os.path.join("BGItools", "bgi_toolkit", "bgi_toolkit", "asdis", "bp", "bpop.py"),
                    os.path.join("bgi_toolkit", "bgi_toolkit", "asdis", "bp", "bpop.py"),
                    os.path.join("asdis", "bp", "bpop.py")):
            p = os.path.join(cur, rel)
            if os.path.isfile(p):
                return p
        parent = os.path.dirname(cur)
        if parent == cur:
            break
        cur = parent
    return None


def load_opcode_names(bpop_path):
    """Parse `OP:SUB name` / `OP name` rows out of bpop.py."""
    if not bpop_path:
        return {}
    names = {}
    try:
        with open(bpop_path, "r", encoding="utf-8", errors="replace") as fh:
            for line in fh:
                m = re.match(r"^([0-9A-F]{2}):([0-9A-F]{2})\s+(\w+)", line.strip())
                if m:
                    names[(int(m.group(1), 16), int(m.group(2), 16))] = m.group(3)
    except OSError:
        return {}
    return names


def decode_code(code, names):
    if code is None:
        return None
    op, sub = (code >> 8) & 0xFF, code & 0xFF
    if (op, sub) in names:
        return "op %#04x -> %s" % (code, names[(op, sub)])
    return "op %#04x (op %#02x sub %#02x; no name in table)" % (code, op, sub)


def locate(lines, ip, ctx):
    real, _ = labels_of(lines)
    if not real:
        return None
    before = [x for x in real if x[0] <= ip]
    after = [x for x in real if x[0] > ip]
    if before:
        start_addr, start_line = before[-1]
    else:
        start_addr, start_line = 0, 1
    end_addr, end_line = after[0] if after else (None, len(lines) + 1)
    lo = max(1, start_line - ctx)
    hi = min(len(lines), end_line - 1 + ctx)
    return start_addr, end_addr, start_line, end_line, lo, hi


def report_frame(out, bpd_dir, prog, ip, code, names, ctx):
    path = bpd_path(bpd_dir, prog)
    out.append("")
    out.append("=" * 74)
    out.append("FRAME  %s   IP = $%05X" % (prog, ip))
    if code is not None:
        d = decode_code(code, names)
        out.append("  faulting instruction: %s" % d)
    if path is None:
        out.append("  !! no .bpd found for this program in %s" % bpd_dir)
        return False
    lines = read_lines(path)
    loc = locate(lines, ip, ctx)
    if loc is None:
        out.append("  !! no labels in %s -- cannot bracket the IP" % os.path.basename(path))
        return False
    start_addr, end_addr, start_line, end_line, lo, hi = loc
    span = ("$%05X" % (end_addr - 1)) if end_addr is not None else "end"
    out.append("  file: %s" % os.path.basename(path))
    out.append("  bracketed by labels $%05X .. %s  (lines %d..%d)"
               % (start_addr, span, start_line, max(start_line, end_line - 1)))
    out.append("  --- region ---")
    for i in range(lo, hi + 1):
        raw = lines[i - 1]
        mark = ">>" if start_line <= i < end_line else "  "
        m = RE_CALL.match(raw)
        tag = ""
        if m and m.group(1).startswith(("grp1_", "sys1_", "grp2_", "grp3_")):
            tag = "   <-- engine call"
        out.append("  %s L%-6d %s%s" % (mark, i, raw.strip(), tag))

    return True


def parse_trace(text, _unused=None):
    """Return (frames, code) with the INNERMOST frame FIRST.

    The `Thread [...] , Program [...]` line names the faulting program and the
    following `IP in program [...]` line gives its address; the parenthesised
    list is the call chain, outermost first.
    """
    frames = []
    code = None
    prog = None
    for line in text.splitlines():
        m = RE_TRACE_PROG.search(line)
        if m:
            prog = m.group("prog")
            continue
        m = RE_TRACE_IP.search(line)
        if m:
            code = int(m.group("code"), 16)
            if prog:
                frames.append((prog, int(m.group("ip"), 16)))
            continue
        m = RE_TRACE_FRAME.search(line)
        if m:
            frames.append((m.group("prog"), int(m.group("ip"), 16)))
    return frames, code


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--bpd-dir", required=True)
    ap.add_argument("--trace", help="file containing the engine crash trace")
    ap.add_argument("--frame", action="append", default=[],
                    help="prog._bp:0xIP (repeatable)")
    ap.add_argument("--code", help="faulting instruction, e.g. 0x9010")
    ap.add_argument("--bpop", help="path to the toolkit's bpop.py (auto-discovered if omitted)")
    ap.add_argument("--context", type=int, default=2, help="extra lines around the region")
    ap.add_argument("--out")
    args = ap.parse_args(argv)

    if not os.path.isdir(args.bpd_dir):
        print("error: --bpd-dir not a directory: %s" % args.bpd_dir)
        return 2
    if not args.trace and not args.frame:
        print("error: give --trace or at least one --frame")
        return 2

    bpop = args.bpop or find_bpop(args.bpd_dir)
    names = load_opcode_names(bpop)

    out = []
    out.append("=== crash trace -> source ===")
    out.append("bpd dir: %s" % args.bpd_dir)
    out.append("opcode table: %s" % (bpop or "<not found; instruction decode limited>"))

    code = to_int_maybe(args.code)
    if args.code and code is None:
        ap.error("invalid instruction code")
    frames = []

    if args.trace:
        if not os.path.isfile(args.trace):
            print("error: --trace not a file: %s" % args.trace)
            return 2
        with open(args.trace, "r", encoding="utf-8", errors="replace") as fh:
            trace_frames, trace_code = parse_trace(fh.read(), True)
        if code is None:
            code = trace_code
        frames.extend(trace_frames)

    for spec in args.frame:
        if ":" not in spec:
            print("error: --frame must be prog:ip, got %r" % spec)
            return 2
        prog, ip = spec.rsplit(":", 1)
        address = to_int_maybe(ip)
        if address is None or address < 0:
            ap.error("invalid IP: %s" % ip)
        frames.append((prog, address))

    if not frames:
        out.append("")
        ap.error("no frames parsed")

    ok = True
    for idx, (prog, ip) in enumerate(frames):
        # the trace's IP line is the innermost frame; only the first frame gets
        # the decoded instruction
        ok &= report_frame(out, args.bpd_dir, prog, ip, code if idx == 0 else None,
                     names, args.context)

    out.append("")
    out.append("These are label intervals, not an exact instruction mapping.")
    out.append("Verify IP base, profile and instruction boundaries in the matching BP.")

    text = "\n".join(out) + "\n"
    if args.out:
        with open(args.out, "w", encoding="utf-8") as fh:
            fh.write(text)
        print("wrote %d lines to %s" % (len(out), args.out))
    else:
        sys.stdout.write(text)
    return 0 if ok else 1


def to_int_maybe(tok):
    if tok is None:
        return None
    tok = tok.strip()
    try:
        return int(tok)
    except ValueError:
        try:
            return int(tok, 16)
        except ValueError:
            return None


if __name__ == "__main__":
    raise SystemExit(main())
