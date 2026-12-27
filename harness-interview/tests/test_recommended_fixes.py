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
        self.assertEqual(rl.ci_wait_command("gitlab","feature/x"),["glab","ci","status","--wait","--branch","feature/x"])
    def test_deployment_gate(self):
        seed={"deployment":{"target":"staging+production","tool":"manual","rollback":"","measure":""}}
        errs=_gate.deployment_problems(seed)
        self.assertTrue(any("rollback" in e for e in errs))
        self.assertTrue(any("production" in e or "운영" in e for e in errs))
        ok={"deployment":{"target":"staging","tool":"manual","rollback":"이전 버전 재배포","measure":"담당자가 배포 후 1일 내 MET 측정"},
            "interview":{"approver":"a","approval_evidence":{"type":"pr","ref":"https://example.com/pr/1"}}}
        self.assertEqual(_gate.deployment_problems(ok),[])

if __name__=="__main__": unittest.main()

import json as _json, types as _types
class R2FixTest(unittest.TestCase):
    def test_gitlab_wait_waits(self):
        self.assertEqual(rl.ci_wait_command("gitlab","feature/x"),
            ["glab","ci","status","--wait","--branch","feature/x"])
    def test_gitlab_failure_log_traces_failed_job(self):
        calls=[]
        def fake_run(cmd,cwd=None,timeout=None,**kw):
            calls.append(cmd)
            if cmd[:3]==["glab","ci","status"]:
                return _types.SimpleNamespace(returncode=0,stderr="",
                    stdout=_json.dumps({"pipeline":{"id":7},"jobs":[
                        {"id":11,"name":"lint","status":"success"},
                        {"id":12,"name":"test","status":"failed"}]}))
            if cmd[:3]==["glab","ci","trace"]:
                return _types.SimpleNamespace(returncode=0,stderr="",
                    stdout="FAILED tests/test_x.py::test_a AssertionError")
            raise AssertionError(cmd)
        orig=rl.run; rl.run=fake_run
        try:
            out=rl._ci_failure_log(".","gitlab","feature/x","status table",60)
        finally:
            rl.run=orig
        self.assertIn("AssertionError",out)
        self.assertIn(["glab","ci","trace","12"],calls)
    def test_gitlab_failure_log_fallback(self):
        orig=rl.run
        rl.run=lambda cmd,cwd=None,timeout=None,**kw: _types.SimpleNamespace(
            returncode=1,stdout="not json",stderr="")
        try:
            out=rl._ci_failure_log(".","gitlab","feature/x","status table",60)
        finally:
            rl.run=orig
        self.assertEqual(out,"status table")
    def test_ci_summary_redacts_more_secrets(self):
        log=("Authorization: Bearer abc123secretvalue\n"
             "token github_pat_11ABCDEFG0abcdefghijklmnopqrstuvwxyz0123456789\n"
             "secret:\n  value: multiline-secret-value\n"
             "password: hunter2value\nerror: boom")
        out=rl.summarize_ci_failure(log)
        for leaked in ("abc123secretvalue","github_pat_","multiline-secret-value","hunter2value"):
            self.assertNotIn(leaked,out)
        self.assertIn("error: boom",out)
    def test_infra_failure_narrowed(self):
        self.assertFalse(rl.is_infra_ci_failure("FAILED tests/test_secrets.py::test_x"))
        self.assertFalse(rl.is_infra_ci_failure("PermissionError: [Errno 13] Permission denied: '/tmp/x'"))
        self.assertFalse(rl.is_infra_ci_failure("AssertionError: secrets. should be redacted"))
        self.assertTrue(rl.is_infra_ci_failure("runner lost communication with server"))
        self.assertTrue(rl.is_infra_ci_failure("Error: secret not found"))
        self.assertTrue(rl.is_infra_ci_failure("remote: Permission to me/repo.git denied to bot."))
    def _ci_loop(self, fix, verdict="VERDICT: PASS"):
        d=tempfile.mkdtemp()
        os.makedirs(os.path.join(d,"tests")); os.makedirs(os.path.join(d,"src"))
        open(os.path.join(d,"harness-seed.yaml"),"w",encoding="utf-8").write(
            "platform:\n  provider: github\n")
        open(os.path.join(d,"verify.sh"),"w",encoding="utf-8").write("#!/bin/sh\nexit 0\n")
        open(os.path.join(d,"tests","test_x.py"),"w",encoding="utf-8").write(
            "def test_a():\n    assert 1 == 1\n")
        open(os.path.join(d,"src","app.py"),"w",encoding="utf-8").write("x = 1\n")
        state={"waits":0,"commits":0,"pushes":0,"reviews":0}
        def fake_run(cmd,cwd=None,timeout=None,**kw):
            if cmd[:3]==["git","branch","--show-current"]:
                return _types.SimpleNamespace(returncode=0,stdout="feature/x\n",stderr="")
            if cmd[:3]==["gh","pr","checks"]:
                state["waits"]+=1
                if state["waits"]==1:
                    return _types.SimpleNamespace(returncode=1,stdout="fail",stderr="")
                return _types.SimpleNamespace(returncode=0,stdout="ok",stderr="")
            if cmd[:3]==["gh","run","list"]:
                return _types.SimpleNamespace(returncode=0,stdout="123\n",stderr="")
            if cmd[:3]==["gh","run","view"]:
                return _types.SimpleNamespace(returncode=0,stdout="FAILED test_a",stderr="")
            if cmd[:2]==["git","push"]:
                state["pushes"]+=1
                return _types.SimpleNamespace(returncode=0,stdout="",stderr="")
            if cmd[1:]==["./verify.sh"]:
                return _types.SimpleNamespace(returncode=0,stdout="",stderr="")
            raise AssertionError(cmd)
        def fake_agent(argv,prompt,cwd=None,timeout=None,mode=None,agent_name=None):
            if "리뷰어" in prompt:
                state["reviews"]+=1
                return _types.SimpleNamespace(returncode=0,stdout=verdict,stderr="")
            fix(d)
            return _types.SimpleNamespace(returncode=0,stdout="fixed",stderr="")
        def fake_commit(root,message,log,baseline_dirty=None):
            state["commits"]+=1; return True
        orig=(rl.run,rl.run_agent,rl.commit_changes)
        rl.run,rl.run_agent,rl.commit_changes=fake_run,fake_agent,fake_commit
        args=_types.SimpleNamespace(ci_fix_attempts=1,ci_timeout=60,
            agent_timeout=60,verify_timeout=60,prompt_mode="stdin",reviewer=True)
        try:
            ok,msg=rl.remote_ci_loop(d,args,["agent"],"claude","/bin/sh",
                lambda *a:None,lambda *a,**k:None,{"id":"SRS-001"},1,set())
        finally:
            rl.run,rl.run_agent,rl.commit_changes=orig
        return ok,msg,state
    def test_ci_fix_reward_p1_blocks_push(self):
        ok,msg,state=self._ci_loop(lambda d: os.remove(os.path.join(d,"tests","test_x.py")))
        self.assertFalse(ok); self.assertIn("리워드",msg)
        self.assertEqual(state["commits"],0); self.assertEqual(state["pushes"],0)
    def test_ci_fix_reviewer_fail_blocks_push(self):
        def fix(d):
            open(os.path.join(d,"src","app.py"),"w",encoding="utf-8").write("x = 2\n")
        ok,msg,state=self._ci_loop(fix,verdict="VERDICT: FAIL")
        self.assertFalse(ok); self.assertIn("reviewer",msg)
        self.assertEqual(state["reviews"],1)
        self.assertEqual(state["commits"],0); self.assertEqual(state["pushes"],0)
    def test_ci_fix_gates_pass_pushes(self):
        def fix(d):
            open(os.path.join(d,"src","app.py"),"w",encoding="utf-8").write("x = 2\n")
        ok,msg,state=self._ci_loop(fix)
        self.assertTrue(ok,msg)
        self.assertEqual(state["reviews"],1)
        self.assertEqual(state["commits"],1); self.assertEqual(state["pushes"],1)
    def test_db_guidance_in_spec_references(self):
        for name in ("spec-interview.md","requirement-create.md"):
            text=open(os.path.join(ROOT,"references",name),encoding="utf-8").read()
            self.assertIn("database.tables",text,name)
            self.assertIn("database_tables",text,name)
            self.assertIn("not_applicable",text,name)

