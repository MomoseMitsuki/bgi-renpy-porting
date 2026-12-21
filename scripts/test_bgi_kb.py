"""Run with python -B -X utf8 scripts/test_bgi_kb.py. No game init is loaded."""
from __future__ import annotations

import argparse
import ast
import contextlib
import io
from pathlib import Path
import tempfile
import unittest

from bgi_kb import (KB, HIDDEN, atomic, catalog, collect, compact, config, document,
                    load, query, run, validate)


class ExistingRecords(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.docs = [load(KB/"snapshots"/(k+".json")) for k in config(KB)]
        cls.original = [d for d in cls.docs if d["profile"]["id"] in
                        ("gakuou","phi","arcana","jha1","jha2")]
        cls.rows = catalog(cls.original)

    def sizes(self, q):
        return {r["project"]: r["sizes"] for r in query(self.rows,q,exact=True)}

    def test_storage(self):
        for d in self.docs:
            validate(d)
        self.assertEqual(document(KB,self.docs).encode(), (KB/"index.html").read_bytes())

    def test_opcode(self):
        self.assertEqual(self.sizes("0x02C2"),{"phi":[10],"gakuou":[8]})
        self.assertEqual(self.sizes("f_2c2"), self.sizes("0x02C2"))

    def test_snow_openbgi_filter(self):
        rows = catalog([d for d in self.docs if d["profile"]["id"]=="snow"])
        hit, = query(rows,"_Selection",version="1.659.2",exact=True)
        self.assertEqual((hit["version_origin"],hit["openbgi"]["executable"]),("OpenBGI","madokino.exe"))
        self.assertEqual(hit["sizes"],[13])
        for other in ("1.659","1.72","1.0.0"):
            self.assertFalse(query(rows,version=other))

    def test_versioned_macro(self):
        self.assertEqual(self.sizes("_BS"),{"arcana":[28],"phi":[25],"gakuou":[16]})
        self.assertEqual(self.sizes("_MBS"),{"arcana":[22],"phi":[20],"gakuou":[8]})
        self.assertEqual(len(self.sizes("_PlaySE")),5)

    def test_dispatch_override(self):
        r = query(self.rows,"f_140",project="gakuou",exact=True)[0]
        self.assertIn("commands_message.py",r["source"])
        self.assertTrue(any(tag=="后备分支" for tag,ref in r["evidence"]))

    def test_wrappers(self):
        self.assertEqual(self.sizes("f_MoveBustshotEx"),{"phi":[13],"jha1":[14],"jha2":[14]})
        rows=query(self.rows,"f_MoveBustshotEx",arity=14,diff=True,exact=True)
        self.assertEqual(len(rows),2)
        self.assertIn("Scheduling",rows[0]["signature"])
        self.assertIn("execute",rows[1]["signature"])
        self.assertTrue(all("人工差异" in i["differences"] for i in rows))

    def test_no_empty_default(self):
        self.assertTrue(all(r["kind"] not in HIDDEN for r in query(self.rows)))
        self.assertTrue(query(self.rows,kind="export"))
        self.assertTrue(query(self.rows,kind="empty"))

    def test_arcana_factories(self):
        r = query(self.rows,"_DrawScene",project="arcana",exact=True)[0]
        self.assertEqual(r["chain"][-1]["binding"]["index"],1)
        self.assertEqual(r["chain"][-1]["init"],98)
        self.assertEqual(r["chain"][-1]["source"],r["source"])
        self.assertTrue(any(x.get("template") for x in r["chain"]))

    def test_review(self):
        self.assertEqual(sum("review" in r for r in self.rows),70)
        self.assertTrue(query(self.rows,"滑切",version="1.599"))
        self.assertEqual(len(self.sizes("f_PrintMessage")),5)
        self.assertIn("快进",query(self.rows,"f_138",project="gakuou",exact=True)[0]["effect"])
        self.assertIn("自动播放",query(self.rows,"f_138",project="phi",exact=True)[0]["effect"])


class AdditionalPorts(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.docs = {k:load(KB/"snapshots"/(k+".json")) for k in ("grace","moka")}
        cls.rows = catalog(list(cls.docs.values()))

    def one(self,project,key):
        hits = query(self.rows,key,project=project,exact=True)
        self.assertEqual(len(hits),1,key)
        return hits[0]

    def test_exe_and_bp_versions(self):
        for project,exe,bp in (("grace","1.672.1","1.687"),("moka","1.656.3","1.573")):
            row = self.one(project,"_Wait")
            self.assertEqual((row["engine"],row["bp_engine"]),(exe,bp))
            self.assertEqual(query(self.rows,"_Wait",version=bp,exact=True),[])
            self.assertIn(row,query(self.rows,bp,project=project))
            self.assertGreater(self.docs[project]["metrics"]["version_offset"],0)

    def test_grace(self):
        d = self.docs["grace"]
        handlers = [i for i in d["items"] if i["kind"]=="handler"]
        self.assertEqual(sum(i["calls"] for i in handlers),d["metrics"]["dispatches"])
        self.assertEqual(len(handlers),d["metrics"]["distinct_dispatches"])
        self.assertTrue(all(i.get("annotated") and i["calls"] for i in handlers))
        self.assertIn("6 项",self.one("grace","f_PrintMessage")["conversion"])
        self.assertEqual(self.one("grace","SelectPaintingEx")["sizes"],[25])
        self.assertEqual(self.one("grace","f_CallScript")["sizes"],[0])
        self.assertEqual(self.one("grace","0x3CA")["arity"],30)

    def test_library_layers(self):
        item = self.one("moka","framework._BS")
        self.assertEqual(item["sizes"],[18])
        self.assertIn("moka_story__framework___BS",item["aliases"])
        self.assertEqual(self.one("moka","cardselect._CardSelect")["arity"],1)
        self.assertEqual(self.one("moka","cardselect._GetRandomCard")["arity"],0)
        self.assertIn("_EnlargeBG",self.one("moka","_EnlargeBGP")["trace"])
        self.assertEqual(self.one("moka","f_0e7")["status"],"表达式读取")
        self.assertIsNone(self.one("moka","f_CallScript")["calls"])
        for code in ("12a","12c","12d"):
            # The execution helper also gets a Python source-location tuple.
            self.assertEqual(self.one("moka","0x"+code)["sizes"],[0])
        self.assertEqual(self.one("moka","0x164")["key"],"slct_f_164")

    def test_boundaries(self):
        for key in ("_DebugInformation","prCardSelect_FAIL","prCardSelect_SUCCCESS"):
            self.assertFalse(query(self.rows,key,exact=True))
            self.assertEqual(len(query(self.rows,key,exact=True,kind="empty")),1)
        a,b = (self.one(k,"_PlaySE") for k in ("grace","moka"))
        self.assertEqual(a["sizes"],b["sizes"])
        self.assertIn("人工差异",a["differences"])
        self.assertIn("interval",b["signature"])
        self.assertIn("negative repeat",b["constraints"])
        self.assertEqual(self.one("moka","_DrawScene")["sizes"],[7])
        self.assertEqual(self.one("grace","_DrawScene")["sizes"],[9])
        self.assertIn("moka_execute_string_command",self.one("moka","f_090")["trace"])

    def test_static_tables_only(self):
        from bgi_moka_tables import Tables
        reader = Tables.__new__(Tables)
        reader.lines,reader.path = {}, "fixture"
        def parse(source):
            return reader.value(ast.parse(source,mode="eval").body,{})
        result = parse("{**{k: ('int',)*n for k,n in (('a',1),('b',2))},'z':()}")
        self.assertEqual(result,{"a":("int",),"b":("int","int"),"z":()})
        with self.assertRaises(ValueError):
            parse("unapproved_function(42)")


class Incremental(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(prefix="bgi-kb-")
        self.addCleanup(temp.cleanup)
        self.base = Path(temp.name)
        self.kb = self.base/"catalog"
        self.root = self.base/"测试 [only]"
        self.src = self.root/"game/port.rpy"
        self.drama = self.root/"game/chapter.rpy"
        atomic(self.src, "init python:\n    raise Exception('must never execute')\n"
                         "    def f_Sample(params):\n        a, b = params\n        return a+b\n")
        atomic(self.drama,'label demo:\n    bgi f_Sample ["not for distribution", 1]\n')
        self.p = dict(id="alpha", title="本地样例",root=str(self.root),adapter="named",
                      engine=None,scripts=["port.rpy"],calls=["chapter.rpy"])
        atomic(self.kb/"annotations.json", compact({"alpha":{"f_Sample":{"effect":"测试入口"}}}))
        atomic(self.kb/"topics.json", compact({"projects":[],"topics":{}}))
        atomic(self.kb/"viewer.html.in","<script type='application/json'>@@DATA@@</script>")
        atomic(self.kb/"profiles.json",compact([self.p]))
        self.refresh("alpha")

    def refresh(self,name):
        with contextlib.redirect_stdout(io.StringIO()):
            run(argparse.Namespace(task="build",project=name),self.kb)

    def test_new_project_preserves_old(self):
        old=self.kb/"snapshots/alpha.json"
        before=old.read_bytes()
        beta=dict(self.p,id="beta",adapter="manual")
        atomic(self.kb/"profiles.json",compact([self.p,beta]))
        atomic(self.kb/"manual/beta.json",compact([dict(kind="handler",key="Sample",
                         arity=2,effect="测试 </script>",source="game/port.rpy#3")]))
        self.drama.rename(self.root/"game/已移出.rpy")
        self.refresh("beta")
        self.assertEqual(old.read_bytes(),before)
        html=(self.kb/"index.html").read_text("utf8")
        self.assertEqual(html.count("</script>"),1)
        self.assertNotIn("not for distribution",html)
        self.assertIn("beta",html)

    def test_incremental_command_and_version_differences(self):
        old = self.kb/"snapshots/alpha.json"
        before = old.read_bytes()
        initial = catalog([load(old)])
        self.assertFalse(query(initial,"f_New",exact=True))
        self.assertEqual(query(initial,"f_Sample",exact=True)[0]["sizes"],[2])
        profiles = [self.p]
        notes = load(self.kb/"annotations.json")
        for project,fields,expr,values in (("beta_v1","a, b","a-b","3, 1"),
                                           ("beta_v2","a, b, c","a-b+c","3, 1, 4")):
            root = self.base/project
            atomic(root/"game/port.rpy",
                   f"init python:\n    def f_Sample(params):\n        {fields} = params\n"
                   f"        return {expr}\n    def f_New(params):\n        return params[0] * 2\n")
            atomic(root/"game/chapter.rpy",f"label demo:\n    bgi f_Sample [{values}]\n    bgi f_New [4]\n")
            profiles.append(dict(self.p,id=project,title=project,root=str(root)))
            notes[project] = {"f_Sample":{"effect":expr,"signature":fields},
                              "f_New":{"effect":"返回输入的两倍"}}
        notes["beta_v1"]["f_Sample"]["contrast"] = "与 alpha 同为两项，改为相减"
        atomic(self.kb/"profiles.json",compact(profiles))
        atomic(self.kb/"annotations.json",compact(notes))
        self.refresh(["beta_v1","beta_v2"])
        snapshots = [load(self.kb/"snapshots"/(p["id"]+".json")) for p in profiles]
        for snapshot in snapshots:
            validate(snapshot,True)
        rows = catalog(snapshots)
        hits = {i["project"]:i for i in query(rows,"f_Sample",exact=True)}
        self.assertEqual({k:v["sizes"] for k,v in hits.items()},
                         {"alpha":[2],"beta_v1":[2],"beta_v2":[3]})
        self.assertIn("人工差异",hits["beta_v1"]["differences"])
        self.assertIn("参数数不同",hits["beta_v2"]["differences"])
        self.assertEqual(len(query(rows,"f_New",exact=True)),2)
        self.assertEqual(query(rows,"f_New",project="beta_v2",exact=True)[0]["calls"],1)
        self.refresh("beta_v2")
        self.assertEqual(load(self.kb/"snapshots/beta_v2.json")["items"],snapshots[-1]["items"])
        self.assertEqual(old.read_bytes(),before)
        self.assertIn("改为相减",(self.kb/"index.html").read_text("utf8"))

    def openbgi_fixture(self):
        table = self.base/"versions.md"
        atomic(table,"| example.exe | Example | 2000-01-02 | 1.659.2 | 1.72 | VS |\n")
        ref = dict(executable="example.exe",product="Example",compat="1.72",profile="1.659",
                   url="https://github.com/Cytlan/openbgi/blob/"+"a"*40+"/docs/dev/versions.md#L1")
        return dict(self.p,engine="1.659.2",version_source=table.as_posix()+"#1",openbgi=ref)

    def version_update(self,p):
        atomic(self.kb/"profiles.json",compact([p]))
        with contextlib.redirect_stdout(io.StringIO()):
            run(argparse.Namespace(task="build",project=["alpha"],openbgi_only=True),self.kb)

    def test_openbgi_preserves_unavailable_sources(self):
        p=self.openbgi_fixture()
        path=self.kb/"snapshots/alpha.json"
        old=load(path)
        self.root.rename(self.base/"offline")
        self.version_update(p)
        new=load(path)
        for field in ("date","items","metrics"):
            self.assertEqual(new[field],old[field])
        files = new["files"].copy()
        files.pop(p["version_source"].rsplit("#",1)[0])
        self.assertEqual(files,old["files"])
        validate(new)
        with self.assertRaises(ValueError):
            validate(new,True)
        self.version_update(p)
        self.assertEqual(load(path),new)
        self.assertEqual((self.kb/"index.html").read_bytes(),document(self.kb,[new]).encode())

    def test_openbgi_rejects_wrong_evidence(self):
        p=self.openbgi_fixture()
        path=self.kb/"snapshots/alpha.json"
        before=path.read_bytes()
        for bad in (dict(p,engine="1.659"),dict(p,engine="1.72"),
                    dict(p,openbgi=dict(p["openbgi"],product="Other")),
                    dict(p,openbgi=dict(p["openbgi"],executable="other.exe")),
                    dict(p,openbgi=dict(p["openbgi"],url="https://example.org")),
                    dict(p,version_source=p["version_source"].replace("#1","#0")),
                    dict(p,root=str(self.base))):
            with self.subTest(profile=bad), self.assertRaises(ValueError):
                self.version_update(bad)
        atomic(self.kb/"annotations.json",compact({}))
        with self.assertRaises(ValueError):
            self.version_update(p)
        self.assertEqual(path.read_bytes(),before)

    def test_openbgi_full_rebuild_and_source_drift(self):
        p=self.openbgi_fixture()
        self.version_update(p)
        path=self.kb/"snapshots/alpha.json"
        new=load(path)
        self.refresh("alpha")
        self.assertEqual(new,load(path))
        validate(new,True)
        atomic(self.base/"versions.md","| wrong.exe | Other | 2000-01-02 | 1.659.2 | 1.72 | VS |\n")
        with self.assertRaises(ValueError):
            validate(new,True)
        with self.assertRaises(ValueError):
            self.refresh("alpha")
        self.assertEqual(new,load(path))

    def test_drift(self):
        path=self.kb/"snapshots/alpha.json"
        old=load(path)
        atomic(self.src,self.src.read_text("utf8").replace("a+b","a-b"))
        with self.assertRaises(ValueError):
            validate(old,True)
        self.refresh("alpha")
        self.assertTrue(load(path)["items"][0]["pending"])

    def test_unresolved_refuses_update(self):
        file=self.kb/"snapshots/alpha.json"
        before=file.read_bytes()
        atomic(self.drama,"label demo:\n    bgi f_NotFound [0]\n")
        with self.assertRaises(ValueError):
            self.refresh("alpha")
        self.assertEqual(file.read_bytes(),before)

    def test_duplicates_and_invalid_positions(self):
        p=dict(self.p,id="beta",adapter="manual")
        row=dict(kind="handler",key="bad",effect="test",source="game/port.rpy#999")
        atomic(self.kb/"manual/beta.json",compact([row]))
        with self.assertRaises(ValueError):
            validate(collect(self.kb,p,{}),True)
        atomic(self.kb/"manual/beta.json",compact([row,row]))
        with self.assertRaises(ValueError):
            collect(self.kb,p,{})


if __name__=="__main__":
    unittest.main(verbosity=2)
