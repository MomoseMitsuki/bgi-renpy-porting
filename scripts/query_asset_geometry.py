#!/usr/bin/env python3
"""Produce a small, confidence-labelled evidence package for one BGI asset.

This command is intentionally a bounded evidence collector, not a whole-program
reverse-engineer.  It gathers registration history, static/runtime families,
nearby field records, crop calls, position-vector candidates, source sizes, and
short line contexts so a later model can classify a few candidates without
searching the entire decompiled directory.

The JSON output is JSONL: one object per evidence row.  Every row has the same
confidence vocabulary as link_name_to_coords.py.
"""

from __future__ import annotations

import argparse
import importlib.util
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))


def _sibling(module_name, filename):
    spec = importlib.util.spec_from_file_location(
        module_name, os.path.join(HERE, filename))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


LN = _sibling("query_lnk", "link_name_to_coords.py")
IMG = _sibling("query_img", "img_dims.py")
MAP = _sibling("query_map", "map_assets_to_coords.py")

RE_CONTEXT = re.compile(r"^(?:L[0-9a-fA-F]+:)?")


def _query_matches(query, value):
    if not value:
        return False
    if value == query or query in value:
        return True
    try:
        return LN.fmt_matches(value, query)
    except (TypeError, AttributeError):
        return False


def _family_matches(query, family):
    fmt = family.get("format", "")
    return _query_matches(query, fmt) or any(_query_matches(query, n)
                                            for n in family.get("names", []))


def _context(bpd_dir, filename, line, radius):
    if not filename or not line:
        return []
    path = os.path.join(bpd_dir, filename)
    if not os.path.isfile(path):
        return []
    lines = LN.read_lines(path)
    start = max(1, int(line) - radius)
    end = min(len(lines), int(line) + radius)
    return [{"line": i, "text": lines[i - 1]}
            for i in range(start, end + 1)]


def _parse_where(value):
    match = re.search(r"([^\s:]+):L(\d+)", str(value))
    if not match:
        return str(value), None
    return match.group(1), int(match.group(2))


def _source_sizes(asset_dir, names):
    if not asset_dir or not os.path.isdir(asset_dir):
        return {}
    wanted = set(names)
    found = {}
    for root, _dirs, files in os.walk(asset_dir):
        for filename in files:
            stem, _ext = os.path.splitext(filename)
            if stem not in wanted:
                continue
            path = os.path.join(root, filename)
            dims = IMG.size_of(path)
            if dims:
                found[stem] = None if stem in found else {
                    "width": dims[0], "height": dims[1],
                    "file": os.path.relpath(path, asset_dir)}
    return found


def _archive_sizes(arc_path):
    if not arc_path:
        return {}
    _, _, entries = MAP.UN.read_index(arc_path)
    sizes = {}
    for name, _, size in entries:
        sizes[name] = None if name in sizes else size
    return sizes


def _name_registration_rows(query, bpd_dir, reg, events, families):
    rows = []
    for fname in sorted(events):
        for line, rid, name in events[fname]:
            if not _query_matches(query, name):
                continue
            rows.append({
                "query": query,
                "resolved_name": name,
                "resource_ids": [rid],
                "geometry": None,
                "coordinate_kind": "resource_registration",
                "carrier": "name_registration",
                "confidence": "verified",
                "evidence": [{"file": fname, "line": line,
                              "role": "name/id registration"}],
                "warnings": [],
                "next_actions": [],
                "registration_order": len(rows),
            })
    for family in families:
        if not _family_matches(query, family):
            continue
        family_name = family.get("format")
        concrete_names = family.get("names") or []
        concrete_ids = family.get("resource_ids") or []
        exact_index = concrete_names.index(query) if query in concrete_names else None
        if exact_index is not None and exact_index < len(concrete_ids):
            family_ids = [concrete_ids[exact_index]]
        elif family.get("base_id") is not None:
            family_ids = [family["base_id"]]
        else:
            family_ids = []
        is_runtime = family.get("kind") == "runtime"
        row = {
            "query": query,
            "resolved_name": query if is_runtime and exact_index is not None else None,
            "resource_ids": family_ids,
            "geometry": None,
            "coordinate_kind": "resource_registration",
            "carrier": "format_family",
            "confidence": "verified" if not is_runtime else "unresolved",
            "evidence": [
                {"file": family.get("file"),
                 "line": family.get("format_line") or family.get("registration_line"),
                 "role": "format registration"},
            ],
            "warnings": (["existence_conditional"]
                         if family.get("existence_conditional") else []),
            "next_actions": [],
            "format": family_name,
            "registration": family,
        }
        if exact_index is not None:
            row["warnings"].append("runtime_index" if is_runtime else "format_index")
            row["registration_index"] = exact_index
        if is_runtime:
            row["next_actions"].append("inspect the sprintf consumer and existence probe")
        rows.append(row)
    return rows


