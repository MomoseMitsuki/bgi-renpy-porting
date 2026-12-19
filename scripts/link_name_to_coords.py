#!/usr/bin/env python3
"""Link BGI UI *image names* to their *coordinates*.

Answers "given the UI image name, where is it?" without grep-ing numbers.

Two verified linking strategies:

  A. lexical (same file, name adjacent to geometry)
         push_string("SGCnfgSnd04%02d00");                 ; name
         pushx(0x5, [4896, 4736, 598, 193, 300, 173]);     ; dst,src,x,y,w,h
         grp1_surface_create_and_blit();
         => SGCnfgSnd040000..041000 = (598, 193, 300, 173)
     One name may own several crops (a digit atlas: 1 name -> 6 glyph rects).

  B. id-mediated (registry lives elsewhere)
         store_rel_typed_imm(0x36c, 0x2, 916);    ; x
         store_rel_typed_imm(0x368, 0x2, 303);    ; y
         store_rel_typed_imm(0x354, 0x2, 4871);   ; resource id -> SGCnfgSnd060000
         => SGCnfgSnd0600%02d at (916, 303)

A THIRD carrier exists but is NOT statically resolvable -- position vectors
(`pushx(mode,[...])` axis pairs) whose record ids are computed by a runtime loop.
See references/name-to-coord-linking.md before promising a coordinate for those.

A FOURTH carrier links full-screen state-sheet arrays that are loaded in a loop:
``NAME0..N; copystack; indexed load; create_and_blit; loop count N``.  It is
verified on JHA (1280x720 literal tails) and JHA2 (1920x1080 pushx tails).  Every
state sheet in that array owns the loop's crop table.

The loader's destination surface may be a title-specific scratch id (for
example JHA2 uses both ``0xed0`` and ``0x57d``); the linker infers it from the
immediate ``push_word`` loader argument instead of assuming one global id.

Registry sources (three registration forms):
  1. push_word(id); push_string(arc); push_string("NAME"); grp1_surface_load_from_resource();
  2. pushx(1,[base,k]); [arc]; push_string("FMT"); pushx(4,[start,step,count,pad,type]); ...
       => id base+i  ->  FMT % (start + step*i)
  3. push_base_offset(A); push_string(N1..Nk); copystack(2,k);
     push_word(id); push_string(arc); push_base_offset(A); pushx(1,[k,type]); ...
       => id+i -> Ni   (state array; e.g. 4808 -> SGCnfgSnd030100)

Runtime format families are reported separately from geometry. The detailed
family API expands both a format-batch helper (`[start,step,count]`) and a
JHA2-style `sprintf` + `concat` family, retaining resource-id order when the
surrounding field arithmetic proves it. Those ids are registration evidence,
not screen coordinates.

ASCII-only stdout; --out writes UTF-8.

Examples
  python link_name_to_coords.py --bpd-dir <bp_out> --dump-registry
  python link_name_to_coords.py --bpd-dir <bp_out> --filter SGCnfgSnd --out linked.txt
  python link_name_to_coords.py --bpd-dir <bp_out> --names SGCnfgSnd030100   # name -> id
"""

from __future__ import annotations

import argparse
import os
import re
import sys

RE_PUSHX = re.compile(r"^\s*pushx\s*\(\s*(0x[0-9a-fA-F]+|\d+)\s*(?:,\s*\[([^\]]*)\])?\s*\)\s*;?\s*$")
RE_PUSH = re.compile(r"^\s*push_(word|byte)\s*\(\s*(0x[0-9a-fA-F]+|\d+)\s*\)\s*;?\s*$")
RE_STR = re.compile(r'^\s*push_string\s*\(\s*"([^"]*)"\s*\)\s*;?\s*$')
RE_CAB = re.compile(r"^\s*grp1_surface_create_and_blit\s*\(\s*\)\s*;?\s*$")
RE_SCREATE = re.compile(r"^\s*grp1_surface_create\s*\(\s*\)\s*;?\s*$")
RE_RES = re.compile(r"^\s*grp1_surface_load_from_resource\s*\(\s*\)\s*;?\s*$")
RE_USERSCRIPT_41 = re.compile(r"^\s*userscript_41\s*\(\s*\)\s*;?\s*$")
# JHA2 names the indexed read directly; JHA's older disassembly spells the
# same indexed-array access as ``load_base_scaled_add(...); load(0x2)``.
RE_INDEXED = re.compile(r"^\s*(?:load_indexed_typed|load_base_scaled_add)\s*\(")
RE_MEMCPY = re.compile(r"^\s*memcpy\s*\(\s*\)\s*;?\s*$")
RE_COPYSTACK = re.compile(r"^\s*copystack\s*\(\s*(0x[0-9a-fA-F]+|\d+)\s*,\s*(0x[0-9a-fA-F]+|\d+)\s*\)\s*;?\s*$")

# Second field-write form:
#     push_base_offset(0x354);
#     store_rel_add_value(0x82a8, 0x2, 0);      ; writes offset 0x354 = 0
# The offset comes from the preceding push_base_offset, the value from the 3rd arg.
RE_BASEOFF = re.compile(r"^\s*push_base_offset\s*\(\s*(0x[0-9a-fA-F]+|\d+)\s*\)\s*;?\s*$")
RE_RELVAL = re.compile(
    r"^\s*store_rel_add_value\s*\(\s*(0x[0-9a-fA-F]+|\d+)\s*,\s*"
    r"(?:0x[0-9a-fA-F]+|\d+)\s*,\s*(-?(?:0x[0-9a-fA-F]+|\d+))\s*\)\s*;?\s*$"
)
RE_SPRINTF = re.compile(r"^\s*sprintf\s*\(\s*\)\s*;?\s*$")
RE_CONCAT = re.compile(r"^\s*concat\s*\(\s*\)\s*;?\s*$")
RE_CALL_BASE_REL = re.compile(r"^\s*call_base_rel\s*\(")
RE_LOAD_BASE = re.compile(
    r"^\s*load_base_typed\s*\(\s*(0x[0-9a-fA-F]+|\d+)\s*\)\s*;?\s*$")
RE_LOAD_BASE_ADD = re.compile(
    r"^\s*load_base_typed_add\s*\(\s*(0x[0-9a-fA-F]+|\d+)\s*,\s*"
    r"(-?(?:0x[0-9a-fA-F]+|\d+))\s*\)\s*;?\s*$")
RE_LABEL = re.compile(r"^(L[0-9a-fA-F]+):")
RE_LOOPBACK = re.compile(
    r"^\s*cmp_imm_jc\s*\(\s*(?:0x82|130)\s*,\s*(L[0-9a-fA-F]+)\s*,\s*(-?(?:0x[0-9a-fA-F]+|\d+))\s*\)\s*;?\s*$"
)
# Older Profile-A disassemblies spell the same back-edge as
# ``jcmp(0x82, Lloop, count)``.  Keep it separate so the `cmp_imm_jc` users
# remain readable and both encodings have an explicit test.
RE_LOOPBACK_JCMP = re.compile(
    r"^\s*jcmp\s*\(\s*(?:0x82|130)\s*,\s*(L[0-9a-fA-F]+)\s*,\s*(-?(?:0x[0-9a-fA-F]+|\d+))\s*\)\s*;?\s*$"
)
# In older JHA text the count is pushed immediately before the two-argument
# jump: ``push_byte(4); jcmp(0x82, Lloop)``.
RE_LOOPBACK_JCMP_STACK = re.compile(
    r"^\s*jcmp\s*\(\s*(?:0x82|130)\s*,\s*(L[0-9a-fA-F]+)\s*\)\s*;?\s*$"
)
RE_FIELD = re.compile(
    r"^\s*store_rel_typed_imm\s*\(\s*(0x[0-9a-fA-F]+|\d+)\s*,\s*(?:0x[0-9a-fA-F]+|\d+)\s*,"
    r"\s*(-?(?:0x[0-9a-fA-F]+|\d+))\s*\)\s*;?\s*$"
)
RE_NAME_LIKE = re.compile(r"^(?:SG|JA_|BG_|EV_)[A-Za-z0-9_%]*$")

