import datetime, importlib.util, os, subprocess, sys, tempfile, unittest
ROOT=os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT,"scripts"))
import pm_report_template as pm
import ralph_loop as rl

class BranchGuardTest(unittest.TestCase):
    def git(self, root, *args):
        subprocess.run(["git","-C",root,*args],check=True,capture_output=True,text=True,encoding="utf-8")
    def make(self, branch="main"):
        d=tempfile.mkdtemp()
        self.git(d,"init","-b",branch)
        self.git(d,"config","user.email","t@t"); self.git(d,"config","user.name","t")
        open(os.path.join(d,"verify.sh"),"w",encoding="utf-8").write("#!/bin/sh\nexit 0\n")
        open(os.path.join(d,"tasks.yaml"),"w",encoding="utf-8").write("tasks:\n  - id: SRS-001\n    title: x\n    status: todo\n")
        self.git(d,"add","."); self.git(d,"commit","-m","init")
        return d
    def test_base_branch_commit_rejected(self):
        d=self.make("main")
        problem=rl.branch_guard_problem(d, commit=True, pr=False)
        self.assertIsNotNone(problem); self.assertIn("main",problem)
    def test_feature_branch_allowed(self):
        d=self.make("feature/x")
        self.assertIsNone(rl.branch_guard_problem(d, commit=True, pr=True))
    def test_no_commit_allowed_on_base(self):
        d=self.make("main")
        self.assertIsNone(rl.branch_guard_problem(d, commit=False, pr=False))
    def test_custom_base_from_seed(self):
        d=self.make("develop")
        open(os.path.join(d,"harness-seed.yaml"),"w",encoding="utf-8").write("pr:\n  base_branch: develop\n")
        self.assertIsNotNone(rl.branch_guard_problem(d, commit=False, pr=True))

class DashboardFixTest(unittest.TestCase):
    def test_rfp_excluded_from_completion(self):
        items=[{"id":"RFP-001","status":"todo","requirement_kind":"planning"},
               {"id":"SRS-001","status":"done","requirement_kind":"development"},
               {"id":"SRS-002","status":"todo","requirement_kind":"development"}]
        r=pm.build_report(items, datetime.date(2026,12,26),7,[],[])
        self.assertEqual(r["completion"]["total"],2)
        self.assertEqual(r["completion"]["done"],1)
        self.assertEqual(r["planning_total"],1)
    def test_bypassed_warning_labels(self):
        for s in ("bypassed","warning"):
            self.assertIn(s,pm.EXECUTION_STATUS_LABELS)
            self.assertIn(s,pm.AGENT_STATUS_LABELS)
            self.assertIn(s,pm._CHAR_BUBBLES)
        self.assertNotEqual(pm._CHAR_BUBBLES["bypassed"],"대기 중")


import _gate
class CicdTest(unittest.TestCase):
    def test_ci_summary_redacts_and_limits(self):
        log="x"*3000+"\nTOKEN=abc123secret\nerror: test failed"
        out=rl.summarize_ci_failure(log)
        self.assertLessEqual(len(out),2000)
        self.assertNotIn("abc123secret",out)
    def test_infra_failure_classified(self):
        self.assertTrue(rl.is_infra_ci_failure("runner lost communication with server"))
        self.assertTrue(rl.is_infra_ci_failure("permission denied: secret not found"))
        self.assertFalse(rl.is_infra_ci_failure("AssertionError: expected 1 got 2"))
    def test_ci_commands_platforms(self):
        self.assertEqual(rl.ci_wait_command("github","feature/x"),["gh","pr","checks","feature/x","--watch"])
        self.assertEqual(rl.ci_wait_command("gitlab","feature/x"),["glab","ci","status","--branch","feature/x"])
    def test_deployment_gate(self):
        seed={"deployment":{"target":"staging+production","tool":"manual","rollback":"","measure":""}}
        errs=_gate.deployment_problems(seed)
        self.assertTrue(any("rollback" in e for e in errs))
        self.assertTrue(any("production" in e or "운영" in e for e in errs))
        ok={"deployment":{"target":"staging","tool":"manual","rollback":"이전 버전 재배포","measure":"담당자가 배포 후 1일 내 MET 측정"},
            "interview":{"approver":"a","approval_evidence":{"type":"pr","ref":"https://example.com/pr/1"}}}
        self.assertEqual(_gate.deployment_problems(ok),[])

if __name__=="__main__": unittest.main()
