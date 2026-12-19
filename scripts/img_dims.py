#!/usr/bin/env python3
"""Measure image dimensions as one input to UI coordinate analysis.

A source crop is local to the source. Verify placement and hit testing separately,
even when the source and logical canvas have exactly the same size.

Reads PNG IHDR and WebP VP8/VP8L/VP8X headers; no third-party deps.

Examples
  python img_dims.py --dir <game>/gui/sysgrp
  python img_dims.py --dir <game>/gui --recursive
  python img_dims.py --dir <game>/gui/sysgrp --names SGTitle000000 SGUsSave000000
  python img_dims.py --file <game>/gui/sysgrp/SGMsgWnd000000.png
"""

from __future__ import annotations

import argparse
import os
import struct
import sys


def png_size(path):
    with open(path, "rb") as fh:
        head = fh.read(33)
    if head[:8] != b"\x89PNG\r\n\x1a\n":
        return None
    return struct.unpack(">II", head[16:24])


def webp_size(path):
    with open(path, "rb") as fh:
        data = fh.read(64)
    if data[:4] != b"RIFF" or data[8:12] != b"WEBP":
        return None
    fourcc = data[12:16]
    if fourcc == b"VP8 ":
        # lossy: 0x9d012a marker then 14-bit w/h
        if data[23:26] != b"\x9d\x01\x2a":
            return None
        w, h = struct.unpack("<HH", data[26:30])
        return w & 0x3FFF, h & 0x3FFF
    if fourcc == b"VP8L":
        bits = struct.unpack("<I", data[21:25])[0]
        return (bits & 0x3FFF) + 1, ((bits >> 14) & 0x3FFF) + 1
    if fourcc == b"VP8X":
        w = int.from_bytes(data[24:27], "little") + 1
        h = int.from_bytes(data[27:30], "little") + 1
        return w, h
    return None


def size_of(path):
    ext = os.path.splitext(path)[1].lower()
    try:
        if ext == ".png":
            return png_size(path)
        if ext == ".webp":
            return webp_size(path)
    except (OSError, struct.error, IndexError):
        return None
    return None


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--dir", help="directory to scan")
    ap.add_argument("--recursive", action="store_true",
                    help="when --dir is used, include all supported image files below it")
    ap.add_argument("--file", action="append", default=[], help="explicit file (repeatable)")
    ap.add_argument("--names", nargs="*", default=None,
                    help="only basenames starting with one of these prefixes")
    ap.add_argument("--resolution", default="1280x720",
                    help="expected game resolution (default 1280x720)")
    args = ap.parse_args(argv)

    try:
        rw, rh = (int(x) for x in args.resolution.lower().split("x"))
    except ValueError:
        print("error: --resolution must be WxH")
        return 2

    paths = list(args.file)
    if args.dir:
        if not os.path.isdir(args.dir):
            print("error: --dir not a directory: %s" % args.dir)
            return 2
        if args.recursive:
            for root, _dirs, files in os.walk(args.dir):
                for name in sorted(files):
                    if os.path.splitext(name)[1].lower() in (".png", ".webp"):
                        paths.append(os.path.join(root, name))
        else:
            for name in sorted(os.listdir(args.dir)):
                if os.path.splitext(name)[1].lower() in (".png", ".webp"):
                    paths.append(os.path.join(args.dir, name))

    if not paths:
        print("error: nothing to scan")
        return 2

    fullscreen, local, unknown = [], [], []
    for p in paths:
        base = os.path.splitext(os.path.basename(p))[0]
        if args.names and not any(base.startswith(n) for n in args.names):
            continue
        s = size_of(p)
        if s is None:
            unknown.append((base, os.path.splitext(p)[1]))
        elif s == (rw, rh):
            fullscreen.append((base, s))
        else:
            local.append((base, s))

    if not (fullscreen or local or unknown):
        ap.error("no image names matched")
    print("expected resolution: %dx%d   scanned: %d" % (rw, rh, len(fullscreen) + len(local) + len(unknown)))
    print("")
    print("FULL-SCREEN (size only, verify transforms and hit test): %d" % len(fullscreen))
    for base, s in fullscreen[:60]:
        print("  %-26s %dx%d" % (base, s[0], s[1]))
    if len(fullscreen) > 60:
        print("  ... %d more" % (len(fullscreen) - 60))
    print("")
    print("NOT FULL-SCREEN (crop rect is IMAGE-LOCAL, do not use as screen coords): %d" % len(local))
    for base, s in local[:60]:
        print("  %-26s %dx%d" % (base, s[0], s[1]))
    if len(local) > 60:
        print("  ... %d more" % (len(local) - 60))
    if unknown:
        print("")
        print("UNREADABLE: %d" % len(unknown))
        for base, ext in unknown[:20]:
            print("  %s%s" % (base, ext))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
