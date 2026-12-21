"""Inspect the local BGI knowledge base or refresh selected project snapshots."""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from datetime import date
import json
import os
from pathlib import Path
import re
import sys
import tempfile

from bgi_extract import (Snapshot, digest, distinct, load, new_item, path_at,
                         require, resolve)

KB = Path(__file__).resolve().parents[1] / "assets/bgi-kb"
GROUPS = {
 "立绘":r"bustshot|^_+([cmfdlsqv]?bs|(?:draw|move|shift|fade)bs)(?:_|$)|bserase|_bs_",
 "精灵":r"sprite|spr(?:_|$)|_spr",
 "背景":r"background|(?:draw|fade|play|waittofinish|quake|takeover|preset|scroll|rotate|enlarge|shake)bg(?!m|v)|_bg(?!m|v)",
 "文字 对话框":r"message|window|text|kana|ruby|font|printmessage|history",
 "音乐 BGM":r"bgm|music", "音效 SE":r"(?:play|delay|fade|stop|finish|changevolumeof|stream)se\b|sse\b",
 "语音":r"voice|bgv", "存档 读档":r"save|load(?!value)|userdata|checkpoint|recollect",
 "控制流":r"callscript|jumpscript|executionofscript|workflow|flowchart",
 "鉴赏 解锁":r"thumbnail|catalog|replay|usagecondition|unlock|viewer|gallery|omake",
 "自动播放":r"auto", "快进":r"skip", "预约 队列":r"schedul|plan|_p$|enqueue|commit|reserve",
 "等待":r"wait|pause", "选择 分支":r"select|choice|swipe|slash",
 "手势":r"gesture|rubbing|stretch|clicking|swipe|slash",
 "特效":r"film|blur|quake|shaking|shake|effect|rain|particle|gradation|wave|waver|flash|spin|ripple",
 "场景":r"scene", "全局标志":r"globalflag|\b_setgf\b", "局部标志":r"localflag|\b_setlf\b",
 "遮罩":r"mask", "影片":r"movie|video|staffroll", "TIPS":r"tips", "剧情路线":r"route|scenario",
 "缩放":r"zoom|enlarge|magnification", "坐标":r"position|coordinate|origin", "透明度":r"transparency|opacity",
 "移动":r"move|motion|scroll", "图像":r"bitmap|image", "字符串":r"strings?|strcpy",
 "工作区":r"work|_setgw|_setlw", "淡入淡出":r"fade|dissolve", "显示 绘制":r"draw|show|display",
}
KINDS = {"native":"原生命令", "handler":"处理函数", "function":"库函数",
         "control":"控制流", "export":"原导出", "separator":"分隔项", "empty":"空入口"}
HIDDEN = {"export", "separator","empty"}
ADAPTERS = {"named", "handlers", "aot", "manual", "grace", "moka"}


def compact(obj):
    return json.dumps(obj, ensure_ascii=False, separators=(",",":"), sort_keys=True)


def atomic(path, data):
    path.parent.mkdir(exist_ok=True, parents=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, prefix=".kb-", delete=False) as tmp:
        tmp.write(data.encode("utf-8"))
        name = tmp.name
    try:
        os.replace(name, path)
    finally:
        Path(name).unlink(missing_ok=True)


def config(kb):
    result = {}
    for p in load(kb/"profiles.json"):
        k = p["id"]
        require(re.fullmatch("[a-z][a-z0-9_-]*", k) and k not in result, f"项目 id 无效或重复 {k}")
        require(p["adapter"] in ADAPTERS and Path(p["root"]).is_absolute(), k)
        require(p.get("version_source") or p.get("version_exe") or not p.get("engine"), f"{k} 引擎版本缺来源")
        if "openbgi" in p:
            ref = p["openbgi"]
            require(p.get("version_source") and p.get("engine") and not p.get("version_exe")
                    and isinstance(ref,dict) and ref.get("executable") and ref.get("product")
                    and re.fullmatch(r"https://github\.com/Cytlan/openbgi/blob/[0-9a-f]{40}/"
                                     r"docs/(?:dev/)?versions\.md#L[1-9]\d*",ref.get("url") or ""),
                    f"{k} 需要 OpenBGI 样本、版本表位置及固定提交链接")
        require(bool(p.get("bp_engine")) == bool(p.get("bp_source")), f"{k} BP 版本或来源缺失")
        result[k] = p
    return result


