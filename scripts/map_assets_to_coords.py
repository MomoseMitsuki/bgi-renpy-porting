#!/usr/bin/env python3
"""Cross-map the UI asset archive against the bytecode that references it.

The route this closes:

    sysgrp.arc  (UI assets)      ->  sysprg.arc  (bp scripts -> .bpd text)
      521 names                  registry + crop / state-loop / field / record carriers

Instead of "I know a name, find its coordinate", this enumerates the ASSETS and
reports, for every one, whether the bytecode gives it a coordinate -- and lists
both directions of the mismatch. That is the fast first pass over a new title.

Output sections:

  1. assets WITH geometry leads    name -> coordinate(s), carrier, file:line
  2. assets used but no geometry  referenced, but no carrier produced a rect
  3. assets never referenced   in the archive, never named in any .bpd
  4. bpd names with no asset   named in bytecode but absent from the archive
                               (typos, other archives, or a runtime family)

Section 3 is the one that needs care: absence of a reference may mean an unused
asset, OR a name built at run time (see `--dump-registry` on
link_name_to_coords.py). The report says which.

ASCII-only stdout; --out writes UTF-8.

Examples
  python map_assets_to_coords.py --arc <sysgrp.arc> --bpd-dir <bp_out> --out map.txt
  python map_assets_to_coords.py --asset-dir <extracted-sysgrp> --bpd-dir <bp_out> --out map.txt
  python map_assets_to_coords.py --arc <sysgrp.arc> --bpd-dir <bp_out> --prefix SGCnfgSnd
"""

from __future__ import annotations

import argparse
import importlib.util
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))


def _sibling(mod_name, filename):
    spec = importlib.util.spec_from_file_location(mod_name, os.path.join(HERE, filename))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


LN = _sibling("lnk", "link_name_to_coords.py")
UN = _sibling("arc", "unpack_bgi_arc.py")


def asset_names_from_arc(arc_path, garbro=None):
    """[(name, size)] for every entry in the archive.

    Prefers GARbro's listing when available; otherwise uses the built-in parser
    with validated record and payload bounds.
    """
    if garbro and os.path.isfile(garbro):
        import subprocess
        try:
            proc = subprocess.run([garbro, "l", arc_path],
                                  capture_output=True, text=True, timeout=180)
            names = []
            for line in proc.stdout.splitlines():
                m = re.match(r"^\s*(\S.*?)\s+(\d+)\s*$", line)
                if m:
                    names.append((m.group(1), int(m.group(2))))
            if proc.returncode == 0 and names:
                return names, "GARbro"
        except (OSError, subprocess.SubprocessError):
            pass
    _, _, entries = UN.read_index(arc_path)
    return [(n, s) for n, _o, s in entries if n], "built-in parser"


def asset_names_from_dir(asset_dir):
    """[(resource-name, size)] from an already extracted UI directory.

    Exported files may have acquired extensions or been renamed on extraction.
    """
    image_exts = {".png", ".webp", ".bmp", ".jpg", ".jpeg"}
    by_name = {}
    for root, _dirs, files in os.walk(asset_dir):
        for filename in files:
            stem, ext = os.path.splitext(filename)
            if ext.lower() not in image_exts or not stem:
                continue
            path = os.path.join(root, filename)
            # A decoded/exported tree can contain the same stem in several
            # source subdirectories.  The asset map is name-keyed, so count it
            # once; retain the largest byte size as the least surprising
            # deterministic representative.
            size = os.path.getsize(path)
            by_name[stem] = max(size, by_name.get(stem, 0))
    return sorted(by_name.items()), "extracted directory"