DEFAULT_X_FIELD = 0x36C
DEFAULT_Y_FIELD = 0x368
DEFAULT_ID_FIELD = 0x354
DEFAULT_RES = (1280, 720)

# These labels are part of the machine-readable contract used by the query
# tool and by map_assets_to_coords.py.  Keep the set small and stable: a
# consumer should never have to infer certainty from prose.
CONFIDENCES = ("verified", "strong_candidate", "candidate", "unresolved")


def to_int(tok):
    tok = tok.strip()
    neg = tok.startswith("-")
    if neg:
        tok = tok[1:].strip()
    v = int(tok, 16) if tok.lower().startswith("0x") else int(tok)
    return -v if neg else v


def is_int(tok):
    return bool(re.fullmatch(r"-?(?:0x[0-9a-fA-F]+|\d+)", tok.strip()))


def read_lines(path):
    with open(path, "r", encoding="utf-8", errors="replace") as fh:
        return [l.rstrip("\n") for l in fh]


def pushx_values(line):
    """Return (mode, values, count_matches_mode)."""
    m = RE_PUSHX.match(line)
    if not m:
        return None
    mode = to_int(m.group(1))
    vals = []
    if m.group(2) is not None:
        for tok in m.group(2).split(","):
            if not is_int(tok):
                return None
            vals.append(to_int(tok))
    # pushx with mode >= 0 pushes mode+1 values
    ok = (len(vals) == mode + 1) if mode >= 0 else True
    return mode, vals, ok


def fmt_name(fmt, idx):
    # Keep the historical one-index API.  A nested runtime format is expanded
    # by ``fmt_name_values`` below; repeating the index here preserves the old
    # behaviour for callers that pass a format with more than one directive.
    count = len(re.findall(r"%0?(\d*)d", fmt))
    return fmt_name_values(fmt, [idx] * max(1, count))


def fmt_name_values(fmt, values):
    """Substitute each ``%d`` directive with the corresponding value.

    Runtime loaders in JHA2 build names in two stages, for example
    ``"SGTitle10%02d"`` followed by ``concat("%02d")``.  Treating both
    directives as one index silently collapses 40 assets into 10, so this
    helper deliberately consumes an ordered value list.
    """
    iterator = iter(values)

    def replace(match):
        try:
            value = next(iterator)
        except StopIteration:
            # Keep an unbound directive visible rather than inventing a value.
            return match.group(0)
        width = int(match.group(1) or 0)
        return str(value).zfill(width)

    return re.sub(r"%0?(\d*)d", replace, fmt)


def _format_directive_count(fmt):
    return len(re.findall(r"%0?(\d*)d", fmt or ""))


def fmt_matches(fmt, name):
    """Does `name` have the shape produced by `fmt`?

    A plain substring test fails because the format carries `%02d`:
    query 'SGMsgWnd800000' is NOT a substring of 'SGMsgWnd80%02d00'.
    Build a regex from the literal parts instead.
    """
    parts, last = [], 0
    for m in re.finditer(r"%0?(\d*)d", fmt):
        parts.append(re.escape(fmt[last:m.start()]))
        width = int(m.group(1) or 0)
        parts.append(r"\d{%d,}" % max(width, 1))
        last = m.end()
    parts.append(re.escape(fmt[last:]))
    return re.fullmatch("".join(parts), name) is not None


def bpd_files(d):
    for n in sorted(os.listdir(d)):
        if n.endswith(".bpd"):
            yield n, os.path.join(d, n)


def parse_resolution(value, default=DEFAULT_RES):
    """Parse a WxH value and return ``(width, height)``.

    The record carrier used to receive one scalar (4096), which made a
    1821x1822 field pair look valid even for a 1280x720 title.  Keep this
    helper in the shared module so every carrier uses the same interpretation.
    """
    if value is None:
        return tuple(default)
    if isinstance(value, (tuple, list)) and len(value) == 2:
        return int(value[0]), int(value[1])
    if isinstance(value, int):
        # Backwards compatibility for callers of the old API.  New callers
        # should always pass WxH.
        return value, value
    text = str(value).lower().replace(" ", "")
    parts = text.split("x")
    if len(parts) != 2:
        raise ValueError("resolution must be WxH")
    width, height = int(parts[0]), int(parts[1])
    if width <= 0 or height <= 0:
        raise ValueError("resolution must be positive")
    return width, height


# ------------------------------------------------------------------ registry


def resolve_name(events, reg, fname, at_line, rid):
    """Position-aware id -> name.

    A surface id is REUSED over time (the same slot is loaded with a different
    image later in the same file), so a global first-wins map reports the wrong
    name. The binding in effect at `at_line` is the last assignment to that id at
    or before `at_line` within the same file; fall back to the global map only if
    the file has no binding.
    """
    best = None
    for ln, i, nm in events.get(fname, ()):
        if ln > at_line:
            break
        if i == rid:
            best = nm
    if best is not None:
        return best
    return reg.get(rid)


def _runtime_loop_info(lines, sprintf_line, lookback=80, lookahead=100):
    """Find the back-edge and static outer count for a runtime name loop.

    The label immediately before ``sprintf`` is not necessarily the loop
    header: JHA2 puts a bounds check label between the header and the format
    construction.  Search all preceding labels and accept the branch whose
    target is one of them.  This keeps the count tied to actual control flow.
    """
    labels = {}
    start = max(1, sprintf_line - lookback)
    for line_no in range(start, sprintf_line + 1):
        lm = RE_LABEL.match(lines[line_no - 1])
        if lm:
            labels[lm.group(1)] = line_no

    candidates = []
    end = min(len(lines), sprintf_line + lookahead)
    for line_no in range(sprintf_line, end + 1):
        line = lines[line_no - 1]
        lb = RE_LOOPBACK.match(line) or RE_LOOPBACK_JCMP.match(line)
        count = None
        if lb:
            target, count_text = lb.group(1), lb.group(2)
            count = to_int(count_text)
        else:
            lb = RE_LOOPBACK_JCMP_STACK.match(line)
            prev = RE_PUSH.match(lines[line_no - 2]) if line_no > 1 else None
            if lb and prev:
                target = lb.group(1)
                count = to_int(prev.group(2))
            else:
                continue
        if target not in labels:
            continue
        # Prefer the closest valid loop header to the format.  Nested loops
        # are uncommon here, but this tie-break keeps the result deterministic.
        candidates.append((sprintf_line - labels[target], line_no,
                           target, count, labels[target]))
    if not candidates:
        return None
    _distance, loop_line, target, count, header_line = min(candidates)
    return {
        "label": target,
        "header_line": header_line,
        "loop_line": loop_line,
        "count": count,
    }


def _runtime_format_info(lines, sprintf_line, lookback=12, lookahead=18):
    """Recover a runtime format, including an immediate concat suffix.

    Returns the source format and the final format.  The latter is only
    extended when a percent-bearing string is consumed by a nearby ``concat``;
    unrelated later strings are never folded into the family.
    """
    base_fmt = None
    base_line = None
    for line_no in range(sprintf_line - 1, max(0, sprintf_line - lookback) - 1, -1):
        sm = RE_STR.match(lines[line_no - 1])
        if sm and "%" in sm.group(1):
            base_fmt = sm.group(1)
            base_line = line_no
            break
    if not base_fmt:
        return None

    suffix = None
    suffix_line = None
    concat_line = None
    end = min(len(lines), sprintf_line + lookahead)
    for line_no in range(sprintf_line + 1, end + 1):
        if RE_CONCAT.match(lines[line_no - 1]):
            concat_line = line_no
            break
        sm = RE_STR.match(lines[line_no - 1])
        if sm and "%" in sm.group(1):
            suffix = sm.group(1)
            suffix_line = line_no
    final_fmt = base_fmt + (suffix or "")
    return {
        "source_format": base_fmt,
        "format": final_fmt,
        "format_line": base_line,
        "suffix_format": suffix,
        "suffix_line": suffix_line,
        "concat_line": concat_line,
    }