def manual(index, kb):
    """Minimal import for ports with other dispatch conventions, data only."""
    for row in load(kb/"manual"/(index.p["id"]+".json")):
        require(row["kind"] in KINDS and row.get("effect") and row.get("source"), row)
        p, n = resolve(row["source"], index.root)
        index.read(p)
        item = new_item(row["kind"], row["key"], index.ref(p,n), arity=row.get("arity"),
                        status=row.get("status","人工录入"))
        for field in ("aliases","effect","trace","signature","tags","evidence","warning","contrast"):
            if field in row:
                item[field] = row[field]
        index.record(item)


def enrich_phi(index):
    source = index.root/"reports/reuse/semantic_review.json"
    history = index.root/"reports/reuse/SEMANTICS.md"
    refs = {}
    for n, line in enumerate(index.read(history).splitlines(),1):
        m = re.match(r"^\| .(f_[a-f0-9]+).\s*\|", line)
        if m:
            refs[m[1]] = index.ref(history,n)
    rows = index.read_json(source)["rows"]
    for row in rows:
        op = row["opcode"]
        hit = index.items["native/"+op]
        hit["review"] = row["review"]
        hit["assessment"] = row["assessment"]
        hit["evidence"].append(["历史复查",refs[op]])
        bp = row.get("original_bp",{})
        if bp.get("file"):
            path = Path(bp["file"])
            hit["bp_label"] = path.name+" "+bp["label"]
            if path.is_file() and bp.get("line"):
                lines = index.read(path).splitlines()
                if 0 < bp["line"] <= len(lines) and bp["label"] in lines[bp["line"]-1]:
                    hit["evidence"].append(["BP",index.ref(path,bp["line"])])
    index.metrics["past_reviews"] = len(rows)


def tokens(item):
    """Equivalence for retrieval only. No transitive version inheritance."""
    result = []
    for alias in [item["key"]] + item["aliases"]:
        alias = alias.rsplit("::",1)[-1].rsplit(".",1)[-1].casefold()
        if alias.startswith("f_") and not re.fullmatch(r"f_[0-9a-f]{3,}", alias):
            alias = alias[2:]
        if alias:
            result.append(alias)
    return distinct(result)


def decorate(item, annotation, topic):
    if "SEPALATER" in item["key"]:
        item["kind"] = "separator"
        item["status"] = "分隔项，不作为实现"
    if annotation:
        if annotation.get("empty"):
            item["kind"] = "empty"
            item["status"] = "空入口，清理后返回"
        if "signature" in annotation:
            if item["signature"]:
                item["declaration"] = item["signature"]
            item["signature"] = annotation["signature"]
            item["signature_basis"] = "人工核对字段"
        if "arity" in annotation:
            n = annotation["arity"]
            require(item["arity"] in (None,n), f"标注长度过期 {item['key']}")
            item["arity"] = n
        for field in ("effect","contrast","warning"):
            if field in annotation:
                item[field] = annotation[field]
        item["evidence"].extend(annotation.get("links",[]))
        item["tags"].extend(annotation.get("tags",[]))
        item["annotated"] = True
    if topic and not item["effect"]:
        item["effect"] = topic
        item["topic_only"] = True
    if item.get("signature") and not item.get("signature_basis"):
        item["signature_basis"] = "本作声明"
    if item["kind"] in HIDDEN:
        item["effect"] = item["status"]
    elif not item["effect"]:
        if item.get("writes"):
            item["effect"] = "写入 " + "、".join(item["writes"][:4])
        elif item["trace"]:
            item["effect"] = "调用 " + "、".join(item["trace"][:3])
        else:
            item["effect"] = "用途需核对实现"
        item["static_only"] = True
    key = item["key"].rsplit(".",1)[-1]
    text = " ".join([key]+item["aliases"]+item["trace"]+item.get("writes",[]))
    item["tags"] = distinct(item["tags"]+[tag for tag,rule in GROUPS.items() if re.search(rule,text,re.I)])
    item["match"] = tokens(item)
    return item


def references(it):
    yield it["source"]
    for label, ref in it["evidence"]:
        yield ref
    for ref in it.get("examples",{}).values():
        yield ref
    if it.get("internal_example"):
        yield it["internal_example"]
    for record in it.get("chain",[]):
        for key in ("register","source","template"):
            if record.get(key):
                yield record[key]