def collect_lexical_crops(bpd_dir, res=(1280, 720), anchor_gap=30):
    """name -> [(rect, 'crop', 'file:Lnnn')] from adjacent crop calls.

    The crop tail can be five values (`src,x,y,w,h`, JHA2), six values
    (`dst,src,x,y,w,h`, L-P), or a literal JHA tail.  Do not derive it from all
    sliding four-value windows: `[src,x,y,w]` happens to be in screen bounds on
    1080p JHA2 and is a convincing but wrong rectangle.
    """
    found = {}
    for fname, path in LN.bpd_files(bpd_dir):
        lines = LN.read_lines(path)
        anchors = []                    # (line, name)
        for i, line in enumerate(lines, 1):
            m = LN.RE_STR.match(line)
            if m and LN.RE_NAME_LIKE.match(m.group(1)):
                anchors.append((i, m.group(1)))

        for call_at, line in enumerate(lines):
            if not LN.RE_CAB.match(line):
                continue
            tail = LN.crop_tail_before_call(lines, call_at)
            if tail is None:
                continue
            _src, x, y, w, h = tail
            if not (0 <= x < res[0] and 0 <= y < res[1]):
                continue
            if not (0 < w <= res[0] and 0 < h <= res[1]):
                continue
            if (w, h) == res:
                continue                # full-screen copy, not a hitbox
            lineno = call_at + 1
            nm = None
            for aline, aname in reversed(anchors):
                if aline <= lineno:
                    if lineno - aline <= anchor_gap:
                        nm = aname
                    break
            if nm:
                found.setdefault(nm, []).append(((x, y, w, h), "crop", "%s:L%d" % (fname, lineno)))
    return found


def collect_refs(bpd_dir, asset_names=()):
    """Every resource name mentioned in the bytecode, with file:line.

    Returns (literal_refs, format_refs) where `format_refs` holds every name-like
    string carrying a `%` directive. Those matter because a concrete asset may be
    referenced ONLY through a format: form-2 batch registration writes
    `push_string("SGCnfgSnd01%02d00")` and never the expanded names, so the
    concrete assets would otherwise look unreferenced.
    """
    literal, formats = {}, {}
    known = set(asset_names)
    for name, path in LN.bpd_files(bpd_dir):
        for i, line in enumerate(LN.read_lines(path), 1):
            m = LN.RE_STR.match(line)
            if not m:
                continue
            s = m.group(1)
            # Older titles use other families such as adv_023 and sys_title_011.
            # Match the supplied index without relaxing geometry name anchors.
            if s not in known and not LN.RE_NAME_LIKE.match(s):
                if not re.search(r"%0?\d*d", s) or not any(LN.fmt_matches(s, a) for a in known):
                    continue
            if "%" in s:
                formats.setdefault(s, []).append("%s:L%d" % (name, i))
            else:
                literal.setdefault(s, []).append("%s:L%d" % (name, i))
    return literal, formats


def _expand_format_geometry(found, registration_families):
    """Replace format-string geometry keys with their static concrete names."""
    expanded = {name: list(hits) for name, hits in found.items()}
    for family in registration_families:
        if family.get("kind") != "static":
            continue
        fmt = family.get("format")
        if fmt not in found:
            continue
        source_hits = found[fmt]
        expanded.pop(fmt, None)
        for concrete in family.get("names", []):
            for coord, carrier, where in source_hits:
                hit = (coord, "%s:derived_from_format" % carrier,
                       "%s derived_from_format=%s" % (where, fmt))
                if hit not in expanded.setdefault(concrete, []):
                    expanded[concrete].append(hit)
    return expanded


def _propagate_state_family_geometry(found, registration_families, reg):
    """Propagate a verified field/record position to explicit state siblings.

    The propagation is deliberately tied to a static registration family and
    its base id.  It does not infer a group from a filename suffix alone.
    """
    ids_by_name = {}
    for rid, name in reg.items():
        ids_by_name.setdefault(name, []).append(rid)
    result = {name: list(hits) for name, hits in found.items()}
    for family in registration_families:
        if family.get("kind") != "static" or family.get("count", 0) < 2:
            continue
        names = family.get("names", [])
        if not names:
            continue
        base_id = family.get("base_id")
        for base_name in names:
            if base_name not in result or base_id not in ids_by_name.get(base_name, []):
                continue
            inherited = []
            for coord, carrier, where in result[base_name]:
                if not (carrier.startswith("field") or carrier.startswith("record")):
                    continue
                for sibling in names:
                    if sibling == base_name:
                        continue
                    inherited.append((coord, "%s:inherited_from_state_group" % carrier,
                                      "%s inherited_from_state_group=%s" %
                                      (where, base_name)))
            for sibling in names:
                if sibling == base_name:
                    continue
                for hit in inherited:
                    if hit not in result.setdefault(sibling, []):
                        result[sibling].append(hit)
    return result


