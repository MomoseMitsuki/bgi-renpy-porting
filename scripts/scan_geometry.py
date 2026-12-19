#!/usr/bin/env python3
"""BGI UI geometry scanner.

Modes (combinable):
  --census          count geometry-relevant opcodes and encodings -> route the profile
  --rects           dump all literal-push 4-tuples that precede a geometry call
  --vectors         dump groups of consecutive `pushx` value vectors + following call
  --match PATH      parse a Ren'Py screens.rpy and reconcile its hotspot/Crop rects
                    against the candidate rects, reporting max-component distance d

Output is ASCII-only on stdout; use --out to write a full UTF-8 report (avoids the
PowerShell 5.1 `>` redirect writing UTF-16, which mangles non-ASCII).

Examples
  python scan_geometry.py --bpd-dir ../../../JHA/bp/bp2_out --census
  python scan_geometry.py --bpd-dir <bp_out> --rects --windows 4 --out rects.txt
  python scan_geometry.py --bpd-dir <bp_out> --vectors --out vectors.txt
  python scan_geometry.py --bpd-dir <bp_out> --match <game>/screens.rpy --out verify.txt
"""

from __future__ import annotations

import argparse
import os
import re
import sys

# ---------------------------------------------------------------- patterns

RE_CALL = re.compile(
    r"^\s*(?:(?P<pfx>[A-Za-z_][\w\.\s\*]*?)\s*)?(?P<name>grp1_\w+|sys1_\w+|bpd_\w+|userscript_\d+)\s*\((?P<args>.*?)\)\s*;?\s*$"
)
RE_PUSH = re.compile(r"^\s*push_(word|byte)\s*\(\s*(0x[0-9a-fA-F]+|\d+)\s*\)\s*;?\s*$")
RE_PUSHX = re.compile(r"^\s*pushx\s*\(\s*(0x[0-9a-fA-F]+|\d+)\s*(?:,\s*\[([^\]]*)\])?\s*\)\s*;?\s*$")
RE_FIELD = re.compile(r"^\s*store_rel_typed_imm\s*\(\s*(0x[0-9a-fA-F]+|\d+)\s*,\s*(0x[0-9a-fA-F]+|\d+)\s*,\s*(-?(?:0x[0-9a-fA-F]+|\d+))\s*\)\s*;?\s*$")
RE_LABEL = re.compile(r"^(L[0-9a-fA-F]+):")

# geometry-relevant opcodes ------------------------------------------------
GEOMETRY_OPS = [
    "grp1_surface_create_and_blit",
    "grp1_surface_blit",
    "grp1_surface_rect_blit",
    "grp1_surface_scaled_blit_rect",
    "grp1_surface_composite",
    "grp1_surface_rect_composite",
    "grp1_sprite_create_basic",
    "grp1_sprite_create_layered",
    "grp1_sprite_create_scaled",
    "grp1_sprite_create_extended",
    "grp1_resource_rect_object_create",
    "grp1_resource_named_object_create",
    "grp1_resource_sprite_create_ext",
    "grp1_object_position_set",
    "grp1_object_size_set",
    "grp1_object_origin_set",
    "grp1_layer_anim_resource_rect_set",
    "grp1_current_layer_resource_set",
]

# opcodes whose last arguments are a geometric rect, for rect attribution
RECT_CALLS = (
    "grp1_surface_create_and_blit",
    "grp1_surface_rect_blit",
    "grp1_surface_scaled_blit_rect",
    "grp1_resource_rect_object_create",
)

# ---------------------------------------------------------------- helpers


def to_int(tok: str):
    tok = tok.strip()
    neg = tok.startswith("-")
    if neg:
        tok = tok[1:].strip()
    if not re.fullmatch(r"0[xX][0-9a-fA-F]+|\d+", tok):
        return None
    v = int(tok, 16) if tok.lower().startswith("0x") else int(tok)
    return -v if neg else v


def split_args(expr: str):
    depth, cur, out = 0, "", []
    for ch in expr:
        if ch == "(":
            depth += 1
        elif ch == ")":
            depth -= 1
        if ch == "," and depth == 0:
            out.append(cur.strip())
            cur = ""
        else:
            cur += ch
    if cur.strip():
        out.append(cur.strip())
    return out


def pushx_values(line):
    """(mode, values) for a `pushx(mode, [v...])` line, else None.

    Entries must all be integer literals; a vector with a computed element returns
    None so callers do not mistake it for a literal run.
    """
    m = RE_PUSHX.match(line)
    if not m:
        return None
    mode = to_int(m.group(1))
    if mode is None:
        return None
    vals = []
    if m.group(2) is not None:
        for tok in m.group(2).split(","):
            v = to_int(tok)
            if v is None:
                return None
            vals.append(v)
    return (mode, vals) if len(vals) == mode + 1 else None


