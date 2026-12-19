#!/usr/bin/env python3
"""Group and dump `store_rel_typed_imm(offset, type, value)` field writes.

Profile C (field-store encoding) builds UI records by writing named offsets in a
frame. This tool answers "what values does offset X take, and where?" so you can
verify an offset's meaning by behaviour.

Verification recipe (never guess an offset's meaning):
  1. Pick a screen whose layout you already know from the port.
  2. The axis that steps monotonically across a spaced/stacked run is y (or x for
     a horizontal row); the constant one is the other axis.
  3. Confirm on a second, unrelated screen in the same file.

Known verified offsets (LOVEPICAL-POPPY, settings/volume screens):
  0x368 = y      0x36c = x      0x354 = row/resource id
  0x370, 0x374 = written as 1,1 next to x/y -- UNVERIFIED (size or flags?)

ASCII-only stdout; --out writes UTF-8 (avoids the PowerShell 5.1 > redirect trap).

Examples
  python dump_record_fields.py --bpd-dir <bp_out> --summary
  python dump_record_fields.py --bpd-dir <bp_out> --fields 0x368,0x36c,0x354
  python dump_record_fields.py --bpd-dir <bp_out> --fields 0x368,0x36c --file cnfgwndsnd.bpd
"""

from __future__ import annotations

import argparse
import os
import re
import sys

RE_FIELD = re.compile(
    r"^\s*store_rel_typed_imm\s*\(\s*(0x[0-9a-fA-F]+|\d+)\s*,\s*(0x[0-9a-fA-F]+|\d+)\s*,"
    r"\s*(-?(?:0x[0-9a-fA-F]+|\d+))\s*\)\s*;?\s*$"
)
RE_LABEL = re.compile(r"^(L[0-9a-fA-F]+):")


def to_int(tok):
    tok = tok.strip()
    neg = tok.startswith("-")
    if neg:
        tok = tok[1:].strip()
    if not re.fullmatch(r"0[xX][0-9a-fA-F]+|\d+", tok):
        return None
    v = int(tok, 16) if tok.lower().startswith("0x") else int(tok)
    return -v if neg else v


def iter_files(bpd_dir, only=None):
    for name in sorted(os.listdir(bpd_dir)):
        if not name.endswith(".bpd"):
            continue
        if only and name != only:
            continue
        yield name, os.path.join(bpd_dir, name)


def collect(path):
    rows = []
    label = "?"
    with open(path, "r", encoding="utf-8", errors="replace") as fh:
        for lineno, line in enumerate(fh, 1):
            lm = RE_LABEL.match(line)
            if lm:
                label = lm.group(1)
            m = RE_FIELD.match(line)
            if m:
                rows.append((lineno, label, to_int(m.group(1)), to_int(m.group(2)), to_int(m.group(3))))
    return rows


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--bpd-dir", required=True)
    ap.add_argument("--fields", help="comma separated offsets to dump, e.g. 0x368,0x36c")
    ap.add_argument("--file", help="restrict to one .bpd file")
    ap.add_argument("--summary", action="store_true", help="offset usage histogram")
    ap.add_argument("--top", type=int, default=40, help="how many offsets in --summary")
    ap.add_argument("--out", help="write the report to this file as UTF-8")
    args = ap.parse_args(argv)

    if not os.path.isdir(args.bpd_dir):
        print("error: --bpd-dir not a directory: %s" % args.bpd_dir)
        return 2
    if not (args.fields or args.summary):
        print("error: pick --summary and/or --fields")
        return 2

    wanted = set()
    if args.fields:
        for tok in args.fields.split(","):
            v = to_int(tok)
            if v is None:
                print("error: bad offset %r" % tok)
                return 2
            wanted.add(v)

    out = []
    out.append("=== store_rel_typed_imm ===  dir=%s%s"
               % (args.bpd_dir, ("  file=" + args.file) if args.file else ""))

    hist = {}
    per_file_offsets = {}
    hits = []
    for name, path in iter_files(args.bpd_dir, args.file):
        rows = collect(path)
        if not rows:
            continue
        per_file_offsets[name] = {}
        for lineno, label, off, typ, val in rows:
            hist[off] = hist.get(off, 0) + 1
            per_file_offsets[name][off] = per_file_offsets[name].get(off, 0) + 1
            if off in wanted:
                hits.append((name, lineno, label, off, typ, val))

    if args.summary:
        out.append("")
        out.append("--- offset histogram (top %d) ---" % args.top)
        out.append("%-10s %-8s %s" % ("offset", "count", "files"))
        for off, cnt in sorted(hist.items(), key=lambda kv: -kv[1])[:args.top]:
            files = [f for f, o in per_file_offsets.items() if off in o]
            out.append("%-10s %-8d %s" % (hex(off), cnt, ", ".join(files[:4]) +
                                          ("..." if len(files) > 4 else "")))

    if args.fields:
        out.append("")
        out.append("--- requested offsets ---")
        for off in sorted(wanted):
            rows = [h for h in hits if h[3] == off]
            out.append("offset %s : %d write(s)" % (hex(off), len(rows)))
            by_file = {}
            for name, lineno, label, o, typ, val in rows:
                by_file.setdefault(name, []).append((lineno, label, typ, val))
            for name in sorted(by_file):
                vals = [v for _, _, _, v in by_file[name]]
                out.append("    %-24s n=%-4d values=%s" % (name, len(vals), vals[:24]))
            out.append("")

    text = "\n".join(out) + "\n"
    if args.out:
        with open(args.out, "w", encoding="utf-8") as fh:
            fh.write(text)
        print("wrote %d lines to %s" % (len(out), args.out))
    else:
        sys.stdout.write(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