def read_version(index):
    p = index.p
    vs, ln = resolve(p["version_source"],index.root)
    lines = index.read(vs).splitlines()
    require(1 <= ln <= len(lines), f"{p['id']} 版本来源行号无效")
    line = lines[ln-1]
    ref = p.get("openbgi")
    if ref:
        # Compare the build column exactly. Several builds can share one profile.
        cells = [v.strip().strip("`") for v in line.strip().strip("|").split("|")]
        require(len(cells)>=5 and cells[:2]==[ref["executable"],ref["product"]]
                and cells[3]==p["engine"] and (not ref.get("compat") or cells[4]==ref["compat"]),
                f"{p['id']} OpenBGI 样本或构建不匹配")
    else:
        require(p["engine"] in line,f"{p['id']} 版本来源变化")


def attach_openbgi(kb, p, old):
    """Add a version citation to an unchanged snapshot without re-reading game files."""
    validate(old)
    before = old["profile"]
    fields = {"engine","version_note","version_source","openbgi"}
    unversioned = not any(before.get(k) for k in ("engine","version_source","version_exe","openbgi"))
    require(p.get("openbgi") and (unversioned or before == p),
            "仅能给无版本的快照补充 OpenBGI 样本，已有版本请核对后完整重建")
    require({k:v for k,v in before.items() if k not in fields} ==
            {k:v for k,v in p.items() if k not in fields}
            and old["inputs"]==inputs(kb,before), "配置、标注或命令已变化，请完整重建")
    index = Snapshot(p)
    read_version(index)
    files = old["files"].copy()
    for name,sha in index.files.items():
        require(name not in files or files[name]==sha, f"旧来源已变化，请完整重建 {name}")
        files[name] = sha
    return dict(old,profile=p,files=files,revision=digest(compact(files).encode())[:12],
                inputs=inputs(kb,p))


def collect(kb, p, old):
    index = Snapshot(p)
    if p["adapter"]=="manual":
        manual(index,kb)
    elif p["adapter"] in {"grace","moka"}:
        from bgi_extra_ports import grace, moka
        {"grace":grace,"moka":moka}[p["adapter"]](index)
    else:
        getattr(index,p["adapter"])()
    if p["id"]=="phi":
        enrich_phi(index)
    annotations = load(kb/"annotations.json").get(p["id"],{})
    topics = load(kb/"topics.json")
    unused = set(annotations)
    items = []
    before = {(i["kind"],i["key"]):i for i in old.get("items",[])}
    for identity, item in sorted(index.items.items()):
        key = identity if identity in annotations else item["key"]
        note = annotations.get(key)
        unused.discard(key)
        decorate(item,note,topics["topics"].get(key) if p["id"] in topics["projects"] else None)
        if item.get("static_only") and item["kind"]=="function" and p["id"] in topics["projects"]:
            names = [annotations.get(k,{}).get("effect",topics["topics"].get(k,"")).split("。")[0]
                     for k in item["trace"] if k.startswith("f_")]
            actions = distinct(s for s in names if s)
            if actions:
                item["effect"] = "直接调用涉及 " + "、".join(actions[:5])
        for loc in references(item):
            path, line = resolve(loc, index.root)
            if index.rel(path) not in index.files:
                index.read(path)
        if note:
            previous = before.get((item["kind"],item["key"]))
            linked = item["evidence"] if p["adapter"] in {"grace","moka"} else note.get("links",[])
            fingerprint = digest(compact([note,[(ref, index.files[ref.rsplit("#",1)[0]])
                                         for ref in [item["source"]]+[a[1] for a in linked]]]).encode())
            item["note_revision"] = digest(compact(note).encode())
            item["checked_revision"] = fingerprint
            if previous and previous.get("note_revision")==item["note_revision"] and (
                    previous.get("checked_revision")!=fingerprint or previous.get("pending")):
                item["pending"] = True
        items.append(item)
    require(not unused, f"标注指向已消失的入口 {sorted(unused)}")
    require(items, "空索引")
    if p.get("version_source"):
        read_version(index)
    if p.get("version_exe"):
        exe = index.root / p["version_exe"]
        blob = exe.read_bytes()
        marker = ("Version : "+p["engine"]+" - Compatibility : ").encode("utf-16le")
        require(blob.count(marker)==1,f"{p['id']} EXE 版本来源变化")
        index.files[index.rel(exe)] = digest(blob)
        index.metrics["version_offset"] = blob.index(marker)
    if p.get("bp_source"):
        path, ln = resolve(p["bp_source"],index.root)
        require(p["bp_engine"] in index.read(path).splitlines()[ln-1],f"{p['id']} BP 解析配置变化")
    index.metrics.update(entries=len(items),kinds=dict(Counter(i["kind"] for i in items)),
                         references=sum(i["kind"] not in HIDDEN for i in items),
                         annotated=sum(bool(i.get("annotated")) for i in items))
    return dict(schema=1,profile=p,date=date.today().isoformat(),metrics=index.metrics,items=items,
                files=index.files,revision=digest(compact(index.files).encode())[:12],
                inputs=inputs(kb,p))


