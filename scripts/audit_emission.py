#!/usr/bin/env python3
"""Check native calls in AOT manifests against one-line Ren'Py command statements.

Handles the Gakuou/Phi schema. This is a static multiset check of source,
opcode and arity. No game code is executed. Control-flow lowering, parameter
semantics, call order, module completeness and gameplay need separate evidence.
"""
import argparse
import ast
from collections import Counter, defaultdict
import hashlib
import json
from pathlib import Path
import re
import sys


def key(loc, op, arity):
    if (not isinstance(loc, str) or not loc.strip() or not isinstance(op, str)
            or not op.strip() or type(arity) is not int or arity < 0):
        raise ValueError(f"invalid site: {(loc, op, arity)}")
    return loc, op, arity


def unique_dict(pairs):
    result = {}
    for k, value in pairs:
        if k in result:
            raise ValueError(f"repeated JSON key {k!r}")
        result[k] = value
    return result


def manifest(path, digests):
    data = path.read_bytes()
    digests[str(path)] = hashlib.sha256(data).hexdigest()
    return json.loads(data, object_pairs_hook=unique_dict)


def emitted_sites(commands):
    if not isinstance(commands, dict):
        raise ValueError("expected commands.json grouped by opcode")
    for op, sites in commands.items():
        if not isinstance(sites, list):
            raise ValueError(f"{op}: expected an array of sites")
        for site in sites:
            yield key(site["source"], op, site["arity"])


def ir_sites(calls, control, lowered):
    if not isinstance(calls, list):
        raise ValueError("expected calls.json array")
    for c in calls:
        op = c["opcode"]
        if op is None:  # module calls are accounted for separately by the project
            continue
        loc = "{module}:{function}:{block}:{statement}".format(**c)
        site = key(loc, op, c["arity"])
        if "args" in c and (not isinstance(c["args"], list) or len(c["args"]) != site[2]):
            raise ValueError(f"IR arity disagrees with arguments at {loc} {op}")
        if op in control:
            lowered[op] += 1
        else:
            yield site


def generated_sites(root, files, statement, digest, patterns):
    marker = re.compile(r"^\s*" + re.escape(statement) + r"\b")
    if not files:
        raise ValueError(f"no .rpy files under {root}")
    for path in files:
        data = path.read_bytes()
        digest.update(path.relative_to(root).as_posix().encode() + b"\0" + hashlib.sha256(data).digest())
        for number, line in enumerate(data.decode("utf-8-sig").splitlines(), 1):
            m = marker.match(line)
            if not m:
                continue
            try:
                expr = ast.parse(line[m.end():].strip(), mode="eval").body
                if not isinstance(expr, ast.Tuple) or len(expr.elts) != 3:
                    raise ValueError("expected (opcode, [args], source)")
                op, args, loc = expr.elts
                if not isinstance(args, (ast.List, ast.Tuple)) or any(
                        isinstance(a, ast.Starred) for a in args.elts):
                    raise ValueError("expected fixed-length argument list")
                site = key(ast.literal_eval(loc), ast.literal_eval(op), len(args.elts))
            except (SyntaxError, ValueError, TypeError) as error:
                raise ValueError(f"{path}:{number}: {error}") from error
            signature = tuple(arg_shape(a) for a in args.elts)
            entry = patterns[site[1]].setdefault(signature, [0, site[0]])
            entry[0] += 1
            yield site


def arg_shape(arg):
    if isinstance(arg, ast.Constant):
        if type(arg.value) is str:
            return "text" if arg.value else "empty_string"
        if type(arg.value) is int:
            return "zero" if not arg.value else "integer"
        return type(arg.value).__name__
    if isinstance(arg, ast.UnaryOp) and isinstance(arg.op, ast.USub) and isinstance(
            arg.operand, ast.Constant) and type(arg.operand.value) is int:
        return "negative_integer"
    return "expression"


def diff(expected, actual):
    def describe(delta):
        return {"count": delta.total(), "samples": [
            dict(source=loc, opcode=op, arity=n, delta=count)
            for (loc, op, n), count in sorted(delta.items())[:12]]}
    return {"missing": describe(expected - actual), "extra": describe(actual - expected)}


def audit(args):
    digests = {}
    expected = Counter(emitted_sites(manifest(args.commands, digests)))
    if not expected:
        raise ValueError("empty native command manifest")
    lowered = Counter()
    checks = {}
    if args.calls:
        original = Counter(ir_sites(manifest(args.calls, digests), set(args.control), lowered))
        if not original:
            raise ValueError("no native sites to compare after lowering")
        checks["ir_to_manifest"] = diff(original, expected)
    log = hashlib.sha256()
    patterns = defaultdict(dict)
    files = sorted(args.generated.rglob("*.rpy"))
    actual = Counter(generated_sites(args.generated, files, args.statement, log, patterns))
    if not actual:
        raise ValueError(f"no {args.statement} statements found")
    checks["manifest_to_rpy"] = diff(expected, actual)
    ok = all(not d["count"] for pair in checks.values() for d in pair.values())
    counts = Counter()
    for (_, op, arity), count in actual.items():
        counts[op, arity] += count
    return {
        "native_site_counts_match": ok, "runtime_verified": False,
        "scope": "native (source, opcode, arity) multiplicities only",
        "manifest_sha256": digests, "generated_tree_sha256": log.hexdigest(),
        "statement": args.statement, "generated_files": len(files),
        "native_calls": actual.total(), "opcodes": len(patterns),
        "control_sites_requiring_separate_audit": dict(sorted(lowered.items())) if args.calls else None,
        "checks": checks,
        "arity_counts": [{"opcode": op, "arity": n, "count": count}
                         for (op, n), count in sorted(counts.items())],
        "syntactic_patterns": {op: [{"args": signature, "count": count, "example": loc}
                                    for signature, (count, loc) in sorted(by_shape.items())]
                               for op, by_shape in sorted(patterns.items())},
    }


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--commands", type=Path, required=True, help="emission/commands.json")
    p.add_argument("--generated", type=Path, required=True, help="root of emitted .rpy files")
    p.add_argument("--statement", required=True, help="e.g. ga_command or phi_command")
    p.add_argument("--calls", type=Path, help="optional conversion/calls.json with IR sites")
    p.add_argument("--control", nargs="+", default=[], help="IR opcodes lowered to native flow, by project")
    p.add_argument("--out", type=Path, help="UTF-8 JSON report in a separate output directory")
    args = p.parse_args(argv)
    if not args.statement.isidentifier() or not args.generated.is_dir():
        p.error("a statement identifier and a generated directory are required")
    if args.control and not args.calls:
        p.error("--control requires --calls")
    if args.out and (args.out.resolve().is_relative_to(args.generated.resolve())
                     or any(f and args.out.resolve() == f.resolve() for f in (args.commands, args.calls))):
        p.error("write the report outside inputs")
    try:
        result = audit(args)
        if args.out:
            args.out.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        brief = {k: v for k, v in result.items() if k not in ("syntactic_patterns", "arity_counts")}
        print(json.dumps(brief, ensure_ascii=False, indent=2))
        return 0 if result["native_site_counts_match"] else 1
    except (KeyError, TypeError, ValueError, OSError) as exc:
        print(f"invalid input or output: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())