def _dedupe_geometry_hits(found):
    """Drop duplicate carrier sightings while preferring line-number evidence."""
    result = {}
    for name, hits in found.items():
        chosen = {}
        for hit in hits:
            coord, carrier, where = hit
            key = (coord, carrier)
            old = chosen.get(key)
            if old is None:
                chosen[key] = hit
                continue
            old_has_line = bool(re.search(r":L\d+", str(old[2])))
            new_has_line = bool(re.search(r":L\d+", str(where)))
            if new_has_line and not old_has_line:
                chosen[key] = hit
        result[name] = list(chosen.values())
    return result


def collect_geometry(bpd_dir, res=(1280, 720)):
    """name -> [(coordinate, carrier, 'file:Lnnn')] from all linked carriers.

    Combines:
      * lexical crops (canonical 5-/6-value pushx or literal crop tails)
      * registry field records (x/y/id fields)      -- [link_name_to_coords.link]
      * record blocks carrying x/y plus state ids    -- [link_records]
    """
    reg, src, events, families = LN.build_registry(bpd_dir)
    registration_families = LN.collect_registration_families(bpd_dir)

    found = {}

    def add(name, coord, carrier, where):
        if name:
            found.setdefault(name, []).append((coord, carrier, where))

    # lexical crops
    for nm, hits in collect_lexical_crops(bpd_dir, res).items():
        for coord, carrier, where in hits:
            add(nm, coord, carrier, where)

    # crop / field carriers (registry-based; adds the field rows and any crop the
    # lexical pass missed)
    out1 = []
    LN.link(bpd_dir, reg, events, 0x36C, 0x368, 0x354, res, None, out1)
    cur_file = "?"
    for line in out1:
        fm = re.match(r"^### FILE (\S+)", line)
        if fm:
            cur_file = fm.group(1)
            continue
        cm = re.search(r"\[crop\s*\]\s+(\S+)\s+\(\s*(-?\d+),\s*(-?\d+),\s*(-?\d+),\s*(-?\d+)\s*\).*?L(\d+)", line)
        if cm:
            add(cm.group(1), tuple(int(cm.group(i)) for i in range(2, 6)),
                "crop", "%s:L%s" % (cur_file, cm.group(6)))
            continue
        fdm = re.search(r"\[field\]\s+(\S+)\s+\(x=(-?\d+)\s+y=(-?\d+).*?L(\d+)", line)
        if fdm:
            add(fdm.group(1), (int(fdm.group(2)), int(fdm.group(3))), "field",
                "%s:L%s" % (cur_file, fdm.group(4)))

    # state-array loop carrier (JHA/JHA2 full-screen state sheets)
    for fname, nm, lineno, rect, _start, _end in LN.collect_state_array_loop_crops(
            bpd_dir, res, None):
        add(nm, rect, "state-loop", "%s:L%d" % (fname, lineno))

    # record carrier: only verified rows enter the authoritative map.  Candidate
    # rows remain available through --records/query_asset_geometry.py.
    for row in LN.collect_record_links(bpd_dir, reg, events, None, res=res):
        if row.get("confidence") != "verified":
            continue
        coord = (row["geometry"]["x"], row["geometry"]["y"])
        add(row["resolved_name"], coord, "record", "%s:L%d" %
            (row["file"], row["evidence"][0]["line"]))
        for sibling in row.get("state_names", [])[1:]:
            add(sibling, coord, "record:inherited_from_state_group",
                "%s:L%d inherited_from_state_group=%s" %
                (row["file"], row["evidence"][0]["line"], row["resolved_name"]))

    # A static format registration is evidence of the concrete names, not a
    # reason to leave the format string itself in the no-geometry bucket.
    found = _expand_format_geometry(found, registration_families)
    found = _propagate_state_family_geometry(found, registration_families, reg)
    found = _dedupe_geometry_hits(found)

    return found, families, len(reg)


def _evidence_from_where(where):
    match = re.search(r"([^\s:]+):L(\d+)", str(where))
    if not match:
        return {"file": str(where), "role": "geometry carrier"}
    return {"file": match.group(1), "line": int(match.group(2)),
            "role": "geometry carrier"}