def _runtime_index_offset(lines, format_line, sprintf_line):
    """Return an immediate add applied to the outer sprintf index, if any."""
    # The index load precedes the format string in the disassembly:
    # ``load_base_typed_add(counter, 1); push_string("NAME%02d")``.
    for line_no in range(format_line, max(0, format_line - 12), -1):
        lm = RE_LOAD_BASE_ADD.match(lines[line_no - 1])
        if lm:
            return to_int(lm.group(2)), line_no
    return 0, None


def _runtime_call_info(lines, start_line, lookahead=36):
    """Find a helper's [start, step, count] vector after a runtime format."""
    end = min(len(lines), start_line + lookahead)
    for line_no in range(start_line + 1, end + 1):
        pv = pushx_values(lines[line_no - 1])
        if not pv or len(pv[1]) != 3:
            continue
        for call_line in range(line_no + 1, min(end, line_no + 6) + 1):
            if RE_CALL_BASE_REL.match(lines[call_line - 1]):
                return {
                    "params": pv[1],
                    "params_line": line_no,
                    "call_line": call_line,
                }
    return None


def _runtime_resource_block(lines, format_line, call_info, lookback=260):
    """Infer an optional resource-id block surrounding a runtime helper call.

    JHA2 keeps the current base id in a frame field, loads it through a
    temporary address (0x8xxx), calls the batch helper, then increments the
    same field by the inner family count.  This is evidence about registration
    order, not screen geometry, so all fields returned here are explicitly
    named ``resource_*``.
    """
    if not call_info:
        return {}
    call_line = call_info["call_line"]
    load_addr = None
    for line_no in range(format_line, call_line + 1):
        lm = RE_LOAD_BASE.match(lines[line_no - 1])
        if lm:
            load_addr = to_int(lm.group(1))
    if load_addr is None:
        return {}

    # Temporary frame addresses commonly map to the low field offset by
    # subtracting 0x8000 (0x8408 -> field 0x408).  Do not guess a value when
    # that relation is absent.
    field_offset = load_addr - 0x8000 if load_addr >= 0x8000 else None
    base_id = None
    base_line = None
    start = max(1, format_line - lookback)
    if field_offset is not None:
        for line_no in range(format_line - 1, start - 1, -1):
            fm = RE_FIELD.match(lines[line_no - 1])
            if fm and to_int(fm.group(1)) == field_offset:
                base_id = to_int(fm.group(2))
                base_line = line_no
                break
    if base_id is None:
        return {}

    step = None
    step_line = None
    end = min(len(lines), call_line + 36)
    for line_no in range(call_line + 1, end + 1):
        rm = RE_RELVAL.match(lines[line_no - 1])
        prev = RE_BASEOFF.match(lines[line_no - 2]) if line_no > 1 else None
        if rm and prev and field_offset is not None and to_int(prev.group(1)) == field_offset:
            step = to_int(rm.group(2))
            step_line = line_no
            break
    result = {
        "resource_id_base": base_id,
        "resource_base_line": base_line,
        "resource_field_offset": field_offset,
        "resource_load_address": load_addr,
    }
    if step is not None:
        result.update({"resource_id_step": step, "resource_step_line": step_line})
    return result


def _expand_runtime_family(info):
    """Populate concrete names and optional resource ids for a runtime family."""
    loop = info.get("loop") or {}
    outer_count = loop.get("count")
    if outer_count is None or outer_count < 0:
        return [], []
    outer_start = info.get("outer_start", 0)
    outer_step = info.get("outer_step", 1)
    inner = info.get("inner")
    if inner and _format_directive_count(info["format"]) >= 2:
        inner_start, inner_step, inner_count = inner
    else:
        inner_start, inner_step, inner_count = 0, 1, 1
    if inner_count is None or inner_count < 0:
        return [], []

    names = []
    resource_ids = []
    resource_base = info.get("resource_id_base")
    resource_step = info.get("resource_id_step")
    for outer_i in range(outer_count):
        outer_value = outer_start + outer_step * outer_i
        for inner_i in range(inner_count):
            inner_value = inner_start + inner_step * inner_i
            names.append(fmt_name_values(info["format"], [outer_value, inner_value]))
            if resource_base is not None:
                rid = resource_base
                if resource_step is not None:
                    rid += resource_step * outer_i
                rid += inner_value - inner_start
                resource_ids.append(rid)
            else:
                resource_ids.append(None)
    return names, resource_ids


def build_registry(bpd_dir):
    """Return (reg, src, events, families).

    reg    : global first-wins id -> name  (fallback only, may be wrong)
    src    : id -> "file:Lnnn" provenance
    events : file -> ordered [(line, id, name)]  (authoritative, position-aware)
    families : [(file, line, format, start, count)] for names built by sprintf at
               RUNTIME. The NAME is not registered literally, so a name->id lookup
               for them finds nothing by design -- report them, do not fail quiet.
               The COUNT, however, IS static: it is the loop's terminating
               immediate. The per-item existence is still data-dependent (the loop
               skips numbers whose resource does not resolve).
    """
    reg, src, events, families = {}, {}, {}, []

    def note(fname, line, rid, nm):
        events.setdefault(fname, []).append((line, rid, nm))
        reg.setdefault(rid, nm)
        src.setdefault(rid, "%s:L%d" % (fname, line))

    for name, path in bpd_files(bpd_dir):
        lines = read_lines(path)
        cur_label = None
        for i, line in enumerate(lines, 1):
            lm = RE_LABEL.match(line)
            if lm:
                cur_label = lm.group(1)
            if RE_SPRINTF.match(line):
                shape = _runtime_format_info(lines, i)
                if shape and RE_NAME_LIKE.match(fmt_name(shape["format"], 0)):
                    loop = _runtime_loop_info(lines, i)
                    start_lbl = loop["label"] if loop else None
                    count = loop["count"] if loop else None
                    # Keep the legacy tuple contract, but retain the complete
                    # concatenated format so --names and format matching can
                    # enumerate JHA2's two-index families correctly.
                    families.append((name, i, shape["format"], start_lbl, count))
            if RE_RES.match(line):
                win = lines[max(0, i - 5):i - 1]
                ids = [to_int(m.group(2)) for m in (RE_PUSH.match(w) for w in win) if m]
                names = [m.group(1) for m in (RE_STR.match(w) for w in win) if m]
                if ids and names:
                    note(name, i, ids[-1], names[-1])
            pv = pushx_values(line)
            if pv and len(pv[1]) == 2:
                base, fmt, params = pv[1][0], None, None
                for j in range(i, min(i + 8, len(lines))):
                    sm = RE_STR.match(lines[j])
                    if sm and RE_NAME_LIKE.match(sm.group(1)):
                        fmt = sm.group(1)
                    p2 = pushx_values(lines[j])
                    # The parameter vector has TWO shapes in the wild:
                    #   pushx(4, [start, step, count, pad, type])   (5 values)
                    #   pushx(3, [start, step, count, pad])         (4 values)
                    # Accept both and take the first three. Requiring five silently
                    # dropped every family registered the short way (e.g.
                    # SGUsDtWnd00%02d00 at base 6144).
                    if p2 and len(p2[1]) in (4, 5):
                        params = p2[1]
                        break
                    if p2 and len(p2[1]) == 3:
                        for call_line in range(j + 2, min(len(lines), j + 6)):
                            if RE_CALL_BASE_REL.match(lines[call_line]):
                                params = p2[1]
                                break
                        if params is not None:
                            break
                if fmt and params and "%" in fmt:
                    st, step, cnt = params[0], params[1], params[2]
                    for k in range(cnt):
                        note(name, j + 1, base + k, fmt_name(fmt, st + step * k))

            # form 3: push_base_offset(A); push_string(N1..Nk); copystack(2,k);
            #         push_word(id); push_string(arc); push_base_offset(A);
            #         pushx(1,[k,type]); ... call();      => id+i -> Ni
            pm3 = RE_PUSH.match(line)
            if pm3:
                rid = to_int(pm3.group(2))
                # The array being copied is the CONTIGUOUS run of name strings
                # immediately before copystack. Do NOT take a fixed-width window:
                # it also picks up names from earlier registrations in the same file,
                # the length check then fails, and the mapping is silently lost.
                cs_at, k_cs = None, None
                for back_i in range(i - 2, max(0, i - 24) - 1, -1):
                    if back_i >= len(lines):
                        continue
                    cm = RE_COPYSTACK.match(lines[back_i])
                    if cm:
                        cs_at, k_cs = back_i, to_int(cm.group(2))
                        break
                names = []
                if cs_at is not None:
                    for back_i in range(cs_at - 1, max(0, cs_at - 40) - 1, -1):
                        sm = RE_STR.match(lines[back_i])
                        if sm and RE_NAME_LIKE.match(sm.group(1)) and "%" not in sm.group(1):
                            names.append(sm.group(1))
                            continue
                        break
                    names.reverse()
                if names and k_cs and len(names) == k_cs:
                    for j in range(i, min(i + 6, len(lines))):
                        p3 = pushx_values(lines[j])
                        if p3 and len(p3[1]) == 2 and p3[1][0] == k_cs:
                            for k in range(k_cs):
                                note(name, i, rid + k, names[k])
                            break
    return reg, src, events, families