def inputs(kb,p):
    obj = [p,load(kb/"annotations.json").get(p["id"],{})]
    t = load(kb/"topics.json")
    if p["id"] in t["projects"]:
        obj.append(t["topics"])
    if p["adapter"]=="manual":
        obj.append(load(kb/"manual"/(p["id"]+".json")))
    return digest(compact(obj).encode())


def validate(s, sources=False):
    require(s.get("schema")==1, "不兼容的快照格式")
    p, files = s["profile"], s["files"]
    require(s["revision"] == digest(compact(files).encode())[:12], "目录摘要不一致")
    seen = set()
    lines = {}
    if sources:
        problems = []
        for rel, expect in files.items():
            path = path_at(p["root"],rel)
            if not path.is_file():
                problems.append("缺失 "+str(path))
                continue
            data = path.read_bytes()
            if digest(data)!=expect:
                problems.append("变化 "+str(path))
            lines[rel] = data.count(b"\n")+1
        require(not problems, f"{p['id']} 有 {len(problems)} 份来源变化\n"+"\n".join(problems[:10]))
    for i in s["items"]:
        k = i["kind"],i["key"]
        require(k not in seen and k[0] in KINDS and i["effect"], f"记录不完整或重复 {k}")
        seen.add(k)
        require(i["arity"] is None or type(i["arity"]) is int and i["arity"]>=0,k)
        if i["observed"] and None not in i["observed"].values():
            require(sum(i["observed"].values())==i["calls"],k)
        for ref in references(i):
            rel, n = ref.rsplit("#",1)
            require(rel in files and int(n)>0 and (not sources or int(n)<=lines[rel]),ref)
    require(len(seen)==s["metrics"]["entries"],p["id"])


def sizes(item):
    return sorted({int(n) for n in item["observed"]} |
                  ({item["arity"]} if item["arity"] is not None else set()))


def catalog(snapshots):
    rows, groups = [], defaultdict(list)
    for s in snapshots:
        p = s["profile"]
        for obj in s["items"]:
            row = dict(obj,project=p["id"],engine=p["engine"],title=p["title"],
                       sizes=sizes(obj),differences=[])
            if p.get("bp_engine"):
                row.update(bp_engine=p["bp_engine"],bp_source=p["bp_source"])
            if p.get("openbgi"):
                row.update(version_origin="OpenBGI",openbgi=p["openbgi"])
            rows.append(row)
            if row["kind"] not in HIDDEN:
                for name in row["match"]:
                    groups[name].append(row)
    for r in rows:
        if r["kind"] in HIDDEN:
            continue
        related = [q for name in r["match"] for q in groups[name] if q["project"]!=r["project"]]
        r["peers"] = distinct(q["project"] for q in related)
        if r.get("contrast"):
            r["differences"].append("人工差异")
        if r.get("review"):
            r["differences"].append("历史复查")
        if any(q["sizes"] and r["sizes"] and r["sizes"]!=q["sizes"] for q in related):
            r["differences"].append("参数数不同")
        if any(q.get("unpack") and r.get("unpack") and q["sizes"]==r["sizes"]
               and set(q["unpack"]) != set(r["unpack"]) for q in related):
            r["differences"].append("解包字段不同")
        if r.get("pending"):
            r["differences"].append("标注需复核")
    return rows


def canonical(s):
    s = s.casefold().strip()
    if re.fullmatch("0x[a-f0-9]{1,4}",s):
        return "f_%03x" % int(s,16)
    return s