def iter_files(bpd_dir: str, exts=(".bpd",)):
    for name in sorted(os.listdir(bpd_dir)):
        if name.endswith(exts):
            yield name, os.path.join(bpd_dir, name)


def read_lines(path: str):
    with open(path, "r", encoding="utf-8", errors="replace") as fh:
        return [l.rstrip("\n") for l in fh]


# ---------------------------------------------------------------- census


def do_census(bpd_dir: str, out):
    totals = {}
    per_file = {}
    for name, path in iter_files(bpd_dir):
        counts = {}
        for line in read_lines(path):
            if RE_PUSH.match(line):
                counts["push_literal"] = counts.get("push_literal", 0) + 1
            if RE_PUSHX.match(line):
                counts["pushx"] = counts.get("pushx", 0) + 1
            if RE_FIELD.match(line):
                counts["store_rel_typed_imm"] = counts.get("store_rel_typed_imm", 0) + 1
            m = RE_CALL.match(line)
            if m:
                nm = m.group("name")
                if nm in GEOMETRY_OPS:
                    counts[nm] = counts.get(nm, 0) + 1

        if counts:
            per_file[name] = counts
            for k, v in counts.items():
                totals[k] = totals.get(k, 0) + v

    out.append("=== CENSUS over %s ===" % bpd_dir)
    out.append("files scanned: %d" % sum(1 for _ in iter_files(bpd_dir)))
    if not any(totals.get(key) for key in GEOMETRY_OPS):
        out.append("WARNING: no named geometry calls. Check legacy grpN(0xNN) spellings, profile and BP input.")
    out.append("")
    out.append("%-40s %s" % ("counter", "total"))
    out.append("-" * 58)
    for key in ["push_literal", "pushx", "store_rel_typed_imm"] + GEOMETRY_OPS:
        if totals.get(key):
            out.append("%-40s %d" % (key, totals[key]))
    out.append("")

    # routing hint
    pl = totals.get("push_literal", 0)
    px = totals.get("pushx", 0)
    fs = totals.get("store_rel_typed_imm", 0)
    cab = totals.get("grp1_surface_create_and_blit", 0)
    hints = []
    if pl and px == 0 and fs == 0:
        hints.append("A: literal-push  (route: --rects --windows 4)")
    if px > max(50, pl // 4):
        hints.append("B: vector-push   (route: --vectors)")
    if fs > 200:
        hints.append("C: field-store   (route: dump_record_fields.py)")
    if cab > 50:
        hints.append("composition: imagemap-style cropping (whole-screen state sheets)")
    out.append("routing hints: %s" % ("; ".join(hints) if hints else "mixed / inconclusive"))
    out.append("")
    out.append("=== per file (top 20 by geometry calls) ===")
    def geom_total(c):
        return sum(v for k, v in c.items() if k.startswith("grp1_"))
    for name, c in sorted(per_file.items(), key=lambda kv: -geom_total(kv[1]))[:20]:
        out.append("  %-28s push=%-6d pushx=%-6d field=%-6d geom=%d"
                   % (name, c.get("push_literal", 0), c.get("pushx", 0),
                      c.get("store_rel_typed_imm", 0), geom_total(c)))


# ---------------------------------------------------------------- rects


def collect_rect_candidates(bpd_dir: str, window: int, gate: bool = True):
    """All length-`window` windows of consecutive literal values.

    A "literal value" is either a `push_word`/`push_byte` operand OR the elements
    of a `pushx(mode, [v...])` vector. Handling `pushx` matters: profile-B titles
    deliver the whole rect as one `pushx(5,[dst,src,x,y,w,h])`, so a scan that only
    reads `push_*` finds nothing at all for them.

    gate=True  : keep only runs immediately followed by a rect-taking call.
                 High precision; use for --rects reporting.
    gate=False : keep every window of every run of >= `window` literals.
                 Permissive; needed for --match, because a title may assemble a
                 rect in a local array and hand it over via `copystack`, so the
                 literal run is NOT directly followed by the call.
    """
    cands = []
    for name, path in iter_files(bpd_dir):
        lines = read_lines(path)
        label = "?"
        run, locations = [], []
        for i, line in enumerate(lines + [""]):
            lm = RE_LABEL.match(line)
            if lm:
                label = lm.group(1)
            vals = None
            pm = RE_PUSH.match(line)
            if pm:
                tok = pm.group(2)
                vals = [int(tok, 16) if tok.lower().startswith("0x") else int(tok)]
            else:
                pv = pushx_values(line)
                if pv:
                    vals = pv[1]
            if vals:
                locations.extend([i + 1] * len(vals))
                run.extend(vals)
                continue
            if run:
                nxt = line.strip()
                m = RE_CALL.match(nxt)
                call = m.group("name") if m else ""
                if len(run) >= window and (not gate or call in RECT_CALLS):
                    for off in range(0, len(run) - window + 1):
                        cands.append((name, locations[off], tuple(run[off:off + window]), call))
                run, locations = [], []
    return cands


def do_rects(bpd_dir: str, window: int, out, gate: bool = True):
    cands = collect_rect_candidates(bpd_dir, window, gate=gate)
    out.append("=== LITERAL RECT CANDIDATES (window=%d, gate=%s) ==="
               % (window, "call-followed" if gate else "permissive"))
    out.append("count: %d" % len(cands))
    out.append("NOTE: multiple windows per run are reported on purpose -- the leading")
    out.append("      window often contains the src surface id and is wrong.")
    if not gate:
        out.append("PERMISSIVE: includes literals not directly before a call (arrays")
        out.append("      handed over via copystack). Expect false positives.")
    out.append("")
    by_file = {}
    for name, lineno, vals, call in cands:
        by_file.setdefault(name, []).append((lineno, vals, call))
    for name in sorted(by_file):
        out.append("--- %s (%d)" % (name, len(by_file[name])))
        for lineno, vals, call in by_file[name]:
            out.append("    L%-6d (%4d, %4d, %4d, %4d)  -> %s"
                       % (lineno, vals[0], vals[1], vals[2], vals[3], call))


# ---------------------------------------------------------------- vectors


def do_vectors(bpd_dir: str, out, min_values: int = 4, pair_gap: int = 40):
    out.append("=== pushx VALUE VECTORS (min values = %d, pair gap <= %d lines) ==="
               % (min_values, pair_gap))
    out.append("pushx(mode, [v0..vn]) pushes mode+1 values (mode>=0).")
    out.append("Two qualifying vectors of EQUAL length close together are CANDIDATE axis pairs.")
    out.append("Confirm the axis by which one steps across items while the other stays flat --")
    out.append("do not assume the order.")
    out.append("")
    total = 0
    pair_count = 0
    for name, path in iter_files(bpd_dir):
        lines = read_lines(path)

        # flat, in file order: every qualifying vector with its trailing call
        flat = []
        cur = []
        for i, line in enumerate(lines + [""]):
            parsed = pushx_values(line)
            if parsed:
                mode, vals = parsed
                cur.append((i + 1, mode, vals))
                continue
            if cur:
                nxt = lines[i].strip() if i < len(lines) else ""
                cm = RE_CALL.match(nxt)
                call = cm.group("name") if cm else ""
                for ln, md, v in cur:
                    if len(v) >= min_values:
                        flat.append([ln, md, v, call, ""])
                cur = []
        if not flat:
            continue

        # pair detection across consecutive qualifying vectors in the same file
        for k in range(len(flat) - 1):
            a, b = flat[k], flat[k + 1]
            if len(a[2]) == len(b[2]) >= 2 and (b[0] - a[0]) <= pair_gap:
                a[4] = "<axis pair"
                b[4] = " axis pair>"
                pair_count += 1

        total += len(flat)
        out.append("--- %s (%d qualifying vectors)" % (name, len(flat)))
        last_call = None
        for ln, md, v, call, mark in flat:
            if call != last_call:
                out.append("    -> %s" % (call or "(no following call)"))
                last_call = call
            out.append("      L%-6d mode=%#x n=%-3d %s  %s" % (ln, md, len(v), v, mark))
    out.append("")
    out.append("total qualifying vectors: %d   candidate axis pairs: %d" % (total, pair_count))


# ---------------------------------------------------------------- match

RE_HOTSPOT = re.compile(r"^\s*hotspot\s*\(\s*(-?\d+)\s*,\s*(-?\d+)\s*,\s*(-?\d+)\s*,\s*(-?\d+)\s*\)")
RE_CROP = re.compile(r"Crop\(\(\s*(\d+)\s*,\s*(\d+)\s*,\s*(\d+)\s*,\s*(\d+)\s*\)")
RE_CONTEXT = re.compile(r'^\s*(?:idle|hover|selected_idle)\s+"([^"]+)"')


def collect_renpy(rpy: str):
    ctx = "<top>"
    hotspots, crops = [], []
    for lineno, line in enumerate(read_lines(rpy), 1):
        m = RE_CONTEXT.match(line)
        if m:
            ctx = os.path.basename(m.group(1)).replace(".png", "")
        m = RE_HOTSPOT.match(line)
        if m:
            hotspots.append((lineno, ctx, tuple(int(g) for g in m.groups())))
        for cm in RE_CROP.finditer(line):
            crops.append((lineno, ctx, tuple(int(g) for g in cm.groups())))
    return hotspots, crops


def do_match(bpd_dir: str, rpy: str, out):
    # permissive candidate set: a title may build a rect in a local array and pass
    # it via copystack, so the literals are not adjacent to the call.
    cands = collect_rect_candidates(bpd_dir, 4, gate=False)
    hotspots, crops = collect_renpy(rpy)
    out.append("=== MATCH: %s  vs  %s ===" % (rpy, bpd_dir))
    out.append("candidates: %d   hotspots: %d   crops: %d" % (len(cands), len(hotspots), len(crops)))
    out.append("")
    out.append("d = max(|dx|,|dy|,|dw|,|dh|) to the nearest candidate.")
    out.append("  d = 0      -> exact numeric match only. Check identity, coordinates and input.")
    out.append("  d = 1..3   -> hand-traced signature, OR genuinely unsourced: justify")
    out.append("  d = 4..20  -> probably matched a different widget: widen the scan")
    out.append("  d > 20     -> no close literal. Inspect formulas, vectors and transforms.")
    out.append("")

    def nearest(rect):
        best = None
        for name, lineno, vals, call in cands:
            d = max(abs(vals[i] - rect[i]) for i in range(4))
            if best is None or d < best[0]:
                best = (d, name, lineno, vals, call)
        return best

    def report(tag, rows):
        out.append("--- %s ---" % tag)
        for lineno, ctx, rect in rows:
            b = nearest(rect)
            if b is None:
                out.append("  L%-5d [%-18s] %s  <no candidates>" % (lineno, ctx, rect))
                continue
            d, name, cl, vals, call = b
            flag = "OK " if d == 0 else ("~  " if d <= 3 else ("?? " if d <= 20 else "NEW"))
            out.append("  L%-5d [%-18s] %s %-22s %-22s d=%-3d %s:L%d"
                       % (lineno, ctx, flag, rect, vals, d,
                          name[:-4] if name.endswith(".bpd") else name, cl))

    report("HOTSPOTS", hotspots)
    out.append("")
    report("CROP RECTS", crops)

    ok = sum(1 for _, _, r in hotspots if (nearest(r) or (99,))[0] == 0)
    out.append("")
    out.append("summary: hotspots with d=0: %d / %d" % (ok, len(hotspots)))


# ---------------------------------------------------------------- main


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--bpd-dir", required=True, help="directory containing .bpd bytecode text")
    ap.add_argument("--census", action="store_true")
    ap.add_argument("--rects", action="store_true")
    ap.add_argument("--all-windows", action="store_true",
                    help="for --rects: permissive candidate set (any literal run window)")
    ap.add_argument("--vectors", action="store_true")
    ap.add_argument("--match", metavar="SCREENS_RPY")
    ap.add_argument("--windows", type=int, default=4, help="window size for --rects (default 4)")
    ap.add_argument("--min-values", type=int, default=4,
                    help="for --vectors: only show vectors with at least N values (default 4)")
    ap.add_argument("--out", help="write the full report to this file as UTF-8")
    args = ap.parse_args(argv)

    if not os.path.isdir(args.bpd_dir):
        print("error: --bpd-dir not a directory: %s" % args.bpd_dir)
        return 2
    if args.windows <= 0 or args.min_values <= 0:
        ap.error("window and vector sizes must be positive")
    if args.match and not os.path.isfile(args.match):
        ap.error("--match needs an existing .rpy")
    if not any(iter_files(args.bpd_dir)):
        ap.error("no .bpd files directly inside the directory")
    if not any((args.census, args.rects, args.vectors, args.match)):
        print("error: pick at least one mode (--census/--rects/--vectors/--match)")
        return 2

    out = []
    if args.census:
        do_census(args.bpd_dir, out)
    if args.rects:
        do_rects(args.bpd_dir, args.windows, out, gate=not args.all_windows)
    if args.vectors:
        do_vectors(args.bpd_dir, out, args.min_values)
    if args.match:
        if not any(collect_renpy(args.match)):
            ap.error("no literal hotspot or Crop rectangles in the given .rpy")
        do_match(args.bpd_dir, args.match, out)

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