def collect_registration_families(bpd_dir):
    """Return detailed static and runtime name-family registrations.

    ``build_registry`` intentionally keeps its historical five-item family
    tuple for callers and fixtures.  Query/report consumers need more detail,
    however: the base id, start/step/count, registration lines, and the
    concrete names produced by a static batch registration.  This companion
    API supplies that detail without changing the old return contract.

    A static family is expanded only to its declared count.  A sprintf family
    is marked ``existence_conditional`` because a runtime resource probe may
    skip individual members.
    """
    families = []
    seen = set()

    for fname, path in bpd_files(bpd_dir):
        lines = read_lines(path)
        for i, line in enumerate(lines, 1):
            pv = pushx_values(line)
            if pv and len(pv[1]) == 2:
                base, _kind = pv[1]
                fmt = None
                params = None
                fmt_line = None
                params_line = None
                batch_call_line = None
                for j in range(i, min(i + 10, len(lines) + 1)):
                    sm = RE_STR.match(lines[j - 1])
                    if sm and RE_NAME_LIKE.match(sm.group(1)) and "%" in sm.group(1):
                        fmt = sm.group(1)
                        fmt_line = j
                    p2 = pushx_values(lines[j - 1])
                    if p2 and len(p2[1]) in (4, 5):
                        params = p2[1]
                        params_line = j
                        if fmt is not None:
                            break
                    if p2 and len(p2[1]) == 3:
                        for call_line in range(j + 1, min(len(lines), j + 5) + 1):
                            if RE_CALL_BASE_REL.match(lines[call_line - 1]):
                                params = p2[1]
                                params_line = j
                                batch_call_line = call_line
                                break
                        if batch_call_line is not None and fmt is not None:
                            break
                if fmt and params and len(params) in (4, 5):
                    start, step, count = params[:3]
                    key = ("static", fname, fmt_line, fmt, base, count)
                    if key not in seen:
                        seen.add(key)
                        names = [fmt_name(fmt, start + step * k)
                                 for k in range(max(0, count))]
                        families.append({
                            "kind": "static",
                            "file": fname,
                            "registration_line": i,
                            "format_line": fmt_line,
                            "params_line": params_line,
                            "format": fmt,
                            "base_id": base,
                            "resource_id_base": base,
                            "resource_id_step": 1,
                            "resource_ids": [base + k for k in range(max(0, count))],
                            "start": start,
                            "step": step,
                            "count": count,
                            "pad": params[3] if len(params) > 3 else None,
                            "type": params[4] if len(params) > 4 else None,
                            "names": names,
                            "existence_conditional": False,
                        })
                elif fmt and params and len(params) == 3 and batch_call_line is not None:
                    start, step, count = params
                    key = ("runtime-batch", fname, fmt_line, fmt, base, count)
                    if key not in seen:
                        seen.add(key)
                        names = [fmt_name(fmt, start + step * k)
                                 for k in range(max(0, count))]
                        families.append({
                            "kind": "runtime",
                            "runtime_batch": True,
                            "file": fname,
                            "registration_line": i,
                            "format_line": fmt_line,
                            "params_line": params_line,
                            "call_line": batch_call_line,
                            "source_format": fmt,
                            "format": fmt,
                            "base_id": base,
                            "resource_id_base": base,
                            "resource_id_step": 1,
                            "resource_ids": [base + k for k in range(max(0, count))],
                            "start": start,
                            "step": step,
                            "count": count,
                            "outer_start": start,
                            "outer_step": step,
                            "inner_start": None,
                            "inner_step": None,
                            "inner_count": None,
                            "pad": None,
                            "type": None,
                            "names": names,
                            "name_count": len(names),
                            "existence_conditional": True,
                            "runtime_concat": False,
                            "registration_evidence": {
                                "format_line": fmt_line,
                                "params_line": params_line,
                                "call_line": batch_call_line,
                            },
                        })

            if RE_SPRINTF.match(line):
                shape = _runtime_format_info(lines, i)
                if not shape or not RE_NAME_LIKE.match(fmt_name(shape["format"], 0)):
                    continue
                loop = _runtime_loop_info(lines, i)
                call_info = _runtime_call_info(
                    lines, shape.get("concat_line") or i)
                resource = _runtime_resource_block(
                    lines, shape["format_line"], call_info)
                outer_start, outer_start_line = _runtime_index_offset(
                    lines, shape["format_line"], i)
                inner = None
                if call_info:
                    inner = tuple(call_info["params"][:3])
                info = dict(shape)
                info.update({
                    "loop": loop,
                    "inner": inner,
                    "outer_start": outer_start,
                    "outer_step": 1,
                    "outer_start_line": outer_start_line,
                })
                info.update(resource)
                names, resource_ids = _expand_runtime_family(info)
                start_lbl = loop["label"] if loop else None
                count = loop["count"] if loop else None
                key = ("runtime", fname, shape["format_line"],
                       shape["format"], start_lbl)
                if key not in seen:
                    seen.add(key)
                    family = {
                        "kind": "runtime",
                        "file": fname,
                        "registration_line": i,
                        "format_line": shape["format_line"],
                        "source_format": shape["source_format"],
                        "suffix_format": shape.get("suffix_format"),
                        "suffix_line": shape.get("suffix_line"),
                        "concat_line": shape.get("concat_line"),
                        "loop_line": loop["loop_line"] if loop else None,
                        "loop_header_line": loop["header_line"] if loop else None,
                        "loop_label": start_lbl,
                        "format": shape["format"],
                        "base_id": resource.get("resource_id_base"),
                        "resource_id_base": resource.get("resource_id_base"),
                        "resource_id_step": resource.get("resource_id_step"),
                        "resource_ids": resource_ids,
                        "resource_field_offset": resource.get("resource_field_offset"),
                        "resource_load_address": resource.get("resource_load_address"),
                        "start": outer_start,
                        "step": 1,
                        "count": count,
                        "outer_start": outer_start,
                        "outer_step": 1,
                        "inner_start": inner[0] if inner else None,
                        "inner_step": inner[1] if inner else None,
                        "inner_count": inner[2] if inner else None,
                        "pad": None,
                        "type": None,
                        "names": names,
                        "name_count": len(names),
                        "existence_conditional": True,
                        "runtime_concat": bool(shape.get("suffix_format")),
                        "registration_evidence": {
                            "format_line": shape["format_line"],
                            "loop_line": loop["loop_line"] if loop else None,
                            "params_line": call_info["params_line"] if call_info else None,
                            "resource_base_line": resource.get("resource_base_line"),
                            "resource_step_line": resource.get("resource_step_line"),
                        },
                    }
                    families.append(family)
    return families