def query(rows, q="", project=None, kind=None, arity=None, include=False,
          exact=False, diff=False, version=None):
    q = canonical(q)
    hits = []
    for row in rows:
        if project and row["project"]!=project or kind and row["kind"]!=kind:
            continue
        if not include and not kind and row["kind"] in HIDDEN:
            continue
        if arity is not None and arity not in row["sizes"]:
            continue
        if diff and not row["differences"] or version and row["engine"]!=version:
            continue
        keys = [canonical(x) for x in [row["key"]]+row["aliases"]+row["match"]]
        if not q or q in keys or q.startswith("f_") and q[2:] in row["match"]:
            rank = 0
        elif exact:
            continue
        elif any(q in k for k in keys):
            rank = 1
        elif all(word in compact(row).casefold() for word in q.split()):
            rank = 2
        else:
            continue
        hits.append((rank,row["kind"] in HIDDEN,row["key"].casefold(),row))
    return [h[-1] for h in sorted(hits,key=lambda h:h[:3])]


def loc(root,ref):
    p,n = resolve(ref,root)
    return f"{p}:{n}"


def describe(row,root,detail):
    n = "/".join(map(str,row["sizes"])) or "未定"
    status = row["status"]
    names = " · ".join(row["aliases"])
    print(f"\n[{row['project']} {row['engine'] or '版本未确认'}] {row['key']} {names}  ·  {n} 项  ·  {status}")
    if row.get("openbgi"):
        ref = row["openbgi"]
        print(f"  版本来源 OpenBGI 样本 {ref['executable']}，本作 EXE 未核验")
        if detail:
            print(f"  产品 {ref['product']}  配置 {ref.get('profile','未登记')}  兼容 {ref.get('compat','未登记')}")
            print("  "+ref["url"])
    if row.get("bp_engine"):
        print("  BP 解析配置 "+row["bp_engine"]+"  "+loc(root,row["bp_source"]))
    if row.get("pending"):
        print("  ⚠ 来源已更新，需复核原标注")
    print("  "+row["effect"])
    print("  "+loc(root,row["source"]))
    for k in ("contrast","warning"):
        if row.get(k):
            print("  "+row[k])
    if not detail:
        return
    for k,label in [("signature","参数"),("declaration","原声明"),("bp_label","BP"),
                    ("conversion","转换前后"),("contract_note","合同依据"),("constraints","工程记录的边界"),
                    ("review","历史复查"),("assessment","历史建议")]:
        if row.get(k):
            print(f"  {label}  {row[k]}")
    if row.get("unpack"):
        print("  解包线索  "+" / ".join(row["unpack"]))
    if row["kind"] not in HIDDEN:
        print("  "+row.get("basis","静态调用")+
              (f"  {row['calls']}  "+str(row["observed"]) if row["calls"] is not None else ""))
    for n,ref in row.get("examples",{}).items():
        print(f"  调用样本 [{n}]  "+loc(root,ref))
    if row.get("internal"):
        print("  包装层列表长度与次数  "+str(row["internal"])+"  "+loc(root,row["internal_example"]))
    if row["trace"]:
        print("  调用线索  "+", ".join(row["trace"]))
    if row.get("writes"):
        print("  写入线索  "+", ".join(row["writes"]))
    for step in row.get("chain",[]):
        print(f"  init {step['init']}  {step['handler']}  "+loc(root,step["source"])+"  注册于 "+loc(root,step["register"]))
        if "template" in step:
            print("    同文模板  "+loc(root,step["template"]))
    for label,ref in row["evidence"]:
        print("  "+label+"  "+loc(root, ref))


def document(kb, snapshots):
    projects = {s["profile"]["id"]:dict(s["profile"],date=s["date"],metrics=s["metrics"],
                                        revision=s["revision"]) for s in snapshots}
    payload = compact(dict(projects=projects,rows=catalog(snapshots),kinds=KINDS))
    payload = payload.replace("<",r"\u003c").replace(">",r"\u003e").replace("&",r"\u0026")
    template = (kb/"viewer.html.in").read_text("utf-8-sig")
    require(template.count("@@DATA@@")==1, "模板缺少数据插槽")
    return template.replace("@@DATA@@",payload)


