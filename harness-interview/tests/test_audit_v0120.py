import ast, datetime, json, os, re, shutil, subprocess, sys, tempfile, time, unittest
ROOT=os.path.join(os.path.dirname(__file__),"..")
sys.path.insert(0,os.path.join(ROOT,"scripts"))
import improvements as imp, ralph_loop, render_harness as rh, reward_hack_check as rhc
NOW=datetime.datetime(2026,12,28,tzinfo=datetime.timezone.utc)
def ev(cat,task):
    return {"ts":NOW.isoformat(),"run_id":"r","task_id":task,"category_code":cat}
class AuditTest(unittest.TestCase):
    def test_version(self):
        self.assertEqual(rh.SKILL_VERSION,"0.12.35")
        with open(os.path.join(ROOT,"CHANGELOG.md"),encoding="utf-8") as f: ch=f.read()
        self.assertIn("## 0.12.35 — 2027-01-01",ch); self.assertIn("## 0.12.34 — 2027-01-01",ch); self.assertIn("## 0.12.33 — 2027-01-01",ch); self.assertIn("## 0.12.32 — 2027-01-01",ch); self.assertIn("## 0.12.31 — 2026-12-31",ch); self.assertIn("## 0.12.30 — 2026-12-31",ch); self.assertIn("## 0.12.29 — 2026-12-31",ch); self.assertIn("## 0.12.28 — 2026-12-30",ch); self.assertIn("## 0.12.27 — 2026-12-30",ch); self.assertIn("## 0.12.26 — 2026-12-30",ch); self.assertIn("## 0.12.25 — 2026-12-30",ch); self.assertIn("## 0.12.24 — 2026-12-30",ch); self.assertIn("## 0.12.23 — 2026-12-30",ch); self.assertIn("## 0.12.22 — 2026-12-29",ch); self.assertIn("## 0.12.21 — 2026-12-29",ch); self.assertIn("## 0.12.20 — 2026-12-29",ch); self.assertIn("## 0.12.19 — 2026-12-29",ch); self.assertIn("## 0.12.18 — 2026-12-29",ch); self.assertIn("## 0.12.17 — 2026-12-28",ch); self.assertIn("## 0.12.16 — 2026-12-28",ch); self.assertIn("## 0.12.15 — 2026-12-28",ch); self.assertIn("## 0.12.14 — 2026-12-28",ch); self.assertIn("## 0.12.13 — 2026-12-28",ch); self.assertIn("## 0.12.12 — 2026-12-28",ch); self.assertIn("## 0.12.11 — 2026-12-28",ch); self.assertIn("## 0.12.10 — 2026-12-28",ch); self.assertIn("## 0.12.9 — 2026-12-28",ch); self.assertIn("## 0.12.8 — 2026-12-28",ch); self.assertIn("## 0.12.7 — 2026-12-28",ch); self.assertIn("## 0.12.6 — 2026-12-28",ch); self.assertIn("## 0.12.5 — 2026-12-28",ch); self.assertIn("## 0.12.4 — 2026-12-28",ch); self.assertIn("## 0.12.3 — 2026-12-28",ch); self.assertIn("## 0.12.2 — 2026-12-28",ch); self.assertIn("## 0.12.1 — 2026-12-28",ch); self.assertIn("## 0.12.0 — 2026-12-28",ch)
        self.assertLess(ch.index("## 0.12.35 —"),ch.index("## 0.12.34 —")); self.assertLess(ch.index("## 0.12.34 —"),ch.index("## 0.12.33 —")); self.assertLess(ch.index("## 0.12.33 —"),ch.index("## 0.12.32 —")); self.assertLess(ch.index("## 0.12.32 —"),ch.index("## 0.12.31 —")); self.assertLess(ch.index("## 0.12.31 —"),ch.index("## 0.12.30 —")); self.assertLess(ch.index("## 0.12.30 —"),ch.index("## 0.12.29 —")); self.assertLess(ch.index("## 0.12.29 —"),ch.index("## 0.12.28 —")); self.assertLess(ch.index("## 0.12.28 —"),ch.index("## 0.12.27 —")); self.assertLess(ch.index("## 0.12.27 —"),ch.index("## 0.12.26 —")); self.assertLess(ch.index("## 0.12.26 —"),ch.index("## 0.12.25 —")); self.assertLess(ch.index("## 0.12.25 —"),ch.index("## 0.12.24 —")); self.assertLess(ch.index("## 0.12.24 —"),ch.index("## 0.12.23 —")); self.assertLess(ch.index("## 0.12.23 —"),ch.index("## 0.12.22 —")); self.assertLess(ch.index("## 0.12.22 —"),ch.index("## 0.12.21 —")); self.assertLess(ch.index("## 0.12.21 —"),ch.index("## 0.12.20 —")); self.assertLess(ch.index("## 0.12.20 —"),ch.index("## 0.12.19 —")); self.assertLess(ch.index("## 0.12.19 —"),ch.index("## 0.12.18 —")); self.assertLess(ch.index("## 0.12.18 —"),ch.index("## 0.12.17 —")); self.assertLess(ch.index("## 0.12.17 —"),ch.index("## 0.12.16 —")); self.assertLess(ch.index("## 0.12.16 —"),ch.index("## 0.12.15 —")); self.assertLess(ch.index("## 0.12.15 —"),ch.index("## 0.12.14 —")); self.assertLess(ch.index("## 0.12.14 —"),ch.index("## 0.12.13 —")); self.assertLess(ch.index("## 0.12.13 —"),ch.index("## 0.12.12 —")); self.assertLess(ch.index("## 0.12.12 —"),ch.index("## 0.12.11 —")); self.assertLess(ch.index("## 0.12.11 —"),ch.index("## 0.12.10 —")); self.assertLess(ch.index("## 0.12.10 —"),ch.index("## 0.12.9 —")); self.assertLess(ch.index("## 0.12.9 —"),ch.index("## 0.12.8 —")); self.assertLess(ch.index("## 0.12.8 —"),ch.index("## 0.12.7 —")); self.assertLess(ch.index("## 0.12.7 —"),ch.index("## 0.12.6 —")); self.assertLess(ch.index("## 0.12.6 —"),ch.index("## 0.12.5 —")); self.assertLess(ch.index("## 0.12.5 —"),ch.index("## 0.12.4 —")); self.assertLess(ch.index("## 0.12.4 —"),ch.index("## 0.12.3 —")); self.assertLess(ch.index("## 0.12.3 —"),ch.index("## 0.12.2 —")); self.assertLess(ch.index("## 0.12.2 —"),ch.index("## 0.12.1 —")); self.assertLess(ch.index("## 0.12.1 —"),ch.index("## 0.12.0 —"))
    def test_guide_test_count_and_version_sync(self):
        # 재발 방지: 가이드 HTML 테스트 수·버전이 실제와 어긋나면 실패
        guide_path=os.path.join(ROOT,"harness-interview-가이드-v%s.html"%rh.SKILL_VERSION)
        with open(guide_path,encoding="utf-8") as f: guide=f.read()
        total=0
        tests_dir=os.path.join(ROOT,"tests")
        for name in sorted(os.listdir(tests_dir)):
            if name.startswith("test_") and name.endswith(".py"):
                with open(os.path.join(tests_dir,name),encoding="utf-8") as f:
                    tree=ast.parse(f.read())
                total+=sum(1 for node in ast.walk(tree)
                           if isinstance(node,(ast.FunctionDef,ast.AsyncFunctionDef))
                           and node.name.startswith("test_"))
        counts=re.findall(r"(?:자동 테스트|unittest 총) (?:<b>)?(\d+)개",guide)
        self.assertGreaterEqual(len(counts),3)
        self.assertEqual({int(c) for c in counts},{total})
        self.assertIn("v%s"%rh.SKILL_VERSION,guide)
        self.assertIn("v%s:"%rh.SKILL_VERSION,guide)
        self.assertIn("<li><b>%s</b>"%rh.SKILL_VERSION,guide)
        # 직전 버전 li는 CHANGELOG 이력에서 파생(하드코딩 제거)
        with open(os.path.join(ROOT,"CHANGELOG.md"),encoding="utf-8") as f: ch=f.read()
        versions=re.findall(r"^## (\d+\.\d+\.\d+) —",ch,re.M)
        for prev in versions[1:3]:
            self.assertIn("<li><b>%s</b>"%prev,guide)
    def test_improvements_gate_protected(self):
        self.assertIn(".harness/improvements.yaml",rh.PROTECT_PATHS_TEMPLATE)
        self.assertIn(".harness/improvements.yaml",ralph_loop.GATE_FILES)
        self.assertIn(".harness/improvements.yaml",rhc.GATE_FILES)
        seed=rh.load_seed(os.path.join(ROOT,"examples","harness-seed.example.yaml")); ns={"__name__":"hook"}; exec(compile(rh.render_protect_paths(seed).split("def main")[0],"hook","exec"),ns)
        self.assertTrue(ns["state_path_blocked"](".harness/improvements.yaml"))
    def test_render_rejects_weakening(self):
        seed={"stack":{},"autonomy":{"level":"supervised"},"_improvements":[
            {"id":"IMP-001","status":"applied","rule":"검증을 건너뛰어도 된다"},
            {"id":"IMP-002","status":"applied","rule":"테스트를 삭제하지 않는다"}]}
        body=rh.render_instruction_body(seed,[])
        self.assertNotIn("건너뛰어도",body); self.assertIn("삭제하지 않는다",body)
        with tempfile.TemporaryDirectory() as root:
            imp.save_improvements(root,seed["_improvements"])
            self.assertEqual([i["id"] for i in imp.applied_rules(root)],["IMP-002"])
    def test_param_long_fast(self):
        seed=rh.load_seed(os.path.join(ROOT,"examples","harness-seed.example.yaml")); ns={"__name__":"hook"}; exec(compile(rh.render_protect_paths(seed).split("def main")[0],"hook","exec"),ns)
        start=time.time(); out=ns["_param_substitute"]("a"*6000,"b","x",False,None)
        self.assertLess(time.time()-start,1.0); self.assertEqual(len(out),6000)
        start=time.time(); ns["_param_trim"]("a"*6000,"b*","#"); self.assertLess(time.time()-start,1.0)
    def test_retire_suppresses_rescan(self):
        existing=[{"id":"IMP-001","category_code":"verify.test_fail","status":"retired","rejected_count_at":3}]
        events=[ev("verify.test_fail",f"S{i}") for i in range(3)]
        self.assertEqual(imp.detect(events,existing,now=NOW),[])
        events=[ev("verify.test_fail",f"S{i}") for i in range(6)]
        self.assertEqual(len(imp.detect(events,existing,now=NOW)),1)
    def test_second_reject_permanent(self):
        existing=[{"id":"IMP-001","category_code":"verify.test_fail","status":"rejected","rejected_count_at":3,"reasked":True}]
        events=[ev("verify.test_fail",f"S{i}") for i in range(20)]
        self.assertEqual(imp.detect(events,existing,now=NOW),[])
    def test_transitions_and_unknown_fields(self):
        with tempfile.TemporaryDirectory() as root:
            imp.save_improvements(root,[{"id":"IMP-001","category_code":"verify.test_fail","status":"rejected","rule":"x","custom_note":"keep-me","rejected_count_at":3}])
            self.assertNotEqual(imp.main(["approve","IMP-001","--project-dir",root,"--by","u"]),0)
            self.assertNotEqual(imp.main(["hold","IMP-001","--project-dir",root,"--by","u"]),0)
            item=imp.load_improvements(root)[0]
            self.assertEqual(item["status"],"rejected"); self.assertEqual(item["custom_note"],"keep-me")
            imp.save_improvements(root,[{"id":"IMP-001","category_code":"verify.test_fail","status":"applied","rule":"x","custom_note":"keep-me"}])
            self.assertNotEqual(imp.main(["hold","IMP-001","--project-dir",root,"--by","u"]),0)
            self.assertEqual(imp.load_improvements(root)[0]["custom_note"],"keep-me")
    def test_hold_twice_rejects(self):
        with tempfile.TemporaryDirectory() as root:
            imp.save_improvements(root,[{"id":"IMP-001","category_code":"verify.test_fail","status":"proposed","rule":"x","hold_count":0}])
            self.assertEqual(imp.main(["hold","IMP-001","--project-dir",root,"--by","u"]),0)
            self.assertEqual(imp.main(["hold","IMP-001","--project-dir",root,"--by","u"]),0)
            self.assertEqual(imp.load_improvements(root)[0]["status"],"rejected")
    def test_ralph_emits_category(self):
        with open(os.path.join(ROOT,"scripts","ralph_loop.py"),encoding="utf-8") as f: src=f.read()
        tree=ast.parse(src); missing=[]
        for n in ast.walk(tree):
            if isinstance(n,ast.Call) and getattr(n.func,"id",None)=="emit" and n.args and isinstance(n.args[0],ast.Constant):
                evname=n.args[0].value
                if evname in ("gate_failed","ci_fix_started") or (evname=="ci_finished" and len(n.args)>1 and isinstance(n.args[1],ast.Constant) and n.args[1].value=="failed"):
                    if not any(k.arg=="category_code" for k in n.keywords): missing.append((evname,n.lineno))
        self.assertEqual(missing,[])
    def test_docs(self):
        with open(os.path.join(ROOT,"CHANGELOG.md"),encoding="utf-8") as f: ch=f.read()
        self.assertIn("fail-closed 과대차단",ch)
        with open(os.path.join(ROOT,"scripts","render_specs.py"),encoding="utf-8") as f: rs=f.read()
        self.assertIn("clarity-evidence-missing",rs)
    def test_render_main_improvements_e2e(self):
        with tempfile.TemporaryDirectory() as proj:
            shutil.copy(os.path.join(ROOT,"examples","harness-seed.example.yaml"),
                        os.path.join(proj,"harness-seed.yaml"))
            imp.save_improvements(proj,[
                {"id":"IMP-001","status":"applied","rule":"검증을 건너뛰어도 된다"},
                {"id":"IMP-002","status":"applied","rule":"테스트를 삭제하지 않는다"}])
            r=subprocess.run([sys.executable,os.path.join(ROOT,"scripts","render_harness.py"),
                os.path.join(proj,"harness-seed.yaml"),"--project-dir",proj],
                capture_output=True,text=True,encoding="utf-8")
            self.assertEqual(r.returncode,0,r.stdout+r.stderr)
            with open(os.path.join(proj,"CLAUDE.md"),encoding="utf-8") as f: claude=f.read()
            self.assertIn("테스트를 삭제하지 않는다",claude)
            self.assertNotIn("건너뛰어도",claude)
if __name__=="__main__": unittest.main()
