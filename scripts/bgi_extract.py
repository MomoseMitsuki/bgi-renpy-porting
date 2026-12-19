"""Offline, read-only BGI port indexing. Never import or evaluate a game module."""
from __future__ import annotations

import ast
import collections
import fnmatch
import hashlib
import json
import re
import textwrap
from pathlib import Path


def require(condition, message):
    if not condition:
        raise ValueError(str(message))


def digest(content):
    return hashlib.sha256(content).hexdigest()


def load(path):
    return json.loads(Path(path).read_text("utf-8-sig"))


def path_at(root, relative):
    p = Path(relative)
    return p if p.is_absolute() else Path(root) / p


def resolve(ref, root):
    path, line = ref.rsplit("#", 1)
    return path_at(root, path), int(line)


def distinct(seq):
    return list(dict.fromkeys(seq))


def new_item(kind, key, source, *, arity=None, status="实现分支"):
    return dict(kind=kind, key=key, source=source, status=status,
                aliases=[], arity=arity, signature="", calls=0, observed={},
                effect="", tags=[], evidence=[], trace=[], differences=[])


def direct_name(node):
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        prefix = direct_name(node.value)
        return (prefix + "." if prefix else "") + node.attr
    return ""


def branches(func):
    """First source condition for the opcode, including nested catalog dispatch."""
    for node in sorted((x for x in ast.walk(func) if isinstance(x, ast.If)),key=lambda x:x.lineno):
        if isinstance(node.test, ast.Compare) and direct_name(node.test.left) in ("op", "opcode"):
            for c in ast.walk(node.test.comparators[0]):
                if isinstance(c, ast.Constant) and re.fullmatch(r"f_[0-9a-f]{3,}", str(c.value)):
                    yield c.value, node


def inspect_body(item, nodes, param):
    """Only source facts. A syntactic callee may depend on an unexecuted branch."""
    unpack, trace, writes = [], [], []
    skip = {"getattr", "hasattr", "isinstance", "bool", "int", "len", "max", "min", "float",
            "str", "dict", "list", "set", "tuple", "enumerate", "zip", "abs", "range", "type",
            "ValueError", "KeyError", "RuntimeError", "TypeError", "Exception", "round",
            "b.mapping", "b.sequence", "core.string", "core.signed", "index", "bounded",
            "check_range", "control", "slot", "duration", "super", "sum", "any", "all",
            "sorted", "format", "print", "repr", "UnsupportedCommand", "unsupported"}
    for stmt in nodes:
        for n in ast.walk(stmt):
            if isinstance(n, ast.Assign):
                t = n.targets[0]
                if (isinstance(t, (ast.Tuple, ast.List)) and isinstance(n.value, ast.Name)
                        and n.value.id == param and all(isinstance(z, ast.Name) for z in t.elts)):
                    unpack.append([z.id for z in t.elts])
                if isinstance(t, ast.Subscript) and isinstance(t.slice, ast.Constant) and \
                        direct_name(t.value) in ("s", "state", "store") and isinstance(t.slice.value, str):
                    writes.append(t.slice.value)
                if isinstance(t, ast.Attribute) and direct_name(t.value) in ("store", "persistent"):
                    writes.append(direct_name(t))
            if isinstance(n, ast.Call):
                name = direct_name(n.func)
                if name and name not in skip and name.rpartition(".")[2] not in (
                        "get", "pop", "append", "items", "values", "format", "lower", "startswith",
                        "setdefault", "endswith", "replace", "update", "strip", "join", "copy", "extend"):
                    trace.append((n.lineno, name))
    item["trace"] = distinct(n for _, n in sorted(trace))[:16]
    if writes:
        item["writes"] = distinct(writes)[:12]
    if unpack:
        # The list may have been normalized by pop/slicing before unpacking.
        item["unpack"] = distinct(", ".join(names) for names in unpack)[:4]