def _link_rows(query, bpd_dir, reg, events, resolution):
    """Parse the existing direct carrier renderer into structured rows."""
    rendered = []
    LN.link(bpd_dir, reg, events, LN.DEFAULT_X_FIELD, LN.DEFAULT_Y_FIELD,
            LN.DEFAULT_ID_FIELD, resolution, query, rendered)
    rows = []
    current_file = None
    crop_re = re.compile(
        r"\[crop\s*\]\s+(\S+)\s+\(\s*(-?\d+),\s*(-?\d+),\s*(-?\d+),\s*(-?\d+)\s*\)"
        r"\s+src=(\S+)\s+dst=(\S+)\s+L(\d+)")
    field_re = re.compile(
        r"\[field\]\s+(\S+)\s+\(x=\s*(-?\d+)\s+y=\s*(-?\d+)\s*\)\s+id=\s*(\S+)\s+L(\d+)")
    for line in rendered:
        fm = re.match(r"### FILE (\S+)", line)
        if fm:
            current_file = fm.group(1)
            continue
        cm = crop_re.search(line)
        if cm:
            name, x, y, w, h, src, dst, lineno = cm.groups()
            if name == "?":
                continue
            rid = LN.to_int(src) if LN.is_int(src) else None
            source_name = LN.resolve_name(events, reg, current_file, int(lineno), rid) \
                if rid is not None else None
            rows.append({
                "query": query,
                "resolved_name": name,
                "resource_ids": [rid] if rid is not None else [],
                "geometry": {"x": int(x), "y": int(y), "w": int(w), "h": int(h)},
                "coordinate_kind": "source_crop",
                "carrier": "sheet_crop",
                "confidence": "verified",
                "evidence": [{"file": current_file, "line": int(lineno),
                              "role": "dst/src/x/y/w/h crop"}],
                "warnings": [],
                "next_actions": ["verify source, transforms and hit test"],
                "source_resource_id": rid,
                "source_name": source_name,
                "destination_surface_id": LN.to_int(dst) if LN.is_int(dst) else dst,
            })
            continue
        fm = field_re.search(line)
        if fm:
            name, x, y, rid_text, lineno = fm.groups()
            rid = LN.to_int(rid_text) if LN.is_int(rid_text) else None
            rows.append({
                "query": query,
                "resolved_name": name,
                "resource_ids": [rid] if rid is not None else [],
                "geometry": {"x": int(x), "y": int(y)},
                "coordinate_kind": "screen_position",
                "carrier": "record_fields",
                "confidence": "verified" if rid is not None else "candidate",
                "evidence": [{"file": current_file, "line": int(lineno),
                              "role": "x/y/resource-id fields"}],
                "warnings": [],
                "next_actions": [],
            })
    return rows


def _crop_rows_direct(query, bpd_dir, reg, events, resolution, context_radius):
    """Collect crop anchors with source names without relying on text rendering."""
    rows = []
    for fname, path in LN.bpd_files(bpd_dir):
        lines = LN.read_lines(path)
        anchors = []
        for i, line in enumerate(lines, 1):
            sm = LN.RE_STR.match(line)
            if sm and LN.RE_NAME_LIKE.match(sm.group(1)):
                anchors.append((i, sm.group(1)))
        for call_at, line in enumerate(lines):
            if not LN.RE_CAB.match(line):
                continue
            tail = LN.crop_tail_before_call(lines, call_at)
            if tail is None:
                continue
            src, x, y, w, h = tail
            anchor = None
            for anchor_line, anchor_name in reversed(anchors):
                if anchor_line <= call_at + 1:
                    if call_at + 1 - anchor_line <= 30:
                        anchor = (anchor_line, anchor_name)
                    break
            if not anchor or not _query_matches(query, anchor[1]):
                continue
            source_name = LN.resolve_name(events, reg, fname, call_at + 1, src)
            rows.append({
                "query": query,
                "resolved_name": anchor[1],
                "resource_ids": [],
                "geometry": {"x": x, "y": y, "w": w, "h": h},
                "coordinate_kind": "source_crop",
                "carrier": "sheet_crop",
                "confidence": "verified",
                "evidence": [{"file": fname, "line": anchor[0],
                              "role": "name registration/anchor"},
                             {"file": fname, "line": call_at + 1,
                              "role": "dst/src/x/y/w/h crop"}],
                "warnings": [],
                "next_actions": ["verify source, transforms and hit test"],
                "source_resource_id": src,
                "source_name": source_name,
                "context": _context(bpd_dir, fname, call_at + 1, context_radius),
            })
    return rows