import req_check as _rc
class R3FixTest(unittest.TestCase):
    def test_gitlab_failed_jobs_excludes_pipeline(self):
        payload={"pipeline":{"id":7,"status":"failed"},"jobs":[
            {"id":11,"name":"lint","status":"success"},
            {"id":12,"name":"test","status":"failed"}]}
        self.assertEqual(rl._gitlab_failed_jobs(payload),["12"])
    def test_ci_summary_redacts_crlf_and_pem(self):
        log=("secret:\r\n  value: crlf-secret\r\n"
             "-----BEGIN RSA PRIVATE KEY-----\n"
             "MIIEowIBAAKCAQEAsecretkeymaterial\n"
             "-----END RSA PRIVATE KEY-----\nerror: boom")
        out=rl.summarize_ci_failure(log)
        self.assertNotIn("crlf-secret",out)
        self.assertNotIn("secretkeymaterial",out)
        self.assertNotIn("PRIVATE KEY",out)
        self.assertIn("error: boom",out)
    def test_ci_timeout_skips_failure_log(self):
        d=tempfile.mkdtemp(); calls=[]
        open(os.path.join(d,"harness-seed.yaml"),"w",encoding="utf-8").write(
            "platform:\n  provider: github\n")
        def fake_run(cmd,cwd=None,timeout=None,**kw):
            calls.append(cmd)
            if cmd[:3]==["git","branch","--show-current"]:
                return _types.SimpleNamespace(returncode=0,stdout="feature/x\n",stderr="")
            if cmd[:3]==["gh","pr","checks"]:
                return _types.SimpleNamespace(returncode=1,stdout="",stderr="",
                                              timed_out=True)
            raise AssertionError(cmd)
        orig=rl.run; rl.run=fake_run
        args=_types.SimpleNamespace(ci_fix_attempts=1,ci_timeout=60,
            agent_timeout=60,verify_timeout=60,prompt_mode="stdin",reviewer=True)
        try:
            ok,msg=rl.remote_ci_loop(d,args,["agent"],"claude","/bin/sh",
                lambda *a:None,lambda *a,**k:None,{"id":"SRS-001"},1,set())
        finally:
            rl.run=orig
        self.assertFalse(ok); self.assertIn("시간 상한",msg)
        self.assertFalse(any(c[:3]==["gh","run","list"] for c in calls))
    def test_database_empty_mapping_p1(self):
        seed={"project":"x","requirements":[],"database":{}}
        found=[f["code"] for f in _rc.check(seed,"none")
               if f["severity"]=="P1"]
        self.assertIn("database-decision-format",found)
    def test_repository_word_no_database_signal(self):
        seed={"project":"모노레포 저장소","problem":"저장소 구조 정리",
              "requirements":[]}
        found=[f["code"] for f in _rc.check(seed,"none")]
        self.assertNotIn("database-design-missing",found)