def family_for_name(families, name):
    """Return static/runtime family records whose format can produce ``name``."""
    return [f for f in families if fmt_matches(f["format"], name)]


def registry_stats(bpd_dir):
    """Return immutable registry/surface counts for reports.

    Temporary surfaces created by ``grp1_surface_create`` are deliberately
    scanned separately; they must not inflate the original resource registry.
    """
    reg, _src, events, _families = build_registry(bpd_dir)
    temporary = set()
    for _fname, path in bpd_files(bpd_dir):
        lines = read_lines(path)
        for i, line in enumerate(lines):
            pv = pushx_values(line)
            nxt = lines[i + 1] if i + 1 < len(lines) else ""
            if pv and len(pv[1]) in (3, 4) and RE_SCREATE.match(nxt):
                temporary.add(pv[1][0])
    return {
        "resource_registry_ids": len(reg),
        "temporary_surface_ids": len(temporary),
        "historical_bindings": sum(len(v) for v in events.values()),
        # `reg` is intentionally first-wins for compatibility, so it omits
        # later names when a resource id is reused.  The census should count
        # names across the complete historical binding stream instead.
        "unique_names": len({nm for bindings in events.values()
                              for _line, _rid, nm in bindings}),
        "temporary_surface_id_values": sorted(temporary),
    }


# ------------------------------------------------------------------ linking


def make_filter(want):
    """Build a predicate from a comma-separated filter string.

    `--filter a,b` used to be treated as one substring, so the second term matched
    nothing and was silently ignored. Split on commas; any term matching is enough.
    """
    if not want:
        return None
    terms = [t.strip() for t in str(want).split(",") if t.strip()]
    if not terms:
        return None

    def keep(nm):
        if nm is None:
            return False
        return any(t in nm for t in terms)

    return keep


def crop_tail_before_call(lines, call_at):
    """Return (src, x, y, w, h), if the immediate tail is a crop rect.

    JHA emits a run of literal pushes ending ``src, x, y, w, h``.  Its
    1080p successor packs the same tail as ``pushx(4,[src,x,y,w,h])``;
    some titles also put the destination into the vector, making six values.
    The destination is not needed to attribute a sheet's hotspots.
    """
    if call_at <= 0:
        return None
    pv = pushx_values(lines[call_at - 1])
    if pv and pv[2]:
        vals = pv[1]
        if len(vals) == 6:
            return tuple(vals[1:])
        if len(vals) == 5:
            return tuple(vals)

    vals = []
    j = call_at - 1
    while j >= 0:
        pm = RE_PUSH.match(lines[j])
        if not pm:
            break
        vals.append(to_int(pm.group(2)))
        j -= 1
    vals.reverse()
    if len(vals) >= 5:
        return tuple(vals[-5:])
    return None


def loader_target_surface(lines, loader_at, lookback=24):
    """Infer the destination surface passed to userscript_41().

    The common form is ``push_word(SCRATCH); push_string(arc); ...;
    userscript_41()``.  Restrict the search to the current loader stanza and
    require an archive string after the candidate so an unrelated literal id
    from an earlier operation cannot become a source surface by accident.
    """
    begin = max(0, loader_at - lookback)
    for j in range(loader_at - 1, begin - 1, -1):
        pm = RE_PUSH.match(lines[j])
        if not pm or pm.group(1) != "word":
            continue
        between = lines[j + 1:loader_at]
        if any(RE_STR.match(line) and ".arc" in RE_STR.match(line).group(1)
               for line in between):
            return to_int(pm.group(2))
    return None


def collect_state_array_loop_crops(bpd_dir, res=DEFAULT_RES, want=None):
    """Link full-screen state sheets to every crop made in their load loop.

    Verified independently on JHA (literal-push, 1280x720) and JHA2
    (pushx crop tails, 1920x1080):

      push_string(NAME0..NAMEN); copystack(2, N+1)
      ...
    Lloop: load_indexed_typed(...); userscript_41();
           crop scratch surface 0xed0 several times
      cmp_imm_jc(0x82, Lloop, N+1)

    All names in the state array own the same crop table.  This is deliberately
    stricter than lexical anchoring: without the loop bound and indexed load,
    a nearby string array is only a candidate, not an attribution.
    """
    keep = make_filter(want)
    rows = []
    default_scratch = 0xED0

    for fname, path in bpd_files(bpd_dir):
        lines = read_lines(path)
        for at, line in enumerate(lines):
            cm = RE_COPYSTACK.match(line)
            if not cm:
                continue
            count = to_int(cm.group(2))
            if count < 2:
                continue

            names = []
            j = at - 1
            while j >= 0:
                sm = RE_STR.match(lines[j])
                if not (sm and RE_NAME_LIKE.match(sm.group(1)) and "%" not in sm.group(1)):
                    break
                names.append(sm.group(1))
                j -= 1
            names.reverse()
            if len(names) != count:
                continue

            # The loop label must be local to the freshly built state array.
            start_at = None
            label = None
            for j in range(at + 1, min(len(lines), at + 16)):
                lm = RE_LABEL.match(lines[j])
                if lm:
                    start_at, label = j, lm.group(1)
                    break
            if start_at is None:
                continue

            end_at = None
            for j in range(start_at + 1, min(len(lines), start_at + 700)):
                lb = RE_LOOPBACK.match(lines[j]) or RE_LOOPBACK_JCMP.match(lines[j])
                if lb and lb.group(1) == label and to_int(lb.group(2)) == count:
                    end_at = j
                    break
                lb = RE_LOOPBACK_JCMP_STACK.match(lines[j])
                prev = RE_PUSH.match(lines[j - 1]) if j > 0 else None
                if (lb and prev and lb.group(1) == label and
                        to_int(prev.group(2)) == count):
                    end_at = j
                    break
            if end_at is None:
                continue

            # A matching count alone is insufficient: require that the loop
            # actually indexes a value and feeds it to the standard resource loader.
            loader_at = next((j for j in range(start_at, end_at + 1)
                              if RE_USERSCRIPT_41.match(lines[j])), None)
            if loader_at is None:
                continue
            if not any(RE_INDEXED.match(lines[j]) for j in range(start_at, loader_at + 1)):
                continue
            scratch = loader_target_surface(lines, loader_at)
            if scratch is None:
                scratch = default_scratch

            tails = []
            for j in range(loader_at + 1, end_at):
                if not RE_CAB.match(lines[j]):
                    continue
                tail = crop_tail_before_call(lines, j)
                if tail is None:
                    continue
                src, x, y, w, h = tail
                if src != scratch:
                    continue
                if not (0 <= x < res[0] and 0 <= y < res[1] and
                        0 < w <= res[0] and 0 < h <= res[1]):
                    continue
                if (w, h) == res:
                    continue
                tails.append((j + 1, (x, y, w, h)))
            if not tails:
                continue

            for nm in names:
                if keep is None or keep(nm):
                    for lineno, rect in tails:
                        rows.append((fname, nm, lineno, rect, start_at + 1, end_at + 1))
    # Some JHA2 functions keep several aliases of the same state array for
    # different consumers, then use only one alias in the loop.  They produce
    # byte-for-byte identical evidence rows; collapse exact duplicates so a
    # 12-button bar is not reported as 36 buttons.  Keep the first source line
    # as the provenance anchor.
    unique = []
    seen = set()
    for row in rows:
        if row in seen:
            continue
        seen.add(row)
        unique.append(row)
    return unique