def summary(snapshot):
    p = snapshot["profile"]
    m = snapshot["metrics"]
    print(f"{p['id']:<10} {p['title']}  {p['engine'] or '版本未确认'}  {snapshot['revision']}  "
          f"默认 {m['references']}  " + "  ".join(f"{KINDS[k]} {n}" for k,n in m["kinds"].items()))
    if p.get("openbgi"):
        print(f"  版本来源 OpenBGI 样本 {p['openbgi']['executable']}，本作 EXE 未核验")


def run(args, kb=KB):
    profiles = config(kb)
    selected = getattr(args, "project", None)
    targets = selected if isinstance(selected,list) else [selected] if selected else []
    require(all(k in profiles for k in targets), f"未知项目 {selected}")
    rebuilding = args.task=="build"
    version_only = getattr(args,"openbgi_only",False)
    require(not version_only or (rebuilding and len(targets)==1), "--openbgi-only 需要指定一个 --project")
    check = args.task=="check"
    all_docs, updates = [], {}
    for k,p in profiles.items():
        file = kb/"snapshots"/(k+".json")
        chosen = not targets or k in targets
        if rebuilding and chosen:
            if version_only:
                require(file.is_file(), "补充版本需要已有命令快照")
                s = attach_openbgi(kb,p,load(file))
                print("仅校验 OpenBGI 版本表，保留原命令快照及源文件摘要，未重查游戏源码")
            else:
                s = collect(kb,p,load(file) if file.exists() else {})
            validate(s,not version_only)
            updates[file] = compact(s)+"\n"
        else:
            require(file.is_file(), f"需要先 build --project {k}")
            s = load(file)
            if check or rebuilding or args.task=="render":
                require(p==s["profile"] and inputs(kb,p)==s["inputs"], f"{k} 的配置或标注已改变，需要重新 build")
                validate(s,chosen and check and args.sources)
        require(s["profile"]["id"]==k, "快照与项目不符")
        all_docs.append(s)
        if chosen and args.task in ("check","build","stats"):
            summary(s)
    if rebuilding or args.task=="render" or check:
        html = document(kb, all_docs)
        if check:
            require((kb/"index.html").read_bytes()==html.encode("utf-8"), "网页未同步，运行 render")
            print("通过 · 结构、引用、网页"+("、所选项目源文件摘要" if args.sources else ""))
        else:
            for f,contents in updates.items():
                atomic(f,contents)
            atomic(kb/"index.html",html)
            print(kb/"index.html")
        warnings = [s["profile"]["id"]+"/"+r["key"] for s in all_docs for r in s["items"] if r.get("pending")]
        if warnings:
            print("来源改变，人工标注待复核（复核后在条目更新 reviewed 日期） "+", ".join(warnings),file=sys.stderr)
        return
    if args.task=="stats":
        return
    rows = catalog(all_docs)
    hits = query(rows,args.term,selected,args.kind,args.arity,args.include_declarations,
                 args.exact,args.diff,args.version)
    shown = hits[:args.limit] if args.limit else hits
    roots = {s["profile"]["id"]:s["profile"]["root"] for s in all_docs}
    if args.json:
        print(json.dumps(dict(total=len(hits),rows=[dict(r,root=roots[r["project"]]) for r in shown]),ensure_ascii=False))
    else:
        print(f"命中 {len(hits)}，显示 {len(shown)}。参数个数和调用名称只供筛选。")
        for row in shown:
            describe(row,roots[row["project"]],args.detail or len(shown)<=6)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="task",required=True)
    for action in ("search","stats","build","check","render"):
        p = sub.add_parser(action)
        if action!="render":
            p.add_argument("--project",action="append" if action=="build" else "store")
        if action=="build":
            p.add_argument("--openbgi-only",action="store_true",help="仅为已有的无版本快照补充 OpenBGI 版本依据")
        if action=="search":
            p.add_argument("term",nargs="?",default="")
            p.add_argument("--kind",choices=KINDS)
            p.add_argument("--arity",type=int)
            p.add_argument("--version")
            p.add_argument("--limit",type=int,default=12,help="0 表示全部")
            for flag in ("json","diff","exact","include-declarations","detail"):
                p.add_argument("--"+flag,action="store_true")
        if action=="check":
            p.add_argument("--sources",action="store_true",help="比对当前来源摘要，外部工程须可读")
    try:
        run(parser.parse_args())
    except (OSError, ValueError, KeyError, SyntaxError) as e:
        parser.exit(2,f"索引操作失败 · {e}\n")


if __name__=="__main__":
    main()
