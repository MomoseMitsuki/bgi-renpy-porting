#!/usr/bin/env python3
"""Render BGI state-sheet source crop overlays.

This is an evidence renderer, not a geometry extractor.  It only draws the
state-sheet array-loop carrier: those rows have an explicit name array, matching
loop bound, indexed load into scratch surface 0xed0, and crops from that same
surface.  A row is rendered only when the named source image is exactly the
requested game resolution, so image-local atlas crops cannot be mistaken for
screen coordinates.

Examples
  python render_geometry_overlay.py --asset-dir JHA/JHA2/sysgrp \
    --bpd-dir JHA/JHA2/bp_out --resolution 1920x1080 --filter SGTitle \
    --out-dir temp/jha2-title-overlay

The output directory contains one PNG per verified source image plus
overlay-manifest.json.  The manifest is suitable for regression comparison or
for a later Ren'Py-vs-original screenshot checker.
"""

from __future__ import annotations

import argparse
import importlib.util
import json
import os
import re
import sys

from PIL import Image, ImageDraw, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))


def sibling(module_name, filename):
    spec = importlib.util.spec_from_file_location(
        module_name, os.path.join(HERE, filename))
    mod = importlib.util.module_from_spec(spec)
    assert spec and spec.loader
    spec.loader.exec_module(mod)
    return mod


LN = sibling("overlay_lnk", "link_name_to_coords.py")
IMG = sibling("overlay_img", "img_dims.py")
IMAGE_EXTS = {".png", ".webp", ".bmp", ".jpg", ".jpeg"}


def parse_resolution(value):
    try:
        w, h = (int(x) for x in value.lower().split("x"))
    except ValueError:
        raise argparse.ArgumentTypeError("resolution must be WxH")
    if w <= 0 or h <= 0:
        raise argparse.ArgumentTypeError("resolution must be positive")
    return w, h


def asset_index(root):
    """Return {lowercase stem: actual path}; reject ambiguous stems later."""
    out = {}
    for base, _dirs, files in os.walk(root):
        for name in files:
            if os.path.splitext(name)[1].lower() not in IMAGE_EXTS:
                continue
            stem = os.path.splitext(name)[0].lower()
            out.setdefault(stem, []).append(os.path.join(base, name))
    return out


def safe_name(name):
    return re.sub(r"[^A-Za-z0-9_.-]+", "_", name)


def label_box(draw, xy, text, font):
    left, top, right, bottom = draw.textbbox(xy, text, font=font)
    draw.rectangle((left - 2, top - 1, right + 2, bottom + 1), fill=(0, 0, 0, 185))
    draw.text(xy, text, font=font, fill=(255, 255, 255, 255))


def render(path, name, rows, resolution, out_path):
    with Image.open(path) as src:
        canvas = src.convert("RGBA")
    draw = ImageDraw.Draw(canvas, "RGBA")
    font = ImageFont.load_default()
    thickness = max(2, min(resolution) // 360)
    # Bytecode often creates surfaces in a logical/state order rather than
    # left-to-right screen order.  Number the visual artifact spatially so a
    # reviewer can compare it with the rendered UI; the manifest retains the
    # original crop-line order and remains the provenance record.
    row_band = max(1, min(resolution) // 200)
    display_rows = sorted(rows, key=lambda row: (
        row["rect"][1] // row_band, row["rect"][0], row.get("crop_line", 0)))
    for index, row in enumerate(display_rows, 1):
        x, y, w, h = row["rect"]
        # Pillow includes the end point; use the strict rectangle extent here.
        draw.rectangle((x, y, x + w - 1, y + h - 1), outline=(0, 245, 255, 255), width=thickness)
        label_box(draw, (x + thickness + 2, y + thickness + 1), str(index), font)
    title = "%s  |  state-sheet loop  |  %d source crop(s)" % (name, len(rows))
    label_box(draw, (8, 8), title, font)
    canvas.convert("RGB").save(out_path, "PNG")


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--asset-dir", required=True, help="exported UI image directory (searched recursively)")
    ap.add_argument("--bpd-dir", required=True, help="directory containing decompiled .bpd files")
    ap.add_argument("--resolution", default="1280x720", help="game coordinate space, e.g. 1920x1080")
    ap.add_argument("--filter", help="only source image names containing this text")
    ap.add_argument("--out-dir", required=True)
    args = ap.parse_args(argv)

    if not os.path.isdir(args.asset_dir):
        ap.error("--asset-dir not a directory: %s" % args.asset_dir)
    if not os.path.isdir(args.bpd_dir):
        ap.error("--bpd-dir not a directory: %s" % args.bpd_dir)
    try:
        resolution = parse_resolution(args.resolution)
    except argparse.ArgumentTypeError as exc:
        ap.error(str(exc))
    os.makedirs(args.out_dir, exist_ok=True)

    rows = LN.collect_state_array_loop_crops(args.bpd_dir, resolution, args.filter)
    grouped = {}
    for filename, name, crop_line, rect, start_line, end_line in rows:
        grouped.setdefault(name, []).append({
            "file": filename, "name": name, "crop_line": crop_line,
            "loop_start_line": start_line, "loop_end_line": end_line,
            "rect": list(rect), "carrier": "state-sheet-array-loop",
            "confidence": "verified",
            "coordinate_kind": "source_crop",
            "input_verified": False,
        })

    assets = asset_index(args.asset_dir)
    manifest = {"resolution": list(resolution), "carrier": "state-sheet-array-loop",
                "rendered": [], "skipped": []}
    for name in sorted(grouped):
        paths = assets.get(name.lower(), [])
        if len(paths) != 1:
            manifest["skipped"].append({"name": name, "reason": "asset-not-found" if not paths else "ambiguous-asset-name"})
            continue
        size = IMG.size_of(paths[0])
        if size != resolution:
            manifest["skipped"].append({"name": name, "path": paths[0], "size": list(size) if size else None,
                                        "reason": "not-full-screen-or-unreadable"})
            continue
        output = safe_name(name) + ".overlay.png"
        render(paths[0], name, grouped[name], resolution, os.path.join(args.out_dir, output))
        manifest["rendered"].append({"name": name, "source": paths[0], "output": output,
                                     "hotspots": grouped[name]})

    manifest_path = os.path.join(args.out_dir, "overlay-manifest.json")
    with open(manifest_path, "w", encoding="utf-8") as fh:
        json.dump(manifest, fh, ensure_ascii=False, indent=2)
        fh.write("\n")
    print("verified state-sheet sources: %d" % len(grouped))
    print("rendered full-screen overlays : %d" % len(manifest["rendered"]))
    print("skipped                       : %d" % len(manifest["skipped"]))
    print("manifest                      : %s" % manifest_path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