def collect_position_vector_candidates(bpd_dir, reg, events,
                                       res=DEFAULT_RES, want=None,
                                       min_values=3, pair_gap=12):
    """Collect the finite, observable position-vector shape.

    This is intentionally not a general data-flow solver.  It handles the
    shape already observed in LOVEPICAL-POPPY: adjacent equal-length X/Y
    vectors, a nearby resource-id field, and a nearby loop bound.  Names are
    assigned only when the vector's resource id belongs to a static registration
    family of the same length; otherwise the row remains ``candidate``.
    Zeroes stay in the returned slot array so an empty slot cannot shift every
    following name.
    """
    width, height = parse_resolution(res)
    kf = make_filter(want)
    registrations = collect_registration_families(bpd_dir)
    results = []

    for fname, path in bpd_files(bpd_dir):
        lines = read_lines(path)
        vectors = []
        for i, line in enumerate(lines, 1):
            pv = pushx_values(line)
            if not pv or not pv[2] or len(pv[1]) < min_values:
                continue
            vals = pv[1]
            if any(v < 0 for v in vals):
                continue
            vectors.append((i, vals))

        for index in range(len(vectors) - 1):
            line_x, xs = vectors[index]
            line_y, ys = vectors[index + 1]
            if len(xs) != len(ys) or len(xs) < min_values:
                continue
            if line_y - line_x > pair_gap:
                continue
            if not (all(0 <= x < width for x in xs) and
                    all(0 <= y < height for y in ys)):
                continue
            x_flat = len(set(xs)) == 1
            y_flat = len(set(ys)) == 1
            if x_flat and y_flat:
                # Uniform vectors are generally flags/sizes, not a position
                # table.  Keep the query focused on changing grids/rows.
                continue

            id_hits = []
            for j in range(max(1, line_x - 24), min(len(lines), line_y + 25) + 1):
                fm = RE_FIELD.match(lines[j - 1])
                if fm and to_int(fm.group(1)) in (DEFAULT_ID_FIELD, 0x2a4, 0x354):
                    rid = to_int(fm.group(2))
                    nm = resolve_name(events, reg, fname, j, rid)
                    if nm:
                        id_hits.append((j, rid, nm))
            loop_bound = None
            loop_line = None
            for j in range(line_y, min(len(lines), line_y + 90) + 1):
                lb = RE_LOOPBACK.match(lines[j - 1]) or RE_LOOPBACK_JCMP.match(lines[j - 1])
                if lb:
                    loop_bound = to_int(lb.group(2))
                    loop_line = j
                    break
            anchor = id_hits[-1] if id_hits else None
            base_offsets = []
            for vector_line in (line_x, line_y):
                previous = lines[vector_line - 2] if vector_line >= 2 else ""
                bm = RE_BASEOFF.match(previous)
                base_offsets.append(to_int(bm.group(1)) if bm else None)
            family = None
            if anchor:
                matching = [f for f in registrations
                            if f["kind"] == "static" and
                            f["base_id"] is not None and
                            f["base_id"] <= anchor[1] < f["base_id"] + max(1, f["count"])]
                if matching:
                    family = min(matching, key=lambda f: abs(f["base_id"] - anchor[1]))

            names = []
            confidence = "candidate"
            warnings = ["slot_order_association"]
            if family and len(family["names"]) == len(xs):
                names = family["names"][:]
                confidence = "strong_candidate"
                warnings = ["slot_order_association", "cross_file_or_loop_consumer"]
            elif anchor:
                names = [anchor[2]]
            if kf and not any(kf(nm) for nm in names):
                continue

            # In the observed profiles the first vector is x.  Keep that
            # ordering as the default, but call out the inference when the
            # pair is not the easy flat-vs-stepping shape.  The query package
            # exposes both raw vectors so a model can overturn it locally.
            axis_x, axis_y = xs, ys
            if x_flat != y_flat:
                warnings.append("axis_inferred_from_flat_vector")
            else:
                warnings.append("axis_order_requires_consumer_check")
            slots = []
            for slot, (x, y) in enumerate(zip(axis_x, axis_y)):
                slot_name = names[slot] if slot < len(names) else None
                slots.append({
                    "slot": slot,
                    "name": slot_name,
                    "geometry": {"x": x, "y": y},
                    "empty": x == 0 and y == 0,
                })
            results.append({
                "file": fname,
                "resolved_name": anchor[2] if anchor else None,
                "resource_ids": [anchor[1]] if anchor else [],
                "geometry": None,
                "coordinate_kind": "screen_position",
                "carrier": "position_vectors",
                "confidence": confidence,
                "evidence": [
                    {"file": fname, "line": line_x, "role": "x/y vector pair"},
                    {"file": fname, "line": line_y, "role": "x/y vector pair"},
                    {"file": fname, "line": loop_line, "role": "consumer loop bound"}
                    if loop_line else
                    {"file": fname, "line": line_y, "role": "vector consumer not closed"},
                ],
                "warnings": warnings,
                "next_actions": [
                    "confirm slot order and consumer base address",
                    "keep zero entries as empty slots",
                ],
                "vector_lines": [line_x, line_y],
                "vector_base_offsets": base_offsets,
                "loop_bound": loop_bound,
                "slot_count": len(xs),
                "slots": slots,
                "registration_family": family,
            })
    return results


def link(bpd_dir, reg, events, xf, yf, idf, res, want, out):
    keep = make_filter(want)
    if keep is None:
        def keep(nm):
            return nm is not None

    for name, path in bpd_files(bpd_dir):
        lines = read_lines(path)
        rows = []
        anchor, anchor_line = None, 0
        fld = {}
        warn = []

        for i, line in enumerate(lines, 1):
            sm = RE_STR.match(line)
            if sm:
                s = sm.group(1)
                if RE_NAME_LIKE.match(s):
                    anchor, anchor_line = s, i
                continue

            if RE_MEMCPY.match(line):
                fld = {}
                continue

            fm = RE_FIELD.match(line)
            if fm:
                off, val = to_int(fm.group(1)), to_int(fm.group(2))
                if off in (xf, yf, idf):
                    if fld and i - fld.get("_last", i) > 12:
                        fld = {}
                    fld[off] = val
                    fld["_last"] = i
                    if xf in fld and yf in fld and idf in fld:
                        rid = fld[idf]
                        rows.append(("field", resolve_name(events, reg, name, i, rid),
                                     i, (fld[xf], fld[yf], None, None), rid, None, None))
                        fld = {}
                continue

            pv = pushx_values(line)
            vals = None
            if pv:
                vals = pv[1]
                if not pv[2]:
                    warn.append("L%d pushx(mode=%#x) has %d values but mode implies %d"
                                % (i, pv[0], len(pv[1]), pv[0] + 1))
                    continue
            pm = RE_PUSH.match(line)
            if pm:
                vals = [to_int(pm.group(2))]
            if vals is None:
                continue

            nxt = lines[i].strip() if i < len(lines) else ""

            if len(vals) == 6 and RE_CAB.match(nxt):
                dst, srcid, x, y, w, h = vals
                if (w, h) == res:
                    continue          # full-screen copy, not a hitbox
                nm = anchor if (anchor and i - anchor_line <= 30) else None
                rows.append(("crop", nm, i, (x, y, w, h), srcid, dst, anchor_line))
                continue

            if len(vals) == 4 and RE_SCREATE.match(nxt):
                # This is a temporary surface, not a resource-registry
                # binding.  Do not mutate ``reg``: report statistics must keep
                # real registry ids separate from surfaces created while
                # composing a crop.
                continue

        rows = [r for r in rows
                if keep(r[1]) or (want is None and r[1] is None)]
        if not rows and not warn:
            continue
        out.append("")
        out.append("### FILE %s" % name)
        for wmsg in warn:
            out.append("  [WARN ] %s" % wmsg)
        for kind, nm, lineno, rect, extra, dst, aline in rows:
            if kind == "crop":
                x, y, w, h = rect
                out.append("  [crop ] %-30s (%4d, %4d, %4d, %4d)  src=%-6s dst=%-6s L%d"
                           % (nm or "?", x, y, w, h, extra, dst, lineno))
                if nm and aline:
                    out.append("           name L%d -> crop L%d (gap %d)" % (aline, lineno, lineno - aline))
            else:
                x, y = rect[0], rect[1]
                out.append("  [field] %-30s (x=%-5s y=%-5s)  id=%-6s L%d"
                           % (nm if nm else ("<id %s unresolved>" % extra), x, y, extra, lineno))