class Snapshot:
    def __init__(self, profile):
        self.p = profile
        self.root = Path(profile["root"])
        self.game = self.root / profile.get("game", "game")
        self.files = {}
        self.items = {}
        self.metrics = {}
        self.seen = collections.defaultdict(collections.Counter)
        self.sites = {}
        self.overrides = []
        self.labels = {}
        self.exports = collections.defaultdict(list)
        self.orig_sources = {}
        self._bytes = {}
        self._paths = {}

    def rel(self, path):
        path = Path(path)
        try:
            return path.relative_to(self.root).as_posix()
        except ValueError:
            return path.as_posix()

    def read(self, path, encoding="utf-8-sig"):
        path = Path(path)
        key = self.rel(path)
        if key not in self._bytes:
            content = path.read_bytes()
            self._bytes[key] = content
            self.files[key] = digest(content)
        return self._bytes[key].decode(encoding)

    def read_json(self, path):
        return json.loads(self.read(path))

    def ref(self, path, line):
        require(int(line) > 0, path)
        if path not in self._paths:
            self._paths[path] = self.rel(path)
        return self._paths[path] + "#" + str(line)

    def file_set(self, globs):
        files = {path for pat in globs for path in self.game.glob(pat)
                 if path.is_file() and not any(fnmatch.fnmatch(path.name, g)
                   or fnmatch.fnmatch(path.relative_to(self.game).as_posix(), g)
                   for g in self.p.get("exclude", ()))}
        require(files, f"没有匹配的输入 {self.game} {globs}")
        return sorted(files)

    def record(self, item):
        identity = item["kind"] + "/" + item["key"]
        require(identity not in self.items, f"重复记录 {identity}")
        self.items[identity] = item

    def see(self, name, arity, ref):
        self.seen[name][arity] += 1
        self.sites.setdefault((name, arity), ref)

    def apply_calls(self, item, name):
        modes = self.seen[name]
        item["observed"] = {str(n): modes[n] for n in sorted(modes)}
        item["calls"] = sum(modes.values())
        if modes:
            item["examples"] = {str(n): self.sites[name, n] for n in sorted(modes)}
            if item["arity"] is not None and set(modes) != {item["arity"]}:
                item["warning"] = "观测与声明参数数不同，查可选参数和预处理"
        else:
            item["uncalled"] = True

    def prototype_map(self):
        path = self.root / "build/contracts/source_definitions.json"
        if not path.exists():
            return {}
        proto = {}
        doc = self.read_json(path)
        for a in doc["external_functions"]:
            for alias in a["aliases"]:
                proto[alias] = a["prototype"]
        for filename, info in doc["files"].items():
            for a in info.get("user_functions", []):
                head = a["prototype"].split("(")[0].split()[-1].lstrip("*")
                proto[Path(filename).stem.lower() + "." + head] = a["prototype"]
        return proto

    def source_declarations(self):
        if not self.p.get("original"):
            return
        src = Path(self.p["original"])
        bss = src / "Include/BSS.h"
        for ln, line in enumerate(self.read(bss, "cp932").splitlines(), 1):
            m = re.match(r"\s*@SystemCall\s+0x([0-9a-fA-F]+)\b", line)
            if m:
                self.orig_sources["f_%03x" % int(m[1], 16)] = self.ref(bss, ln)
        for p in sorted(src.glob("*.bsc")):
            if p.stem.lower() not in self.modules:
                continue
            for ln, line in enumerate(self.read(p, "cp932").splitlines(), 1):
                m = re.match(r"^(?:(?:static|extern|public)\s+)?[\w*]+[\s*]+([a-zA-Z_]\w*)\s*\(", line)
                if m and m[1] in self.modules[p.stem.lower()]["functions"]:
                    self.orig_sources[p.stem.lower() + "." + m[1]] = self.ref(p, ln)

    def aot(self):
        self.modules = self.read_json(self.root/"reports/conversion/modules.json")
        names = self.read_json(self.root/"reports/conversion/native_commands.json")
        declared = self.prototype_map()
        self.source_declarations()
        files = self.file_set(["generated/*.rpy"])
        prefix = self.p["prefix"]
        # The execution order here is the project's family precedence.
        dispatch = {}
        for part in self.p["dispatch"]:
            path = self.root / part
            tree = ast.parse(self.read(path), filename=str(path))
            tables = [ast.literal_eval(n.value) for n in tree.body if isinstance(n, ast.Assign)
                      and direct_name(n.targets[0]) == "ARITY"]
            require(len(tables) == 1, f"ARITY {path}")
            fn = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "execute")
            locations = {}
            for key, branch in branches(fn):
                locations.setdefault(key, branch)
            for op, n in tables[0].items():
                if op not in locations:
                    raise ValueError(f"未找到分派分支 {part} {op}")
                branch = locations[op]
                if op in dispatch:
                    dispatch[op]["evidence"].append(["后备分支", self.ref(path, branch.lineno)])
                    continue
                item = new_item("native", op, self.ref(path, branch.lineno), arity=n)
                inspect_body(item, branch.body, "a")
                dispatch[op] = item
        inv = self.root / "reports/runtime/command_inventory.json"
        details = {d["opcode"]: d for d in self.read_json(inv)["commands"]} if inv.exists() else {}
        old = self.root / "reports/runtime/commands.json"
        archive = self.read_json(old) if old.exists() else {}
        emit = self.root / "tools/emit.py"
        emitter = self.read(emit).splitlines()
        for op in ("f_0f0", "f_0f3", "f_0f4", "f_0f5"):
            if op not in names:
                continue
            line = next(i for i, t in enumerate(emitter, 1) if "if target in (" in t and op in t)
            sizes = names[op]["arities"]
            item = new_item("control", op, self.ref(emit, line),
                            arity=sizes[0] if len(sizes) == 1 else None, status="原生控制流")
            item["calls"] = names[op]["count"]
            item["basis"] = "转换清单"
            item["observed"] = {str(k): item["calls"] if len(sizes) == 1 else None for k in sizes}
            item["effect"] = {"f_0f0":"调用脚本，保留返回位置", "f_0f3":"转移脚本，不返回原位置",
                              "f_0f4":"当前脚本返回", "f_0f5":"按本作空闲条件决定是否返回"}[op]
            dispatch[op] = item
        for name, item in dispatch.items():
            d = details.get(name, {})
            aliases = names.get(name, {}).get("names", []) + [d.get("name", "")]
            if name in declared:
                item["signature"] = declared[name]
                aliases.append(declared[name].split("(")[0].split()[-1].lstrip("*"))
            if name in self.orig_sources:
                item["evidence"].append(["原声明", self.orig_sources[name]])
            item["aliases"] = distinct(a for a in aliases if a and a != name)
            bp = archive.get(name, {}).get("original") or {}
            if bp.get("handler") and bp.get("source"):
                item["bp_label"] = Path(bp["source"]).name + " " + bp["handler"]
                original = self.root/bp["source"]
                if original.is_file():
                    self.read(original)
                    if self.files[self.rel(original)] == bp.get("source_sha256"):
                        item["evidence"].append(["BP", self.ref(original, bp["handler_line"])])
            if item.get("unpack") and item.get("arity") is not None:
                item["unpack"] = [s for s in item["unpack"] if len(s.split(", ")) == item["arity"]]
            if d.get("family"):
                item["family"] = d["family"]
            if d:
                item["modes"] = [[v["index"]+1, v["dynamic_sites"], v["distinct_literal_values"]]
                                 for v in d.get("argument_modes", ())]
            self.record(item)
        # The older command inventory often has stale line numbers. Read actual sources.
        self.aot_scripts(files, prefix, declared, dispatch)
        for name, item in dispatch.items():
            if item["kind"] == "control":
                continue
            self.apply_calls(item, name)
            require(item["calls"] == names.get(name, {}).get("count", 0), f"{name} 调用数偏离转换清单")
            require("warning" not in item, f"{name} 参数数量与分派不符")
            if item.get("uncalled"):
                item["status"] = "已有分支，未见本作直接调用"
        active = sum(int(i["calls"] > 0) for i in dispatch.values() if i["kind"] == "native")
        require(active == self.p.get("expected", active), f"命令基线变化 {active}，复核后更新 expected")
        require(set(names) <= set(dispatch), f"未定位 {set(names)-set(dispatch)}")
        self.metrics.update(active_native=active, modules=len(files))

    def aot_scripts(self, files, prefix, declared, dispatch):
        """Join the current generated entry and optional IR type facts by module and name."""
        enter = re.compile(r"\$ "+prefix+r"_enter\('([^']+)', '([^']+)', \w+_args, (\d+)\)")
        labels, funcs, edges = {}, {}, collections.defaultdict(list)
        label_sites = collections.defaultdict(list)
        for path in files:
            mod = path.stem.lower()
            current = None
            label = ""
            local = self.modules[mod]["functions"]
            ir = self.root / ("build/converted/ir/" + mod + ".json")
            typed = {}
            if any(k != "main" for k in local) and ir.exists():
                typed = {x["name"]: x for x in self.read_json(ir)["functions"]}
            lines = self.read(path).splitlines()
            for ln, line in enumerate(lines, 1):
                line = line.strip()
                if line.startswith("label "):
                    label = line[6:].split("(")[0].rstrip(":")
                elif line.startswith("$ "+prefix+"_enter"):
                    m = enter.fullmatch(line)
                    require(m and m[1] == mod, self.ref(path, ln))
                    fn = ast.literal_eval("'" + m[2] + "'")
                    current = None if fn == "main" else mod + "." + fn
                    if current:
                        n = int(m[3])
                        t = local[fn]
                        require(n == (t["arity"] if isinstance(t, dict) else t), f"入口参数变化 {current}")
                        item = new_item("function", current, self.ref(path, ln), arity=n, status="已生成库函数")
                        item["aliases"] = [fn]
                        if current in self.orig_sources:
                            item["evidence"].append(["原实现", self.orig_sources[current]])
                        q = typed.get(fn)
                        if current in declared:
                            item["signature"] = declared[current]
                        elif q:
                            require(q["arg_count"] == n, current)
                            types = q.get("param_types") or ["?"] * n
                            params = [f"{kind} {arg}" for kind, arg in zip(types, q["params"])]
                            if len(params) == n:
                                item["signature"] = q["return_type"] + " " + fn + "(" + ", ".join(params) + ")"
                                item["signature_basis"] = "转换 IR 推断"
                        labels[label] = current
                        funcs[current] = item
                        self.record(item)
                elif line.startswith(prefix+"_command "):
                    expr = ast.parse(line.split(" ", 1)[1], mode="eval").body
                    op, args, _ = expr.elts
                    name = ast.literal_eval(op)
                    require(name in dispatch, f"未注册 {name}")
                    self.see(name, len(args.elts), self.ref(path, ln))
                    if current:
                        edges[current].append(name)
                elif line.startswith("call "+prefix+"_") and "(" in line:
                    dest = line[5:].split("(", 1)[0]
                    label_sites[dest].append(self.ref(path, ln))
                    if current:
                        edges[current].append(dest)
        for dest, name in labels.items():
            sites = label_sites[dest]
            item = funcs[name]
            item["calls"] = len(sites)
            item["basis"] = "直接 call 标签"
            if sites:
                item["examples"] = {"call":sites[0]}
            item["trace"] = distinct(labels.get(x, x) for x in edges[name])
        expected = {m+"."+f for m, v in self.modules.items() for f in v["functions"] if f != "main"}
        require(expected == set(funcs), f"库入口差异 {expected ^ set(funcs)}")

    def read_calls(self):
        statement = re.compile(r"^bgi\s+([\w:]+)\s*(.*)$")
        for p in self.file_set(self.p["calls"]):
            for ln, line in enumerate(self.read(p).splitlines(), 1):
                s = line.strip()
                if s.startswith("bgi "):
                    m = statement.fullmatch(s)
                    require(m, self.ref(p, ln))
                    name = m[1]
                    args = ast.parse(m[2] or "[]", mode="eval").body
                elif s.startswith("$ bgi_dispatch("):
                    c = ast.parse(s[2:], mode="eval").body
                    name = ast.literal_eval(c.args[0])
                    args = c.args[1]
                else:
                    continue
                require(isinstance(args, (ast.List, ast.Tuple)) and not any(
                        isinstance(a, ast.Starred) for a in args.elts), self.ref(p, ln))
                self.see(name, len(args.elts), self.ref(p, ln))

    def python_blocks(self):
        """Parse only top-level init blocks. No imports, init code or scripts are executed."""
        header = re.compile(r"^init(?:\s+(-?\d+))?\s+python(?:\s+hide)?:\s*(?:#.*)?$")
        blocks = []
        for path in self.file_set(self.p["scripts"]):
            lines = self.read(path).splitlines()
            for i, line in enumerate(lines):
                m = header.match(line)
                if not m:
                    continue
                j = i+1
                while j < len(lines) and (not lines[j].strip() or lines[j][:1].isspace() or
                                           lines[j].startswith("#")):
                    j += 1
                body = textwrap.dedent("\n".join(x if not x.startswith("#") else "" for x in lines[i+1:j]))
                if not body.strip():
                    continue
                try:
                    tree = ast.parse(body, filename=str(path))
                except SyntaxError as exc:
                    raise ValueError(f"init 解析失败 {path}:{i+1+exc.lineno} {exc.msg}") from exc
                blocks.append((int(m[1] or 0), path, i, ast.increment_lineno(tree, i+1)))
        return sorted(blocks, key=lambda b:(b[0],b[1].as_posix(),b[2]))

    def named(self):
        self.read_calls()
        funcs = {}
        for priority, path, i, tree in self.python_blocks():
            for node in tree.body:
                if not isinstance(node, ast.FunctionDef):
                    continue
                key = node.name
                params = [n.arg for n in node.args.args]
                if key in self.seen or key.startswith("f_") or (
                    key.startswith("_") and not key.startswith("_bgi_") and params == ["params"]):
                    funcs[key] = (path, node)
        internal, first = collections.defaultdict(collections.Counter), {}
        for otherpath, caller in funcs.values():
            for sub in ast.walk(caller):
                if isinstance(sub, ast.Call) and direct_name(sub.func) in funcs and sub.args and isinstance(sub.args[0],ast.List):
                    if not any(isinstance(el, ast.Starred) for el in sub.args[0].elts):
                        callee = direct_name(sub.func)
                        internal[callee][len(sub.args[0].elts)] += 1
                        first.setdefault(callee, self.ref(otherpath, sub.lineno))
        for name, (path, node) in sorted(funcs.items()):
            item = new_item("handler", name, self.ref(path, node.lineno), status="具名处理函数")
            if internal[name]:
                item["internal"] = dict(sorted(internal[name].items()))
                item["internal_example"] = first[name]
            inspect_body(item, node.body, "params")
            self.apply_calls(item, name)
            if not node.args.args and not node.args.vararg:
                item["arity"] = 0
            elif len(item.get("unpack", [])) == 1:
                size = len(item["unpack"][0].split(", "))
                mutated = any((isinstance(t, ast.Call) and direct_name(t.func).startswith("params."))
                              or (isinstance(t, ast.Assign) and direct_name(t.targets[0]) == "params")
                              for t in ast.walk(node))
                if not mutated and (not self.seen[name] or set(self.seen[name]) == {size}):
                    item["arity"] = size
                    item["signature"] = name + "(" + item["unpack"][0] + ")"
                    item["signature_basis"] = "处理函数解包"
            if not node.body or all(isinstance(t, (ast.Pass,ast.Return)) and
                       (not isinstance(t, ast.Return) or t.value is None or isinstance(t.value, ast.Constant))
                       for t in node.body):
                item["status"] = "空分支或固定返回，待复核"
                item["warning"] = "不能视作完整实现"
            if any(isinstance(c, ast.Call) and direct_name(c.func) == "_bgi_visual_debt" for c in ast.walk(node)):
                item["warning"] = "含 _bgi_visual_debt 路径，需查对应参数"
            self.record(item)
        missing = set(self.seen)-set(funcs)
        require(not missing, f"未定位具名处理函数 {missing}")
        self.metrics["called_handlers"] = sum(bool(v) for v in self.seen.values())

    def read_exports(self):
        if not self.p.get("exports"):
            return
        path = self.root / self.p["exports"]
        for module, definitions in self.read_json(path).items():
            origin = self.root / "reports/phase1_inventory/disassembly/data01000" / (module+".bsd")
            if not origin.is_file():
                raise ValueError(f"缺少导出来源 {origin}")
            for n, line in enumerate(self.read(origin).splitlines(), 1):
                m = re.match(r'^#export "([^"]+)" (\d+)', line)
                if m and m[1] in definitions:
                    self.exports[m[1]].append((module, definitions[m[1]]["arity"], self.ref(origin, n)))
            require(len(definitions) == sum(m == module for v in self.exports.values()
                                           for m, _, _ in v), f"导出数不符 {module}")

    def handlers(self):
        self.read_calls()
        self.read_exports()
        contracts = collections.defaultdict(set)
        for pat in ("bgi_*contracts.json", "bgi_*functions.json"):
            for path in self.game.glob(pat):
                d = self.read_json(path)
                for key, val in d.get("contracts", d).items():
                    if isinstance(val, dict) and isinstance(val.get("arity"), int):
                        contracts[key].add(val["arity"])
        blocks = self.python_blocks()
        functions, chains = {}, collections.defaultdict(list)
        def add(key, value, priority, path, stmt, binding):
            title = direct_name(value)
            ref = self.ref(path, value.lineno)
            inner = value
            if isinstance(value, ast.Call):
                title = direct_name(value.func)
                require(title and title in functions, f"未解析注册工厂 {ref}")
            if title:
                require(title in functions, f"未定位注册函数 {title} {ref}")
                impl, inner = functions[title]
                ref = self.ref(impl, inner.lineno)
            elif isinstance(value,ast.Lambda):
                title = "lambda"
            else:
                raise ValueError(f"需要审查的动态注册 {ref}")
            holder = {}
            inspect_body(holder, inner.body if isinstance(inner, ast.FunctionDef) else [inner.body], "params")
            record = dict(init=priority, register=self.ref(path, stmt.lineno),
                          source=ref, handler=title)
            if binding:
                record["binding"] = binding
            chains[key].append((record, holder))

        def visit(nodes, priority, path, env):
            for st in nodes:
                start = self.ref(path, st.lineno)
                if isinstance(st, ast.FunctionDef):
                    functions[st.name] = (path, st)
                elif isinstance(st, ast.For) and any(isinstance(v, ast.Subscript) and
                           direct_name(v.value) == "bgi_handlers" and isinstance(v.ctx, ast.Store)
                           for v in ast.walk(st)):
                    for args in ast.literal_eval(st.iter):
                        keys = [a.id for a in st.target.elts] if isinstance(st.target,ast.Tuple) else [st.target.id]
                        vals = list(args) if isinstance(st.target,ast.Tuple) else [args]
                        require(len(keys)==len(vals), start)
                        visit(st.body, priority, path, dict(zip(keys,vals)))
                elif isinstance(st, ast.Assign) and isinstance(st.targets[0], ast.Subscript) and \
                        direct_name(st.targets[0].value)=="bgi_handlers":
                    key = st.targets[0].slice
                    key = env[key.id] if isinstance(key,ast.Name) else ast.literal_eval(key)
                    add(key, st.value, priority, path, st, env)
                elif isinstance(st, ast.Expr) and isinstance(st.value, ast.Call) and \
                        direct_name(st.value.func) == "bgi_handlers.update":
                    d = st.value.args[0]
                    require(isinstance(d, ast.Dict), start)
                    for k, v in zip(d.keys, d.values):
                        add(ast.literal_eval(k), v, priority, path, k, env)
                elif isinstance(st, ast.Assign) and direct_name(st.targets[0]) == "bgi_handlers":
                    require(isinstance(st.value, ast.Dict) and not chains, start)
                    for k, v in zip(st.value.keys, st.value.values):
                        add(ast.literal_eval(k), v, priority, path, k, env)
                elif any((isinstance(x,ast.Subscript) and direct_name(x.value)=="bgi_handlers"
                          and isinstance(x.ctx,ast.Store)) or (isinstance(x,ast.Call) and
                          direct_name(x.func)=="bgi_handlers.update") for x in ast.walk(st)):
                    raise ValueError(f"未解析注册语句 {start}")
        for prio, path, offset, tree in blocks:
            visit(tree.body, prio, path, {})
        missing = set(self.seen) - set(chains)
        require(not missing, f"未解析动态注册 {missing}")
        for name, chain in sorted(chains.items()):
            facts = [r for r, _ in chain]
            item = new_item("handler", name, facts[-1]["source"], status="注册表处理函数")
            item["chain"] = facts
            item["trace"] = distinct(a for _, h in reversed(chain) for a in h["trace"])[:24]
            names = distinct(a for _, h in reversed(chain) for a in h.get("unpack", []))
            if names:
                item["unpack"] = names[:4]
            sizes = contracts.get(name, set())
            if len(sizes) == 1:
                item["arity"] = next(iter(sizes))
                item["signature_basis"] = "工程合同"
            elif sizes:
                item["warning"] = f"工程合同存在多种长度 {sorted(sizes)}"
            self.apply_calls(item, name)
            for m, a, loc in self.exports.get(name, []):
                item["aliases"].append(m+"."+name)
                item["evidence"].append([f"同名原导出 {m}，{a} 项", loc])
                if item["arity"] is not None and item["arity"] != a:
                    item["warning"] = "同名导出与移植入口长度不同"
            for rec in facts:
                target, line = resolve(rec["source"], self.root)
                for folder in self.p.get("templates", []):
                    candidate = self.root/folder/target.name
                    if candidate.is_file() and self.read(candidate).splitlines() == self.read(target).splitlines():
                        rec["template"] = self.ref(candidate,line)
                        break
            self.record(item)
        for name, defs in self.exports.items():
            if name not in chains:
                for mod, size, ref in defs:
                    item = new_item("export", mod+"."+name, ref, arity=size, status="仅原导出，未按此名注册")
                    item["aliases"] = [name]
                    self.record(item)
        self.metrics.update(called_handlers=sum(bool(v) for v in self.seen.values()),
                            registrations=sum(len(v) for v in chains.values()),
                            overridden=sum(len(v)>1 for v in chains.values()))