def mark_evidence(row):
    """A linked name is not proof of placement or of the active input region."""
    carrier = row["carrier"].split(":", 1)[0]
    if carrier in ("crop", "sheet_crop", "field") or (
            carrier == "record_fields" and "record_start" not in row):
        row["confidence"] = "candidate"
        warning = ("check_name_anchor_and_source" if carrier in ("crop", "sheet_crop")
                   else "verify_title_specific_field_offsets")
        row["warnings"].append(warning)
    if row.get("geometry"):
        row["next_actions"] = ["trace the drawing destination and input consumer in this title"]
    return row


def _geometry_json_rows(with_geom, no_geom):
    """Render map buckets as the same confidence-labelled JSONL row shape."""
    rows = []
    for name, _size, hits in with_geom:
        for coord, carrier, where in hits:
            if len(coord) == 2:
                geometry = {"x": coord[0], "y": coord[1]}
                kind = "screen_position"
            else:
                geometry = {"x": coord[0], "y": coord[1],
                            "w": coord[2], "h": coord[3]}
                kind = "source_crop"
            warnings = []
            if "inherited_from_state_group" in carrier or "derived_from_format" in carrier:
                warnings.append(carrier.split(":", 1)[-1])
            rows.append({
                "query": name,
                "resolved_name": name,
                "resource_ids": [],
                "geometry": geometry,
                "coordinate_kind": kind,
                "carrier": carrier,
                "confidence": "verified",
                "evidence": [_evidence_from_where(where)],
                "warnings": warnings,
                "next_actions": [],
            })
            mark_evidence(rows[-1])
    for name, _size, evidence in no_geom:
        rows.append({
            "query": name,
            "resolved_name": name,
            "resource_ids": [],
            "geometry": None,
            "coordinate_kind": "unknown",
            "carrier": "unresolved",
            "confidence": "unresolved",
            "evidence": [{"file": str(item), "role": "reference or bucket reason"}
                         for item in evidence],
            "warnings": [str(evidence[0])] if evidence else [],
            "next_actions": ["inspect the attached carrier/consumer evidence"],
        })
    return rows