def is_resolvable(events, reg, fname, at_line, rid):
    return resolve_name(events, reg, fname, at_line, rid) is not None


def _record_pair_reasons(x, y, width, height, events, reg, fname, at_line,
                         common_sizes=()):
    """Return hard rejection reasons for a putative record coordinate pair."""
    reasons = []
    if not (0 <= x < width):
        reasons.append("x_out_of_bounds")
    if not (0 <= y < height):
        reasons.append("y_out_of_bounds")
    if is_resolvable(events, reg, fname, at_line, x):
        reasons.append("x_is_registry_id")
    if is_resolvable(events, reg, fname, at_line, y):
        reasons.append("y_is_registry_id")
    # Small pairs are overwhelmingly flags, key codes, or dimensions in the
    # field-store profile.  Keep the explicit 0/1 empty-slot convention usable,
    # but reject the 8..32 range that produced the observed (14,15) false hit.
    if 8 <= x <= 32 and 8 <= y <= 32:
        reasons.append("small_integer_pair")
    if 0 <= x <= 7 or 0 <= y <= 7:
        reasons.append("flag_or_empty_value")
    if (x, y) == (width, height) or (x, y) in set(common_sizes):
        reasons.append("dimension_pair")
    return reasons


def collect_record_links(bpd_dir, reg, events, want=None, max_gap=40,
                         res=DEFAULT_RES):
    """Collect record-carrier evidence as structured dictionaries.

    A row is only eligible for ``verified`` when the record has a concrete
    consumer boundary (currently ``memcpy``) or a resolved state-id cluster.
    Rows with multiple coordinate pairs stay ``candidate`` and carry the
    ``ambiguous_record`` warning.  Clearly invalid pairs are omitted rather
    than promoted to geometry; query_asset_geometry.py can still show the
    surrounding field writes as unresolved evidence.
    """
    width, height = parse_resolution(res)
    common_sizes = {
        (320, 240), (640, 480), (800, 600), (854, 480), (960, 540),
        (1024, 768), (1280, 720), (1366, 768), (1600, 900), (1920, 1080),
        (2048, 2048), (4096, 4096),
    }
    kf = make_filter(want)
    results = []

    def keep(nm):
        return nm is not None and (kf is None or kf(nm))

    for name, path in bpd_files(bpd_dir):
        lines = read_lines(path)
        rec, last = [], 0
        pend_off = None

        def emit(current, at, boundary_line=None):
            if len(current) < 4:
                return

            resolved = []
            for ln, off, val in sorted(current, key=lambda r: -r[1]):
                candidate = resolve_name(events, reg, name, at, val)
                if candidate:
                    resolved.append({"line": ln, "offset": off,
                                     "resource_id": val, "name": candidate})
            if not resolved:
                return
            primary = resolved[0]["name"]
            if not keep(primary):
                return

            pairs = []
            rejected = []
            for k in range(len(current) - 1):
                l1, o1, v1 = current[k]
                _l2, o2, v2 = current[k + 1]
                if o2 >= o1:
                    continue
                reasons = _record_pair_reasons(
                    v1, v2, width, height, events, reg, name, at,
                    common_sizes,
                )
                if reasons:
                    rejected.append({"line": l1, "x": v1, "y": v2,
                                     "reasons": reasons})
                    continue
                pairs.append({"line": l1, "x": v1, "y": v2,
                              "x_offset": o1, "y_offset": o2})

            if not pairs:
                return

            has_memcpy = bool(boundary_line)
            state_names = []
            resource_ids = []
            for item in resolved:
                if item["name"] not in state_names:
                    state_names.append(item["name"])
                if item["resource_id"] not in resource_ids:
                    resource_ids.append(item["resource_id"])

            warnings = []
            if len(pairs) > 1:
                warnings.append("ambiguous_record")
            if rejected:
                warnings.append("nearby_pairs_rejected")
            if len(resolved) < 2:
                warnings.append("single_resolved_state_id")
            if has_memcpy or len(resolved) >= 2:
                confidence = "verified"
            else:
                confidence = "candidate"
            if len(pairs) > 1:
                confidence = "candidate"

            for pair in pairs:
                results.append({
                    "file": name,
                    "resolved_name": primary,
                    "resource_ids": resource_ids,
                    "state_names": state_names,
                    "geometry": {"x": pair["x"], "y": pair["y"]},
                    "coordinate_kind": "screen_position",
                    "carrier": "record_fields",
                    "confidence": confidence,
                    "evidence": [
                        {"file": name, "line": pair["line"],
                         "role": "x/y record fields"},
                        {"file": name, "line": boundary_line,
                         "role": "record consumer"} if boundary_line else
                        {"file": name, "line": resolved[0]["line"],
                         "role": "resolved state/resource id"},
                    ],
                    "warnings": warnings[:],
                    "rejected_pairs": rejected,
                    "record_start": current[0][0],
                    "record_end": at,
                    "x_offset": pair["x_offset"],
                    "y_offset": pair["y_offset"],
                })

        for i, line in enumerate(lines, 1):
            fm = RE_FIELD.match(line)
            if fm:
                if rec and i - last > max_gap:
                    emit(rec, last)
                    rec = []
                rec.append((i, to_int(fm.group(1)), to_int(fm.group(2))))
                last = i
                pend_off = None
                continue
            bo = RE_BASEOFF.match(line)
            if bo:
                pend_off = to_int(bo.group(1))
                continue
            rv = RE_RELVAL.match(line)
            if rv and pend_off is not None:
                if rec and i - last > max_gap:
                    emit(rec, last)
                    rec = []
                rec.append((i, pend_off, to_int(rv.group(2))))
                last = i
                pend_off = None
                continue
            if RE_MEMCPY.match(line):
                emit(rec, i, i)
                rec = []
                continue
            if RE_STR.match(line):
                if rec and i - last > max_gap:
                    emit(rec, last)
                    rec = []
        emit(rec, last)
    return results


