#!/usr/bin/env python3
"""Inspect PackFile / BURIKO ARC20 indexes, or copy selected raw entries.

Use BGI Toolkit archive unpack for decoded files, duplicate name allocation and
the reversible manifest. This helper lists an index without reading media.
The built-in extractor requires a fresh destination and preserves stored bytes.
--garbro selects an external full extractor only for a full extraction.
"""

from __future__ import annotations

import argparse
import os
from pathlib import Path, PureWindowsPath
import struct
import subprocess
import sys

# BGI Toolkit archive_tool.read_archive, OpenBGI src/core/arcread.c
MAGIC = b"BURIKO ARC20"
HDR = 16
STRIDE = 128
LAYOUT = {b"PackFile    ": (32, 16), MAGIC: (STRIDE, 96)}


def read_index(path):
    """Return (file_size, payload_base, [(name, relative_offset, length), ...])."""
    with open(path, "rb") as fh:
        size = os.fstat(fh.fileno()).st_size
        header = fh.read(HDR)
        if len(header) != HDR or header[:12] not in LAYOUT:
            raise ValueError("incomplete or unknown PackFile/ARC20 header %r" % header[:12])
        stride, width = LAYOUT[header[:12]]
        count = struct.unpack_from("<I", header, 12)[0]
        start = HDR + count * stride
        if start > size:
            raise ValueError("entry table (%d entries) exceeds file size" % count)
        entries = []
        for i in range(count):
            rec = fh.read(stride)
            if len(rec) != stride:
                raise ValueError("incomplete record %d" % i)
            raw = rec[:width].split(b"\0", 1)[0]
            try:
                name = raw.decode("cp932")
            except UnicodeDecodeError as exc:
                raise ValueError("invalid CP932 name in record %d (%s)" % (i, raw.hex())) from exc
            offset, length = struct.unpack_from("<II", rec, width)
            if start + offset + length > size:
                raise ValueError("record %d %r exceeds file size" % (i, name))
            entries.append((name, offset, length))
        return size, start, entries


def read_entries(path):
    """Legacy API for callers that explicitly need all payload bytes."""
    _, start, entries = read_index(path)
    return Path(path).read_bytes(), start, entries


def verify(data, data_start, entries, out):
    """Report noncontiguous storage separately from the bounds check."""
    size = data if isinstance(data, int) else len(data)
    differences = 0
    expect = 0
    for name, off, length in entries:
        if off != expect:
            differences += 1
            if differences <= 10:
                out.append("  GAP/REORDER  %s off=%d expected=%d" % (name, off, expect))
        expect = off + length
    if data_start + expect != size:
        differences += 1
        out.append("  END  last entry ends at %d, file is %d" % (data_start + expect, size))
    return differences


def raw_destination(root, name):
    rel = PureWindowsPath(name)
    if (rel.anchor or not rel.parts or ":" in name or
            any(part == ".." or part.endswith((" ", ".")) or
                PureWindowsPath(part).is_reserved() for part in rel.parts)):
        raise ValueError("unsupported entry path %r" % name)
    dest = root.joinpath(*rel.parts).resolve()
    if root not in dest.parents:
        raise ValueError("out-of-tree entry %r" % name)
    return dest


def extract_raw(arc, root, start, entries, only):
    root = Path(root).resolve()
    if root.exists() and any(root.iterdir()):
        raise ValueError("raw extraction requires a new or empty directory")
    jobs = {}
    for name, off, size in entries:
        if only and not any(s in name for s in only):
            continue
        dest = raw_destination(root, name)
        key = str(dest).casefold()
        if key in jobs:
            raise ValueError("duplicate entry %r; use Toolkit archive unpack" % name)
        jobs[key] = (dest, off, size)
    if not jobs:
        raise ValueError("no matching raw entries")
    for dest, _, _ in jobs.values():
        if any(str(p).casefold() in jobs for p in dest.parents):
            raise ValueError("file/directory name collision: %s" % dest)
    with open(arc, "rb") as fh:
        for dest, off, size in jobs.values():
            dest.parent.mkdir(parents=True, exist_ok=True)
            fh.seek(start + off)
            with dest.open("xb") as out:
                remaining = size
                while remaining:
                    part = fh.read(min(remaining, 1024 * 1024))
                    if not part:
                        raise ValueError("short payload for %s" % dest)
                    out.write(part)
                    remaining -= len(part)
    return len(jobs)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--arc", required=True)
    ap.add_argument("--list", action="store_true", help="inspect only, never extract")
    ap.add_argument("--out-dir", help="empty directory for extraction")
    ap.add_argument("--only", action="append", default=[], help="raw extraction substring")
    ap.add_argument("--garbro", help="path to GARbro.Console.exe for full extraction")
    ap.add_argument("--force-builtin", action="store_true")
    ap.add_argument("--out", help="write a UTF-8 report instead of stdout")
    args = ap.parse_args(argv)
    if not args.list and not args.out_dir:
        ap.error("pick --list or --out-dir")
    if args.list and (args.out_dir or args.only):
        ap.error("--list cannot be combined with extraction flags")
    try:
        if args.out and Path(args.out).resolve() == Path(args.arc).resolve():
            raise ValueError("the report cannot overwrite the archive")
        size, start, entries = read_index(args.arc)
        out = ["=== %s ===" % args.arc, "%d entries, data area at %d, file size %d"
               % (len(entries), start, size)]
        gaps = verify(size, start, entries, out)
        out.append("contiguity: %s" % ("OK" if not gaps else "%d difference(s), check layout" % gaps))
        if args.list:
            out.append("%-24s %10s %10s" % ("name", "offset", "size"))
            out.extend("%-24s %10d %10d" % entry for entry in entries)
        elif args.garbro and not args.force_builtin:
            if args.only:
                ap.error("use --force-builtin for selective raw extraction")
            target = Path(args.out_dir)
            target.mkdir(parents=True, exist_ok=True)
            if any(target.iterdir()):
                raise ValueError("GARbro extraction requires an empty directory")
            subprocess.run([args.garbro, "x", "--extract", str(target), args.arc], check=True)
            out.append("GARbro extraction finished")
        else:
            count = extract_raw(args.arc, args.out_dir, start, entries, args.only)
            out.append("extracted %d raw file(s) to %s" % (count, args.out_dir))
        report = "\n".join(out) + "\n"
        if args.out:
            Path(args.out).write_text(report, encoding="utf-8")
        else:
            sys.stdout.write(report)
        return 0
    except (OSError, ValueError, subprocess.CalledProcessError) as exc:
        print("error: %s" % exc, file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())

