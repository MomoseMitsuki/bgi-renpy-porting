#!/usr/bin/env python3
"""Self-test for the geometry toolkit.

Runs every parser against a hand-written fixture whose expected output is known,
so a change to the scripts cannot silently break a carrier. This exists because
the regression checks were previously run by hand, and a hand-run check is exactly
what gets skipped.

  python selftest.py                 # run all checks
  python selftest.py --verbose       # also print the actual values

Exit code 0 = all pass, 1 = at least one failure.

Wired to fixtures in ./../assets/selftest/.
"""

from __future__ import annotations

import argparse
import importlib.util
import os
from pathlib import Path
import tempfile
import sys

HERE = os.path.dirname(os.path.realpath(__file__))
FIXTURE_DIR = os.path.normpath(os.path.join(HERE, "..", "assets", "selftest"))
FIXTURE_BPD = os.path.join(FIXTURE_DIR, "minimal.bpd")

RESULTS = []


def load(module_name, filename):
    path = os.path.join(HERE, filename)
    spec = importlib.util.spec_from_file_location(module_name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def check(name, got, want):
    ok = got == want
    RESULTS.append((ok, name, got, want))
    return ok


def _fixture(path, names, packed=False):
    """Independent byte fixtures for the two index layouts."""
    import struct
    stride, width = (32, 16) if packed else (128, 96)
    directory = bytearray(len(names) * stride)
    blobs = []
    for i, name in enumerate(names):
        raw = name.encode("cp932")
        assert len(raw) <= width
        directory[i*stride:i*stride+len(raw)] = raw
        part = bytes([i + 1]) * (7 + i)
        struct.pack_into("<II", directory, i*stride+width, sum(map(len, blobs)), len(part))
        blobs.append(part)
    magic = b"PackFile    " if packed else b"BURIKO ARC20"
    path.write_bytes(magic + struct.pack("<I", len(names)) + directory + b"".join(blobs))
    return blobs


def rejected(function, *args):
    try:
        function(*args)
    except ValueError:
        return True
    return False


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--verbose", action="store_true")
    args = ap.parse_args(argv)

    if not os.path.isfile(FIXTURE_BPD):
        print("error: fixture missing: %s" % FIXTURE_BPD)
        return 2

    L = load("lnk", "link_name_to_coords.py")
    O = load("overlay", "render_geometry_overlay.py")

    # ---------------------------------------------------------- registry forms
    reg, src, events, families = L.build_registry(FIXTURE_DIR)

    # form 1: push_word(id); push_string(arc); push_string("NAME"); load_from_resource()
    check("form1 id 0x100 -> SGTest010000", reg.get(0x100), "SGTest010000")
    check("form1 id 0x101 -> SGTest010001", reg.get(0x101), "SGTest010001")
    check("form1 id 0xed0 -> SGTest000000", reg.get(0xed0), "SGTest000000")
    # form 3: name array + copystack + push_word(id) => id+i -> Ni
    check("form3 id 0x300 -> SGTest900100", reg.get(0x300), "SGTest900100")
    check("form3 id 0x301 -> SGTest900101", reg.get(0x301), "SGTest900101")
    check("form3 id 0x302 -> SGTest900102", reg.get(0x302), "SGTest900102")
    # form 2 has TWO parameter-vector shapes; the 4-value one used to be dropped
    check("form2 (5-value params) id 0x100 -> SGTest010000", reg.get(0x100), "SGTest010000")
    check("form2 (4-value params) id 0x230 -> SGShort000000", reg.get(0x230), "SGShort000000")
    check("form2 (4-value params) id 0x233 -> SGShort000300", reg.get(0x233), "SGShort000300")

    # ---------------------------------------------------------- sprintf family
    fam = [(fmt, cnt) for _f, _ln, fmt, _lbl, cnt in families]
    run_fam = [pair for pair in fam if pair[0] == "SGRun%02d00"]
    check("sprintf family detected", [f for f, _ in run_fam], ["SGRun%02d00"])
    check("sprintf family count from loop immediate", run_fam[0][1] if run_fam else None, 5)

    detailed_families = L.collect_registration_families(FIXTURE_DIR)
    nested = next((f for f in detailed_families
                   if f.get("format") == "SGNested%02d%02d"), None)
    check("nested runtime format is expanded", nested.get("name_count") if nested else None, 6)
    check("nested runtime names preserve both indices",
          nested.get("names") if nested else None,
          ["SGNested0100", "SGNested0101", "SGNested0200",
           "SGNested0201", "SGNested0300", "SGNested0301"])
    check("nested runtime resource ids follow outer block step",
          nested.get("resource_ids") if nested else None,
          [900, 901, 902, 903, 904, 905])
    batch = next((f for f in detailed_families
                  if f.get("format") == "SGBatch%02d"), None)
    check("runtime batch format is expanded", batch.get("names") if batch else None,
          ["SGBatch03", "SGBatch05"])

    # ---------------------------------------------------------- crop carrier
    # link() appends RENDERED lines, so parse them the way a user reads them.
    out1 = []
    L.link(FIXTURE_DIR, reg, events, 0x36C, 0x368, 0x354, (1280, 720), None, out1)
    crops = _parse_crops(out1)
    check("crop carrier names", [n for n, _ in crops], ["SGTest020000"])
    check("crop carrier rect", crops[0][1] if crops else None, (100, 200, 30, 40))

    # --------------------------------------------------- state-array loop crop
    # JHA uses a literal tail and a stack-count `jcmp`; JHA2 packs the crop
    # tail in pushx and puts the loop count in cmp_imm_jc.  The same carrier
    # must attribute every rect to every state sheet in both forms.
    loop_rows = L.collect_state_array_loop_crops(FIXTURE_DIR, (1280, 720))
    legacy = [(nm, rect) for _f, nm, _ln, rect, _s, _e in loop_rows
              if nm.startswith("SGLoop")]
    check("state loop (JHA literal) propagates every state",
          legacy,
          [("SGLoop000000", (10, 20, 30, 40)),
           ("SGLoop000000", (50, 60, 70, 80)),
           ("SGLoop000001", (10, 20, 30, 40)),
           ("SGLoop000001", (50, 60, 70, 80))])
    vector = [(nm, rect) for _f, nm, _ln, rect, _s, _e in loop_rows
              if nm.startswith("SGVec")]
    check("state loop (JHA2 pushx) propagates every state",
          vector,
          [("SGVec000000", (110, 210, 30, 40)),
           ("SGVec000001", (110, 210, 30, 40)),
           ("SGVec000002", (110, 210, 30, 40))])

    # ---------------------------------------------------------- record carrier
    out2 = []
    L.link_records(FIXTURE_DIR, reg, events, "SGTest010001", out2)
    recs = _parse_rows(out2)
    check("record carrier found one row", len(recs), 1)
    check("record carrier name", recs[0][0] if recs else None, "SGTest010001")
    check("record carrier x,y", (recs[0][1], recs[0][2]) if recs else None, (300, 400))

    # ------------------------------------------------------ negative records
    # These are deliberately plausible-looking field pairs.  They must not
    # become authoritative geometry merely because offsets descend.
    neg = L.collect_record_links(FIXTURE_DIR, reg, events,
                                 "SGCnfgSys010100", res=(1280, 720))
    check("negative small pair is rejected",
          [(r["geometry"]["x"], r["geometry"]["y"]) for r in neg], [])
    neg_title = L.collect_record_links(FIXTURE_DIR, reg, events,
                                       "SGTitle800200", res=(1280, 720))
    check("negative out-of-bounds pair is rejected", neg_title, [])
    bounds = L._record_pair_reasons(647, 527, 100, 100, {}, {},
                                    "negative-records.bpd", 1)
    check("resolution is passed to record bounds", "x_out_of_bounds" in bounds, True)
    ambiguous = L.collect_record_links(FIXTURE_DIR, reg, events,
                                       "SGAmbiguous0000", res=(1280, 720))
    check("multiple record pairs stay candidate",
          bool(ambiguous) and all(r["confidence"] == "candidate" and
              "ambiguous_record" in r["warnings"] for r in ambiguous), True)

    # ---------------------------------------------------------- filter contract
    keep = L.make_filter("SGTest010000,SGTest010001")
    check("filter accepts both comma-separated terms",
          [bool(keep("SGTest010000")), bool(keep("SGTest010001"))], [True, True])
    check("filter rejects non-member", keep("SGTest900100"), False)

    # ---------------------------------------------------------- engine rules
    E = load("eng", "scan_geometry.py")
    cands = E.collect_rect_candidates(FIXTURE_DIR, 4, gate=True)
    rects = [c[2] for c in cands if c[2] == (100, 200, 30, 40)]
    check("scan_geometry gated rects find the crop", len(rects), 1)

    M = load("map_assets", "map_assets_to_coords.py")
    detailed = L.collect_registration_families(FIXTURE_DIR)
    fake = {"SGShort00%02d00": [((10, 20, 30, 40), "crop", "fixture:L1")]}
    expanded = M._expand_format_geometry(fake, detailed)
    check("static format geometry expands to concrete names",
          expanded.get("SGShort000000"),
          [((10, 20, 30, 40), "crop:derived_from_format", "fixture:L1 derived_from_format=SGShort00%02d00")])

    # ---------------------------------------------------------- crash mapping
    T = load("trc", "map_trace.py")
    lines = T.read_lines(FIXTURE_BPD)
    loc = T.locate(lines, 0x100, 0)
    check("map_trace brackets 0x100 at label L00100",
          os.path.basename(FIXTURE_BPD) if loc else None, "minimal.bpd")
    if loc:
        start_addr, end_addr, _sl, _el, _lo, _hi = loc
        check("map_trace start label", start_addr, 0x100)
        check("map_trace end label", end_addr, 0x140)

    # ---------------------------------------------------------- arc container
    U = load("arc", "unpack_bgi_arc.py")
    Q = load("qry", "query_asset_geometry.py")
    V = load("tables", "verify_tables.py")
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        full = ["SGCnfgHScene010200", "SGCnfgHScene010201", "名前._bp"]
        for packed, names in [(False, full), (True, ["alpha._bp", "名前._bp", "foo"])]:
            label = "PackFile" if packed else "ARC20"
            path = root / (label + ".arc")
            payloads = _fixture(path, names, packed)
            data, start, entries = U.read_entries(path)
            check(label + " index", (len(entries), start), (3, 16 + (32 if packed else 128)*3))
            check(label + " full names", [e[0] for e in entries], names)
            check(label + " contiguity", U.verify(data, start, entries, []), 0)
            check(label + " payload bytes", [data[start+o:start+o+n] for _,o,n in entries], payloads)
            check(label + " names in batch", [k for k,_ in M.asset_names_from_arc(path)[0]], names)
            check(label + " sizes in query", Q._archive_sizes(path), dict(zip(names, map(len, payloads))))
            dest = root / label
            count = U.extract_raw(path, dest, start, entries, ["._bp"])
            check(label + " selective extraction", (count, (dest/names[-2 if packed else -1]).read_bytes()),
                  (2, payloads[1]) if packed else (1, payloads[2]))
            path.write_bytes(data[:-1])
            check(label + " short payload refused", rejected(U.read_index, path), True)
            path.write_bytes(data[:24])
            check(label + " short index refused", rejected(U.read_index, path), True)
        _fixture(path, ["repeat", "repeat"])
        _, start, entries = U.read_index(path)
        check("duplicate stays ambiguous", Q._archive_sizes(path), {"repeat": None})
        check("duplicate cannot overwrite", rejected(U.extract_raw, path, root/"dup", start, entries, []), True)
        check("invalid path refused", rejected(U.raw_destination, root, "../outside"), True)
        (root/"sample._bp.bpd").write_text("L0000c:\n\tpushx(0x5, [1, 2, 10, 20, 30, 40]);\n"
                                           "\tgrp1_surface_create_and_blit();\n", encoding="utf-8")
        check("Toolkit ._bp.bpd file", Path(T.bpd_path(tmp, "sample._bp")).name, "sample._bp.bpd")
        check("pushx line retained", E.collect_rect_candidates(tmp, 4)[-1][1:3], (2, (10,20,30,40)))
        check("reject malformed pushx", E.pushx_values("pushx(0x4, [1, 2, 3, 4]);"), None)
        report = M._geometry_json_rows([("SGTest", 1, [((1,2,3,4), "crop", "sample:L1")])], [])
        check("adjacent name is not proof", report[0]["confidence"], "candidate")
        check("empty table refused", V.find_table("define t = [\n]\n", "t"), None)
        spec = dict(cell=[5, 6], x0=0, y0=0, xstep=7, ystep=8, count=2)
        check("missing last cell fails", V.check("t", [(0, 0)], spec, []), False)
        check("table formula", V.check("t", [(0, 0), (7, 0)], spec, []), True)
        check("overlap detected", V.check("t", [(0, 0), (7, 0)], dict(spec, cell=[8,6]), []), False)

    # ------------------------------------------------------ AOT conservation
    import contextlib
    import io
    import json
    A = load("audit", "audit_emission.py")
    with tempfile.TemporaryDirectory() as temp:
        root = Path(temp)
        bp = root / "ui.bpd"
        bp.write_text('push_string("sys_title_011");\n', encoding="utf8")
        refs, _ = M.collect_refs(temp, {"sys_title_011"})
        check("reference outside SG family", refs.get("sys_title_011"), ["ui.bpd:L1"])
        rows = Q.build_package("sys_title_011", temp, (1280, 720), 1)
        check("literal only keeps evidence", (rows[0]["confidence"], rows[0]["geometry"],
              rows[0]["evidence"][0]["line"]), ("unresolved", None, 1))

        from PIL import Image
        image_path = root / "sys_title_011.png"
        Image.new("RGB", (31, 12)).save(image_path)
        img_rows = Q.build_package("sys_title_011", temp, (1280, 720), 1, asset_dir=temp)
        check("literal image width reported", img_rows[0]["source_image"]["width"], 31)
        check("dimensions do not imply placement", img_rows[0]["geometry"], None)
        check("literal dimensions in Markdown", "31x12" in Q.markdown_report("sys_title_011", img_rows), True)
        (root / "other").mkdir()
        (root / "other" / image_path.name).write_bytes(image_path.read_bytes())
        dup = Q.build_package("sys_title_011", temp, (1280, 720), 1, asset_dir=temp)
        check("duplicate images are not silently chosen",
              ("ambiguous_image_name" in dup[0]["warnings"], "source_image" in dup[0]), (True, False))

        generated = root / "game"
        generated.mkdir()
        source = generated / "m.rpy"
        manifest = root / "commands.json"
        calls = root / "calls.json"
        receipt = root / "receipt.json"
        cli = ["--commands", str(manifest), "--calls", str(calls), "--generated", str(generated),
               "--statement", "test_cmd", "--out", str(receipt)]
        def run(text, *extra):
            source.write_text(text, encoding="utf8")
            with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
                return A.main(cli + list(extra))
        manifest.write_text(json.dumps({"cmd": [{"source":"m:f:b:1","arity":1},
                                                {"source":"m:f:b:2","arity":1}]}), encoding="utf8")
        ir = [dict(module="m", function="f", block="b", statement=i, opcode="cmd", arity=1)
              for i in (1, 2)]
        calls.write_text(json.dumps(ir), encoding="utf8")
        a = "    test_cmd ('cmd', [0], 'm:f:b:1')\n"
        b = "    test_cmd ('cmd', [x[2]], 'm:f:b:2')\n"
        check("native sites match", run(a+b), 0)
        check("static is not runtime", json.loads(receipt.read_bytes())["runtime_verified"], False)
        check("same total but different site", run(a+a), 1)
        check("arity mismatch", run(a+b.replace("[x[2]]", "[]")), 1)
        check("invalid statement", run(a+"    test_cmd broken\n"), 2)
        check("empty input", run("# none\n"), 2)
        calls.write_text(json.dumps(ir+[dict(ir[0], opcode="transfer")]), encoding="utf8")
        check("unclassified site cannot disappear", run(a+b), 1)
        check("explicit control group", run(a+b, "--control", "transfer"), 0)
        check("control remains separate", json.loads(receipt.read_bytes())[
              "control_sites_requiring_separate_audit"], {"transfer": 1})

    # ---------------------------------------------------------- overlay render
    # The renderer is deliberately separate from extraction: it must preserve
    # the exact source dimensions and write a usable evidence PNG.
    from PIL import Image
    with tempfile.TemporaryDirectory() as tmp:
        source = os.path.join(tmp, "source.png")
        target = os.path.join(tmp, "result.png")
        Image.new("RGB", (64, 36), (240, 240, 240)).save(source)
        O.render(source, "SG/Test", [{"rect": [4, 5, 20, 10]}], (64, 36), target)
        with Image.open(target) as result:
            result_size = result.size
        check("overlay renderer writes a same-size PNG", (os.path.isfile(target), result_size),
              (True, (64, 36)))
    check("overlay renderer sanitises output names", O.safe_name("SG/Test 01"), "SG_Test_01")

    # ---------------------------------------------------------- report
    print("=== bgi-renpy-porting selftest ===")
    print("fixtures: %s" % FIXTURE_DIR)
    print("")
    failures = 0
    for ok, name, got, want in RESULTS:
        if ok:
            print("  PASS  %s" % name)
            if args.verbose:
                print("        = %r" % (got,))
        else:
            failures += 1
            print("  FAIL  %s" % name)
            print("        got  %r" % (got,))
            print("        want %r" % (want,))
    print("")
    print("%d/%d passed" % (len(RESULTS) - failures, len(RESULTS)))
    return 1 if failures else 0


def _parse_rows(report_lines):
    """Pull (name, x, y) out of rendered '[record] NAME (x=..., y=...)' lines."""
    import re
    out = []
    pat = re.compile(r"\[record\]\s+(\S+)\s+\(x=(-?\d+)\s+y=(-?\d+)")
    for line in report_lines:
        m = pat.search(line)
        if m:
            out.append((m.group(1), int(m.group(2)), int(m.group(3))))
    return out


def _parse_crops(report_lines):
    """Pull (name, (x, y, w, h)) out of rendered '[crop ] NAME (x, y, w, h)' lines."""
    import re
    out = []
    pat = re.compile(r"\[crop\s*\]\s+(\S+)\s+\(\s*(-?\d+),\s*(-?\d+),\s*(-?\d+),\s*(-?\d+)\s*\)")
    for line in report_lines:
        m = pat.search(line)
        if m:
            out.append((m.group(1),
                        (int(m.group(2)), int(m.group(3)),
                         int(m.group(4)), int(m.group(5)))))
    return out


if __name__ == "__main__":
    raise SystemExit(main())