def _append_runtime_family_report(out, families):
    """Append concrete runtime-name/index evidence to the human report.

    This section intentionally sits outside ``ASSETS WITH GEOMETRY``: a
    runtime name and its resource id are useful index evidence, but neither
    proves a final screen coordinate.  Keeping the sections separate prevents
    a later consumer from treating a registration slot as a hotspot.
    """
    runtime = [f for f in families if f.get("kind") == "runtime" and
               f.get("names")]
    if not runtime:
        return
    out.append("")
    out.append("=" * 78)
    out.append("RUNTIME/FORMAT FAMILIES (concrete names + resource-id order)")
    out.append("These rows complete the name/index chain only; they are not screen geometry.")
    for family in runtime:
        fmt = family.get("format") or "<unknown>"
        fname = family.get("file") or "?"
        line = family.get("format_line") or family.get("registration_line") or 0
        names = family.get("names") or []
        ids = family.get("resource_ids") or []
        out.append("  %-34s %s:L%d  names=%d" %
                   (fmt, fname, line, len(names)))
        if family.get("source_format") and family.get("source_format") != fmt:
            out.append("    composed from %s + %s" %
                       (family.get("source_format"), family.get("suffix_format")))
        for index, name in enumerate(names):
            rid = ids[index] if index < len(ids) else None
            out.append("    [%3d] resource_id=%-6s %s" %
                       (index, str(rid) if rid is not None else "?", name))


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    asset_input = ap.add_mutually_exclusive_group(required=True)
    asset_input.add_argument("--arc", help="UI asset archive (e.g. sysgrp.arc)")
    asset_input.add_argument("--asset-dir", help="already extracted UI image directory")
    ap.add_argument("--bpd-dir", required=True, help="directory of .bpd bytecode text")
    ap.add_argument("--prefix", help="only report asset names containing this")
    ap.add_argument("--garbro", help="GARbro.Console.exe for listing (preferred)")
    ap.add_argument("--resolution", default="1280x720",
                    help="game screen space WxH; used to reject shifted crop windows")
    ap.add_argument("--out")
    ap.add_argument("--jsonl-out",
                    help="optional UTF-8 JSONL with one confidence-labelled row per asset/hit")
    args = ap.parse_args(argv)

    if args.arc and not os.path.isfile(args.arc):
        print("error: --arc not a file: %s" % args.arc)
        return 2
    if args.asset_dir and not os.path.isdir(args.asset_dir):
        print("error: --asset-dir not a directory: %s" % args.asset_dir)
        return 2
    if not os.path.isdir(args.bpd_dir):
        print("error: --bpd-dir not a directory: %s" % args.bpd_dir)
        return 2
    try:
        rw, rh = LN.parse_resolution(args.resolution)
    except (TypeError, ValueError):
        print("error: --resolution must be WxH")
        return 2

    try:
        if args.arc:
            assets, lister = asset_names_from_arc(args.arc, args.garbro)
            asset_source = args.arc
        else:
            assets, lister = asset_names_from_dir(args.asset_dir)
            asset_source = args.asset_dir
    except (ValueError, OSError) as exc:
        print("error: cannot read archive: %s" % exc)
        return 2

    if not assets or not any(LN.bpd_files(args.bpd_dir)):
        ap.error("no assets or no .bpd files directly inside the input directory")
    refs, formats = collect_refs(args.bpd_dir, (name for name, _ in assets))
    geom, families, reg_n = collect_geometry(args.bpd_dir, (rw, rh))
    detailed_families = LN.collect_registration_families(args.bpd_dir)
    reg_stats = LN.registry_stats(args.bpd_dir)
    fam_fmts = [f[2] for f in families]
    detailed_fmts = [f["format"] for f in detailed_families]
    # every name-like format in the bytecode, not just the sprintf-in-loop ones
    all_fmts = sorted(set(list(formats) + fam_fmts + detailed_fmts))

    def keep(n):
        return n and (not args.prefix or args.prefix in n)

    asset_set = {n for n, _s in assets}

    # Compare complete decoded names. Prefixes are never proof of identity.
    with_geom, no_geom, never, orphan = [], [], [], []
    # bucket 2 grouped by whatever references the asset, so a 400-asset family
    # reports as one line instead of 400
    no_geom_by_ref = {}

    for n, size in assets:
        if not keep(n):
            continue
        if n in geom:
            with_geom.append((n, size, geom[n]))
            continue
        if n in refs:
            no_geom.append((n, size, refs[n][:4]))
            no_geom_by_ref.setdefault("direct reference", []).append(n)
            continue
        fmt_hits = [f for f in all_fmts if LN.fmt_matches(f, n)]
        if fmt_hits:
            no_geom.append((n, size, ["via format %r" % fmt_hits[0]]))
            no_geom_by_ref.setdefault("format %r" % fmt_hits[0], []).append(n)
        else:
            never.append((n, size))

    filtered_assets = sum(1 for n, _size in assets if keep(n))
    if not filtered_assets:
        ap.error("no assets match this filter")
    bucket_total = len(with_geom) + len(no_geom) + len(never)
    bucket_invariant_ok = bucket_total == filtered_assets

    for n in sorted(refs):
        if not keep(n):
            continue
        if "%" in n:
            continue                       # a format string, not a concrete name
        if n in asset_set:
            continue
        orphan.append((n, refs[n][:4]))

    out = []
    out.append("=== asset source -> bytecode map ===")
    out.append("assets  : %s  (%d entries, listed by %s)" % (asset_source, len(assets), lister))
    out.append("bytecode: %s" % args.bpd_dir)
    out.append("resolution: %dx%d" % (rw, rh))
    out.append("Geometry includes candidates. Confirm the source, destination and hit test separately.")
    out.append("Index duplicates by exact name: %d. Resolve precedence before use." % (len(assets) - len(asset_set)))
    out.append("resource registry ids: %d   temporary surface ids: %d"
               % (reg_stats["resource_registry_ids"],
                  reg_stats["temporary_surface_ids"]))
    out.append("historical bindings: %d   unique names: %d   name-like formats: %d"
               % (reg_stats["historical_bindings"], reg_stats["unique_names"],
                  len(all_fmts)))
    out.append("static families: %d   runtime families: %d"
               % (sum(1 for f in detailed_families if f["kind"] == "static"),
                  sum(1 for f in detailed_families if f["kind"] == "runtime")))
    out.append("")
    out.append("with geometry leads    : %d" % len(with_geom))
    out.append("referenced, no geometry: %d  (grouped by what references them, below)" % len(no_geom))
    out.append("no static match found: %d" % len(never))
    out.append("bytecode names with no asset : %d" % len(orphan))
    out.append("bucket invariant: %s  (%d + %d + %d = %d filtered assets)"
               % ("PASS" if bucket_invariant_ok else "FAIL",
                  len(with_geom), len(no_geom), len(never), filtered_assets))
    _append_runtime_family_report(out, detailed_families)

    if no_geom_by_ref:
        out.append("")
        out.append("  -- what references them --")
        for ref, names in sorted(no_geom_by_ref.items(), key=lambda kv: -len(kv[1])):
            out.append("  %-34s %4d asset(s)   e.g. %s"
                       % (ref, len(names), ", ".join(sorted(names)[:3])))

    out.append("")
    out.append("=" * 78)
    out.append("1. ASSETS WITH GEOMETRY LEADS (includes candidates)")
    for n, size, hits in sorted(with_geom):
        out.append("  %-28s %8d B" % (n, size))
        for coord, carrier, where in hits:
            out.append("        %-8s %-22s %s" % (carrier, str(coord), where))

    if no_geom:
        out.append("")
        out.append("=" * 78)
        out.append("2. REFERENCED, GEOMETRY NOT RESOLVED")
        out.append("   The bytecode names it but no carrier produced a rect: it is placed by")
        out.append("   a carrier that is not auto-linked here (position vectors), or set at run")
        out.append("   time. Read a reference site before concluding anything.")
        out.append("   Grouped by the referencing format so a family is one block:")
        for ref in sorted(no_geom_by_ref, key=lambda r: (-len(no_geom_by_ref[r]), r)):
            names = sorted(no_geom_by_ref[ref])
            out.append("")
            out.append("   %s   (%d)" % (ref, len(names)))
            for n in names[:12]:
                out.append("     %s" % n)
            if len(names) > 12:
                out.append("     ... %d more" % (len(names) - 12))

    if never:
        out.append("")
        out.append("=" * 78)
        out.append("3. NO STATIC MATCH FOUND")
        out.append("   In the archive and no name or format in the bytecode matches it.")
        out.append("   Review other scripts and naming patterns. A dynamic name")
        out.append("   would also land here.")
        for n, size in sorted(never):
            out.append("  %-28s %8d B" % (n, size))

    if orphan:
        out.append("")
        out.append("=" * 78)
        out.append("4. BYTECODE NAMES WITH NO ASSET IN THIS ARCHIVE")
        out.append("   (may live in a different archive, or be a typo, or be built at run time)")
        for n, sites in sorted(orphan):
            out.append("  %-28s %s" % (n, ", ".join(sites[:3])))

    text = "\n".join(out) + "\n"
    if args.out:
        with open(args.out, "w", encoding="utf-8") as fh:
            fh.write(text)
        print("wrote %d lines to %s" % (len(out), args.out))
    if args.jsonl_out:
        rows = _geometry_json_rows(with_geom, no_geom)
        for name, _size in never:
            rows.append({"query": name, "resolved_name": name, "resource_ids": [],
                         "geometry": None, "coordinate_kind": "unknown",
                         "carrier": "no_static_reference", "confidence": "unresolved",
                         "evidence": [], "warnings": ["no_static_match_in_input"],
                         "next_actions": ["check format families, concatenation and other script sets"]})
        with open(args.jsonl_out, "w", encoding="utf-8") as fh:
            for row in rows:
                fh.write(json.dumps(row, ensure_ascii=False, sort_keys=True) + "\n")
        print("wrote %d JSONL rows to %s" % (len(rows), args.jsonl_out))
    if not args.out:
        # Keep the human-readable report on stdout unless --out captured it.
        sys.stdout.write(text)
    return 0 if bucket_invariant_ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