def build_package(query, bpd_dir, resolution, context_radius=30,
                  arc_path=None, asset_dir=None):
    reg, _src, events, _legacy_families = LN.build_registry(bpd_dir)
    families = LN.collect_registration_families(bpd_dir)
    rows = _name_registration_rows(query, bpd_dir, reg, events, families)
    rows.extend(_link_rows(query, bpd_dir, reg, events, resolution))

    # The direct crop pass includes source names and exact line evidence that a
    # text-rendered summary cannot preserve.
    rows.extend(_crop_rows_direct(query, bpd_dir, reg, events, resolution,
                                  context_radius))

    # Reuse the batch linker for state-family inheritance and
    # format-expanded crop names.  This is what lets a query for 060001 show
    # the base 060000 coordinate with an explicit inheritance warning instead
    # of returning only a registration row with null geometry.
    mapped, _mapped_families, _mapped_registry_count = MAP.collect_geometry(
        bpd_dir, resolution)
    for name, hits in mapped.items():
        if not _query_matches(query, name):
            continue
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
            evidence_file, evidence_line = _parse_where(where)
            rows.append({
                "query": query,
                "resolved_name": name,
                "resource_ids": [],
                "geometry": geometry,
                "coordinate_kind": kind,
                "carrier": carrier,
                "confidence": "verified",
                "evidence": [{"file": evidence_file, "line": evidence_line,
                              "role": "batch geometry link"}],
                "warnings": warnings,
                "next_actions": [],
            })

    for row in LN.collect_record_links(bpd_dir, reg, events, query,
                                       res=resolution):
        if row.get("confidence") not in LN.CONFIDENCES:
            continue
        rows.append(row)

    vector_rows = LN.collect_position_vector_candidates(
        bpd_dir, reg, events, resolution, query)
    for row in vector_rows:
        row["context"] = []
        for evidence in row.get("evidence", []):
            row.setdefault("context", []).extend(
                _context(bpd_dir, evidence.get("file"), evidence.get("line"),
                         context_radius))
        rows.append(row)

    if not rows:
        # Preserve concrete references outside known vendor naming patterns.
        for file, path in LN.bpd_files(bpd_dir):
            for index, line in enumerate(LN.read_lines(path), 1):
                match = LN.RE_STR.match(line)
                if not match or not _query_matches(query, match.group(1)):
                    continue
                rows.append({"query": query, "resolved_name": match.group(1),
                             "source_name": match.group(1),
                             "carrier": "literal_reference", "resource_ids": [],
                             "geometry": None, "coordinate_kind": "unknown",
                             "confidence": "unresolved", "warnings": ["literal_only"],
                             "evidence": [{"file": file, "line": index, "role": "string literal"}],
                             "next_actions": ["follow the loader, object placement and hit test"]})
    archive_sizes = _archive_sizes(arc_path)
    source_names = set()
    for row in rows:
        if not row.get("source_name") and row.get("carrier") in ("name_registration", "state-loop"):
            row["source_name"] = row.get("resolved_name")
        if row.get("source_name"):
            source_names.add(row["source_name"])
        reg_info = row.get("registration") or {}
        source_names.update(reg_info.get("names", []))
        for evidence in row.get("evidence", []):
            evidence["context"] = _context(
                bpd_dir, evidence.get("file"), evidence.get("line"),
                context_radius)
    dims = _source_sizes(asset_dir, source_names)
    for row in rows:
        if row.get("source_name") in dims:
            image = dims[row["source_name"]]
            if image is None:
                row["warnings"].append("ambiguous_image_name")
            else:
                row["source_image"] = image
        if row.get("source_name") in archive_sizes:
            size = archive_sizes[row["source_name"]]
            if size is None:
                row["warnings"].append("duplicate_archive_name")
            else:
                row["source_archive_entry_size"] = size
        MAP.mark_evidence(row)

    # Deduplicate identical registration/crop rows while preserving historical
    # order.  The same id may be reused, so the line remains part of the key.
    unique = []
    seen = set()
    for row in rows:
        evidence_key = tuple((e.get("file"), e.get("line"), e.get("role"))
                             for e in row.get("evidence", []))
        geometry_key = json.dumps(row.get("geometry"), sort_keys=True)
        key = (row.get("carrier"), row.get("resolved_name"), evidence_key,
               geometry_key)
        if key in seen:
            continue
        seen.add(key)
        unique.append(row)
    rows = unique[:]

    # Shared carrier linkers intentionally do not know the user's query.  Add
    # it here so every JSONL row has the same top-level identity contract,
    # including record and position-vector candidates.
    for row in rows:
        row.setdefault("query", query)

    if not rows:
        rows.append({
            "query": query,
            "resolved_name": None,
            "resource_ids": [],
            "geometry": None,
            "coordinate_kind": "unknown",
            "carrier": "unresolved",
            "confidence": "unresolved",
            "evidence": [],
            "warnings": ["no_static_registration_or_linked_carrier"],
            "next_actions": [
                "inspect sprintf/concatenation consumers and the nearest resource probe",
                "check the name against runtime format families",
            ],
        })
    else:
        has_geometry = any(row.get("geometry") is not None for row in rows)
        for row in rows:
            if row.get("geometry") is not None:
                continue
            if row.get("confidence") == "unresolved" and not row.get("next_actions"):
                row["next_actions"] = [
                    "inspect the attached consumer context before assigning a coordinate"
                ]
            elif not has_geometry and not row.get("next_actions"):
                row["next_actions"] = [
                    "inspect the attached consumer context before assigning a coordinate"
                ]
    return rows


