#!/usr/bin/env python3
"""Validate coordinate tables in a Ren'Py screens.rpy.

Two modes:
  default        discover `define NAME = [ (x, y[, "label"]), ... ]` tables and list them
  --spec FILE    validate each table against a JSON spec: formula match + no overlap

Spec format (JSON):
{
  "tables": [
    {"name": "episode_rects", "cell": [520, 56], "cols": 2, "count": 16,
     "x0": 80, "xstep": 600, "y0": 114, "ystep": 68}
  ]
}

`x0/xstep/cols` and `y0/ystep` are the formulas recovered from the bytecode:
  expected x = x0 + xstep * (i % cols)
  expected y = y0 + ystep * (i // cols)

Overlap check uses `cell`. Rows must not intersect -- this is what catches a table
"fixed" by nudging rows individually while leaving a stale cell size.

ASCII-only stdout; --out writes UTF-8.

Examples
  python verify_tables.py --rpy ../../../JHA/JHA_Renpy/game/screens.rpy
  python verify_tables.py --rpy <screens.rpy> --spec ../assets/jha-tables.json
"""

from __future__ import annotations

import argparse
import ast
import json
import os
import re
import sys

def find_table(text, name):
    """Parse the entire literal, including every row. Never validate a subset."""
    m = re.search(r"^define\s+%s\s*=\s*(\[.*?^\s*\])" % re.escape(name), text, re.S | re.M)
    if not m:
        return None
    try:
        rows = ast.literal_eval(m.group(1))
    except (SyntaxError, ValueError):
        return None
    if not rows or not all(isinstance(r, (tuple, list)) and len(r) in (2, 3)
                           and type(r[0]) is int and type(r[1]) is int
                           and (len(r) == 2 or isinstance(r[2], str)) for r in rows):
        return None
    return rows, "triple" if len(rows[0]) == 3 else "pair"


def discover(text):
    names = re.findall(r"^define (\w+) = \[", text, re.M)
    out = []
    for n in names:
        got = find_table(text, n)
        if got:
            rows, kind = got
            if len(rows) >= 2:
                out.append((n, rows, kind))
    return out


def check(name, rows, spec, report):
    cell = spec.get("cell") or [0, 0]
    cw, ch = int(cell[0]), int(cell[1])
    cols = int(spec.get("cols", 2))
    x0, xs = int(spec["x0"]), int(spec["xstep"])
    y0, ys = int(spec["y0"]), int(spec["ystep"])

    if not rows or cols <= 0 or cw <= 0 or ch <= 0 or len(rows) != spec.get("count", len(rows)):
        report.append("%s FAIL: n=%d expected=%s cols=%d cell=%s" %
                      (name, len(rows), spec.get("count", "nonempty"), cols, cell))
        return False
    mism = []
    for i, row in enumerate(rows):
        ex = x0 + xs * (i % cols)
        ey = y0 + ys * (i // cols)
        if row[0] != ex or row[1] != ey:
            mism.append((i, row[0], row[1], ex, ey))

    overlaps = []
    if cw and ch:
        for a in range(len(rows)):
            for b in range(a + 1, len(rows)):
                ax, ay = rows[a][0], rows[a][1]
                bx, by = rows[b][0], rows[b][1]
                if ax < bx + cw and bx < ax + cw and ay < by + ch and by < ay + ch:
                    overlaps.append((a, b, (ax, ay), (bx, by)))

    ok = not mism and not overlaps
    report.append("%-22s n=%-4d formula=%s overlaps=%d  %s"
                  % (name, len(rows), "OK" if not mism else "MISMATCH",
                     len(overlaps), "PASS" if ok else "FAIL"))
    for i, gx, gy, ex, ey in mism:
        report.append("    row[%d] = (%d,%d) expected (%d,%d)" % (i, gx, gy, ex, ey))
    for a, b, ra, rb in overlaps:
        report.append("    overlap row[%d]%s vs row[%d]%s (cell %dx%d)"
                      % (a, ra, b, rb, cw, ch))
    return ok


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--rpy", required=True)
    ap.add_argument("--spec", help="JSON spec of expected formulas")
    ap.add_argument("--out")
    args = ap.parse_args(argv)

    if not os.path.isfile(args.rpy):
        print("error: --rpy not a file: %s" % args.rpy)
        return 2
    with open(args.rpy, "r", encoding="utf-8", errors="replace") as fh:
        text = fh.read()

    report = ["=== coordinate tables in %s ===" % args.rpy, ""]

    if not args.spec:
        found = discover(text)
        report.append("discovered %d table(s):" % len(found))
        for name, rows, kind in found:
            report.append("  %-22s n=%-4d %s" % (name, len(rows), kind))
            report.append("      first=%s  last=%s" % (rows[0], rows[-1]))
        report.append("")
        report.append("Pass --spec to validate formulas and overlap.")
    else:
        with open(args.spec, "r", encoding="utf-8") as fh:
            spec = json.load(fh)
        if not isinstance(spec, dict) or not isinstance(spec.get("tables"), list) or not spec["tables"]:
            ap.error("--spec must contain a nonempty tables array")
        all_ok = True
        for entry in spec["tables"]:
            name = entry["name"]
            got = find_table(text, name)
            if not got:
                report.append("%-22s FAIL: missing, empty or unsupported table" % name)
                all_ok = False
                continue
            rows, _ = got
            all_ok &= check(name, rows, entry, report)
        report.append("")
        report.append("OVERALL: %s" % ("PASS" if all_ok else "FAIL"))

    text_out = "\n".join(report) + "\n"
    if args.out:
        with open(args.out, "w", encoding="utf-8") as fh:
            fh.write(text_out)
        print("wrote %d lines to %s" % (len(report), args.out))
    else:
        sys.stdout.write(text_out)
    return 0 if (not args.spec or all_ok) else 1


if __name__ == "__main__":
    raise SystemExit(main())