def link_records(bpd_dir, reg, events, want, out, max_gap=40,
                 res=DEFAULT_RES):
    """Render record-carrier evidence while preserving its confidence level."""
    rows = collect_record_links(bpd_dir, reg, events, want, max_gap, res)
    by_file = {}
    for row in rows:
        by_file.setdefault(row["file"], []).append(row)
    total = 0
    for name in sorted(by_file):
        out.append("")
        out.append("### FILE %s  (records: x/y pairs + state-id cluster)" % name)
        for row in by_file[name]:
            total += 1
            nm = row["resolved_name"] or "<no resolving id>"
            x, y = row["geometry"]["x"], row["geometry"]["y"]
            tag = "" if len(row["warnings"]) == 0 else "  warnings=" + ",".join(row["warnings"])
            if len(row.get("state_names", [])) > 1:
                tag += "  state_group=" + ",".join(row["state_names"])
            out.append("  [record] %-30s (x=%-5s y=%-5s)  x@%-6s confidence=%s%s"
                       % (nm, x, y, hex(row["x_offset"]),
                          row["confidence"], tag))
    out.append("")
    out.append("records linked: %d" % total)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--bpd-dir", required=True)
    ap.add_argument("--dump-registry", action="store_true")
    ap.add_argument("--filter", help="only report names containing this substring")
    ap.add_argument("--x-field", default=hex(DEFAULT_X_FIELD))
    ap.add_argument("--y-field", default=hex(DEFAULT_Y_FIELD))
    ap.add_argument("--id-field", default=hex(DEFAULT_ID_FIELD))
    ap.add_argument("--resolution", default="%dx%d" % DEFAULT_RES)
    ap.add_argument("--names", help="look up ids for name(s), comma separated, then exit")
    ap.add_argument("--records", action="store_true",
                    help="scan record-field carrier; emits verified/candidate rows with rejection warnings")
    ap.add_argument("--out")
    args = ap.parse_args(argv)

    if not os.path.isdir(args.bpd_dir):
        print("error: --bpd-dir not a directory: %s" % args.bpd_dir)
        return 2
    try:
        rw, rh = parse_resolution(args.resolution)
    except ValueError:
        print("error: --resolution must be WxH")
        return 2

    if not any(bpd_files(args.bpd_dir)):
        ap.error("no .bpd files directly inside the input directory")
    reg, src, events, families = build_registry(args.bpd_dir)
    detailed_families = collect_registration_families(args.bpd_dir)
    out = []

    def all_bindings():
        for fname in sorted(events):
            for ln, rid, nm in events[fname]:
                yield fname, ln, rid, nm

    def emit_families():
        runtime_families = [f for f in detailed_families if f.get("kind") == "runtime"]
        if not runtime_families:
            return
        out.append("")
        out.append("=== RUNTIME/FORMAT name families (expanded; not screen geometry) ===")
        out.append("Names produced by sprintf/concat or a format batch are listed in")
        out.append("execution order.  A resource id is an index/registration fact;")
        out.append("it is not a screen coordinate.  Runtime families remain existence-conditional.")
        for family in runtime_families:
            fmt = family.get("format") or "<unknown>"
            fname = family.get("file") or "?"
            line = family.get("format_line") or family.get("registration_line") or 0
            names = family.get("names") or []
            ids = family.get("resource_ids") or []
            count = family.get("count")
            out.append("  %-34s %s:L%d  names=%d outer_count=%s" %
                       (fmt, fname, line, len(names), count if count is not None else "?"))
            if family.get("source_format") and family.get("source_format") != fmt:
                out.append("      source=%s + %s" %
                           (family.get("source_format"), family.get("suffix_format")))
            if names:
                for index, name in enumerate(names):
                    rid = ids[index] if index < len(ids) else None
                    out.append("      %-8s %s" %
                               (str(rid) if rid is not None else "?", name))

    if args.names:
        pats = [p.strip() for p in args.names.split(",") if p.strip()]
        bindings = list(all_bindings())
        out.append("=== name -> id (all bindings; an id may be reused, so file:line matters) ===")
        for p in pats:
            hits = [(f, ln, rid, nm) for (f, ln, rid, nm) in bindings if p in nm]
            out.append("  %-34s %d hit(s)" % (p, len(hits)))
            for f, ln, rid, nm in hits[:40]:
                out.append("      %-8d %-34s %s:L%d" % (rid, nm, f, ln))
            if not hits:
                fam = [x for x in detailed_families
                       if x.get("kind") == "runtime" and
                       (fmt_matches(x.get("format", ""), p) or
                        p in (x.get("names") or []))]
                for family in fam:
                    fmt = family.get("format")
                    fname = family.get("file")
                    line = family.get("format_line") or family.get("registration_line")
                    names = family.get("names") or []
                    ids = family.get("resource_ids") or []
                    if p in names:
                        at = names.index(p)
                        rid = ids[at] if at < len(ids) else None
                        out.append("      RUNTIME-GENERATED: %s -> resource id %s"
                                   % (p, rid if rid is not None else "unknown"))
                        out.append("         format %r at %s:L%d; index %d/%d"
                                   % (fmt, fname, line, at, len(names)))
                    else:
                        count = len(names) or family.get("count")
                        out.append("      RUNTIME-GENERATED: format %r at %s:L%d  (%s names)"
                                   % (fmt, fname, line, count if count is not None else "count unknown"))
                if fam:
                    out.append("      -> no literal registration; the NAME is runtime data")
                    out.append("         the COUNT is static; per-item existence is not")
            elif any(fmt_matches(x[2], p) for x in families):
                out.append("      note: a runtime family also matches this prefix")
        out.append("")
        out.append("runtime-generated/format families in this title: %d" %
                   sum(1 for f in detailed_families if f.get("kind") == "runtime"))
    elif args.dump_registry:
        bindings = list(all_bindings())
        stats = registry_stats(args.bpd_dir)
        out.append("=== registry census ===")
        out.append("resource_registry_ids: %d" % stats["resource_registry_ids"])
        out.append("temporary_surface_ids: %d" % stats["temporary_surface_ids"])
        out.append("historical_bindings: %d" % stats["historical_bindings"])
        out.append("unique_names: %d" % stats["unique_names"])
        out.append("")
        out.append("=== id -> name (all %d historical bindings) ===" % len(bindings))
        out.append("NOTE: an id can be REUSED over time; the binding that matters is the")
        out.append("      last one before the use site IN THE SAME FILE.")
        for f, ln, rid, nm in sorted(bindings, key=lambda b: (b[2], b[0], b[1])):
            out.append("  %-8d %-34s %s:L%d" % (rid, nm, f, ln))
        emit_families()
    else:
        out.append("=== name -> coordinate ===")
        out.append("registry: %d ids;  fields x=%s y=%s id=%s;  resolution %dx%d"
                   % (len(reg), args.x_field, args.y_field, args.id_field, rw, rh))
        out.append("NOTE: field offsets and the resolution are PER-TITLE and must be verified")
        out.append("      behaviourally (which value steps vs stays constant).")
        out.append("NOTE: carriers are reported separately: sheet-crop, fixed-field,")
        out.append("      state-array loop, record-field, position-vector, and runtime-generated.")
        out.append("      Only verified rows are safe for an authoritative asset map;")
        out.append("      candidate/strong_candidate rows require consumer or slot review.")
        link(args.bpd_dir, reg, events, to_int(args.x_field), to_int(args.y_field),
             to_int(args.id_field), (rw, rh), args.filter, out)
        loop_rows = collect_state_array_loop_crops(args.bpd_dir, (rw, rh), args.filter)
        if loop_rows:
            current = None
            for fname, nm, lineno, rect, start, end in loop_rows:
                if fname != current:
                    out.append("")
                    out.append("### FILE %s  (state-array load loops)" % fname)
                    current = fname
                x, y, w, h = rect
                out.append("  [loop ] %-30s (%4d, %4d, %4d, %4d)  L%d..L%d  crop L%d"
                           % (nm, x, y, w, h, start, end, lineno))
            out.append("")
            out.append("state-array loop rows: %d" % len(loop_rows))
        if args.records:
            link_records(args.bpd_dir, reg, events, args.filter, out, res=(rw, rh))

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