def markdown_report(query, rows):
    out = ["# BGI geometry query: %s" % query, "",
           "Rows: %d; verified carrier rows (check hit test separately): %d" %
           (len(rows), sum(1 for r in rows if r.get("confidence") == "verified" and
                           r.get("geometry") is not None)), ""]
    for index, row in enumerate(rows, 1):
        out.append("## Evidence %d — %s" % (index, row.get("carrier", "unknown")))
        out.append("")
        out.append("- confidence: `%s`" % row.get("confidence"))
        out.append("- resolved name: `%s`" % (row.get("resolved_name") or ""))
        out.append("- geometry: `%s`" % json.dumps(row.get("geometry"), ensure_ascii=False))
        if row.get("source_name"):
            out.append("- source: %s" % row["source_name"])
        if row.get("source_image"):
            image = row["source_image"]
            out.append("- image: %dx%d (%s)" % (image["width"], image["height"], image["file"]))
        if "source_archive_entry_size" in row:
            out.append("- archive bytes: %d" % row["source_archive_entry_size"])
        if row.get("resource_ids"):
            out.append("- resource IDs: `%s`" % row["resource_ids"])
        if row.get("format"):
            out.append("- format: `%s`" % row["format"])
        if row.get("warnings"):
            out.append("- warnings: `%s`" % ", ".join(row["warnings"]))
        if row.get("next_actions"):
            out.append("- next actions: %s" % "; ".join(row["next_actions"]))
        out.append("")
        for evidence in row.get("evidence", []):
            out.append("Evidence: `%s:L%s` — %s" %
                       (evidence.get("file"), evidence.get("line", "?"),
                        evidence.get("role", "")))
            context = evidence.get("context", [])
            if context:
                out.append("```text")
                for item in context:
                    out.append("%5d: %s" % (item["line"], item["text"]))
                out.append("```")
                out.append("")
    return "\n".join(out).rstrip() + "\n"


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--bpd-dir", required=True)
    ap.add_argument("--arc", help="optional asset archive; records entry sizes")
    ap.add_argument("--asset-dir", help="optional extracted image directory; reads PNG/WebP sizes")
    ap.add_argument("--name", required=True, help="one concrete name, prefix, or format family")
    ap.add_argument("--context", type=int, default=30,
                    help="lines on each side of each selected evidence site")
    ap.add_argument("--resolution", default="1280x720")
    ap.add_argument("--json-out", help="write JSONL evidence rows")
    ap.add_argument("--report-out", help="write a human-readable Markdown report")
    args = ap.parse_args(argv)

    if not os.path.isdir(args.bpd_dir):
        print("error: --bpd-dir not a directory: %s" % args.bpd_dir)
        return 2
    if args.arc and not os.path.isfile(args.arc):
        print("error: --arc not a file: %s" % args.arc)
        return 2
    if args.asset_dir and not os.path.isdir(args.asset_dir):
        print("error: --asset-dir not a directory: %s" % args.asset_dir)
        return 2
    try:
        resolution = LN.parse_resolution(args.resolution)
    except (TypeError, ValueError):
        print("error: --resolution must be WxH")
        return 2
    if args.context < 0:
        print("error: --context must be non-negative")
        return 2

    if not any(LN.bpd_files(args.bpd_dir)):
        ap.error("no .bpd files directly inside the input directory")
    try:
        rows = build_package(args.name, args.bpd_dir, resolution, args.context,
                             args.arc, args.asset_dir)
    except (ValueError, OSError) as exc:
        ap.error(str(exc))
    report = markdown_report(args.name, rows)
    if args.json_out:
        with open(args.json_out, "w", encoding="utf-8") as fh:
            for row in rows:
                fh.write(json.dumps(row, ensure_ascii=False, sort_keys=True) + "\n")
        print("wrote %d JSONL rows to %s" % (len(rows), args.json_out))
    if args.report_out:
        with open(args.report_out, "w", encoding="utf-8") as fh:
            fh.write(report)
        print("wrote Markdown report to %s" % args.report_out)
    if not args.json_out and not args.report_out:
        sys.stdout.write(report)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
