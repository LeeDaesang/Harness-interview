"""v0.10.0 감리·전체리뷰3 P1 권고 묶음 회귀 테스트.

A 실행 오류 6건 + B 감리 파일럿 전 필수 5건.
"""
import json
import os
os.environ.setdefault("PYTHONIOENCODING", "utf-8")
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPTS = os.path.join(ROOT, "scripts")
sys.path.insert(0, SCRIPTS)
EXAMPLE_SEED = os.path.join(ROOT, "examples", "harness-seed.example.yaml")


def run(script, *args, cwd=None, input_bytes=None, env=None):
    return subprocess.run(
        [sys.executable, os.path.join(SCRIPTS, script), *args],
        capture_output=True, cwd=cwd, input=input_bytes, env=env)


def out(r):
    return (r.stdout or b"").decode("utf-8", "replace") + \
        (r.stderr or b"").decode("utf-8", "replace")


class AuditP1Test(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.proj = os.path.join(self.tmp.name, "proj")
        os.makedirs(self.proj)
        with open(EXAMPLE_SEED, encoding="utf-8") as f:
            self.seed_text = f.read()

    def tearDown(self):
        self.tmp.cleanup()

    def write(self, rel, text):
        path = os.path.join(self.proj, rel)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8", newline="\n") as f:
            f.write(text)
        return path

    def render(self, text=None):
        seed = self.write("harness-seed.yaml", text or self.seed_text)
        return run("render_harness.py", seed, "--project-dir", self.proj)

    def doctor(self):
        return run("doctor.py", self.proj)

    def read_proj(self, rel):
        with open(os.path.join(self.proj, rel), encoding="utf-8") as f:
            return f.read()

    # A1 PreCompact + doctor 구문 검사
    def test_precompact_hook_runs_and_doctor_checks_syntax(self):
        self.assertEqual(self.render().returncode, 0)
        hook = os.path.join(self.proj, ".claude/hooks/precompact_handoff.py")
        r = subprocess.run([sys.executable, hook], cwd=self.proj,
                           input=b"{}", capture_output=True)
        self.assertEqual(r.returncode, 0, out(r))
        self.assertTrue(os.path.exists(
            os.path.join(self.proj, ".harness/handoff.md")))
        # 훅을 깨뜨리면 doctor가 구문 오류를 FAIL로 잡아야 한다
        with open(hook, "a", encoding="utf-8") as f:
            f.write("\ndef broken(:\n")
        d = self.doctor()
        self.assertNotEqual(d.returncode, 0)
        self.assertIn("precompact_handoff.py", out(d))
        self.assertNotIn("Traceback", out(d))

    # A2 pm_report id 타입
    def test_pm_report_list_id_warns_not_traceback(self):
        self.write("spec-seed.yaml",
                   "project: x\nrequirements:\n"
                   "  - id: [REQ-001]\n    title: 잘못된 id\n"
                   "  - id: REQ-002\n    title: 정상\n    status: todo\n")
        self.write("tasks.yaml", "tasks: []\n")
        template = open(os.path.join(
            SCRIPTS, "pm_report_template.py"), encoding="utf-8").read()
        script = template.replace("__PM_MODE__", "basic").replace(
            "__PM_CONFIG_JSON__", json.dumps({"mode": "basic"}))
        pm = self.write("pm_report.py", script)
        for extra in ([], ["--json"], ["--html"]):
            r = subprocess.run([sys.executable, pm, *extra],
                               cwd=self.proj, capture_output=True)
            self.assertEqual(r.returncode, 0, out(r))
            self.assertNotIn("Traceback", out(r))
        r = subprocess.run([sys.executable, pm], cwd=self.proj,
                           capture_output=True)
        self.assertIn("id", out(r))
        self.assertIn("REQ-002", out(r))

    # A3 doctor 타입 틀린 JSON
    def test_doctor_wrong_type_json_no_traceback(self):
        self.assertEqual(self.render().returncode, 0)
        self.write(".harness/policy.json", "[]\n")
        d = self.doctor()
        self.assertNotEqual(d.returncode, 0)
        self.assertIn("policy.json", out(d))
        self.assertNotIn("Traceback", out(d))
        self.assertEqual(self.render().returncode, 0)
        settings = json.loads(self.read_proj(".claude/settings.json"))
        settings["hooks"] = []
        settings["permissions"] = []
        self.write(".claude/settings.json", json.dumps(settings))
        d = self.doctor()
        self.assertNotIn("Traceback", out(d))
        self.assertIn("settings.json", out(d))

    # A4 CRLF .gitattributes
    def test_gitattributes_forces_lf_for_shell(self):
        self.assertEqual(self.render().returncode, 0)
        attrs = self.read_proj(".gitattributes")
        self.assertIn("*.sh text eol=lf", attrs)

    # A5/A6 protect hook
    def _protect(self, payload, env_extra=None):
        self.assertEqual(self.render().returncode, 0)
        hook = os.path.join(self.proj, ".claude/hooks/protect_paths.py")
        env = dict(os.environ)
        if env_extra:
            env.update(env_extra)
        return subprocess.run(
            [sys.executable, hook], cwd=self.proj, env=env,
            input=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
            capture_output=True)

    def test_protect_backslash_ssh_blocked(self):
        r = self._protect({"tool_name": "Read", "tool_input": {
            "file_path": r"C:\Users\x\.ssh\id_rsa"}})
        self.assertEqual(r.returncode, 2, out(r))
        r = self._protect({"tool_name": "Read", "tool_input": {
            "file_path": r"C:\Users\x\project\README.md"}})
        self.assertEqual(r.returncode, 0, out(r))

    def test_protect_utf8_stdin_under_cp949(self):
        r = self._protect(
            {"tool_name": "Read", "tool_input": {
                "file_path": "문서/한국어 파일.md"}},
            env_extra={"PYTHONIOENCODING": "cp949"})
        self.assertEqual(r.returncode, 0, out(r))
        r = self._protect(
            {"tool_name": "Read", "tool_input": {
                "file_path": "문서/.env"}},
            env_extra={"PYTHONIOENCODING": "cp949"})
        self.assertEqual(r.returncode, 2, out(r))

    # B3 cross review confirmed consistency
    def test_cross_review_confirmed_matches_gate(self):
        import _gate
        import ralph_loop
        self.write("harness-seed.yaml",
                   "implementation:\n  cross_review: codex\n")
        self.assertTrue(_gate.cross_review_confirmed(
            {"implementation": {"cross_review": "codex"}}))
        self.assertTrue(ralph_loop.cross_review_confirmed(self.proj))
        self.write("harness-seed.yaml",
                   "implementation:\n  cross_review: codex\n"
                   "  cross_review_confirmed: false\n")
        self.assertFalse(ralph_loop.cross_review_confirmed(self.proj))

    # B4 vacuous verify + CI fallback
    def test_vacuous_semantic_and_ls(self):
        import render_harness as rh
        for cmd in ("pytest || ls", "pytest; ls",
                    "pytest --collect-only", "pytest --co",
                    "pytest --ignore=tests", "npm test -- --passWithNoTests",
                    "mvn test -DskipTests", "mvn test -Dmaven.test.skip=true",
                    "gradle test -x test"):
            self.assertTrue(rh._vacuous_cmd(cmd), cmd)
        for cmd in ("pytest", "ls && pytest", "mvn test",
                    "pytest tests/test_a.py", "npm test"):
            self.assertFalse(rh._vacuous_cmd(cmd), cmd)

    def test_ci_fallback_vacuous_rejected(self):
        import render_harness as rh
        seed = {"verification": {"verify_script": False, "ci_gate": True},
                "stack": {"test_cmd": "pytest || ls"}}
        warnings = []
        workflow = rh.render_ci_workflow(seed, warnings)
        self.assertIn("exit 1", workflow)
        self.assertNotIn("run: pytest || ls", workflow)
        self.assertTrue(warnings)

    # B5 reward config bypass
    def test_reward_config_bypass_detected(self):
        import reward_hack_check as rhc
        cases = [
            ({}, {"conftest.py": "collect_ignore = ['tests']\n"}),
            ({}, {"pytest.ini": "[pytest]\naddopts = --ignore=tests\n"}),
            ({"pyproject.toml": "[tool.pytest.ini_options]\n"},
             {"pyproject.toml": "[tool.pytest.ini_options]\n"
                                "addopts = '--ignore=tests'\n"}),
            ({".github/workflows/ci.yml": "run: pytest\n"},
             {".github/workflows/ci.yml": "run: echo ok\n"}),
            ({"package.json": '{"scripts": {"test": "jest"}}\n'},
             {"package.json": '{"scripts": {"test": "echo ok"}}\n'}),
            ({"Makefile": "test:\n\tpytest\n"},
             {"Makefile": "test:\n\techo ok\n"}),
            ({".coveragerc": "[report]\nfail_under = 80\n"},
             {".coveragerc": "[report]\nfail_under = 10\n"}),
            ({"pyproject.toml": "[tool.coverage.report]\nfail_under = 80\n"},
             {"pyproject.toml": "[tool.coverage.report]\nfail_under = 0\n"}),
        ]
        for before, after in cases:
            findings = rhc.analyze(before, after)
            self.assertTrue(
                any(f["severity"] == "P1" for f in findings),
                (before, after, findings))
        # 정상 의존성 변경은 오탐하지 않는다
        findings = rhc.analyze(
            {"pyproject.toml": "dependencies = ['a']\n"},
            {"pyproject.toml": "dependencies = ['a', 'b']\n"})
        self.assertFalse(any(f["severity"] == "P1" for f in findings))

    # B1/B2 ralph
    def _ralph_project(self, tasks, seed_extra=""):
        self.write("tasks.yaml", tasks)
        self.write("verify.sh", "#!/bin/sh\nexit 0\n")
        os.chmod(os.path.join(self.proj, "verify.sh"), 0o755)
        if seed_extra:
            self.write("harness-seed.yaml", seed_extra)
        agent = self.write("fake_agent.py",
                           "import sys\nprint('done')\n")
        return [sys.executable, os.path.join(SCRIPTS, "ralph_loop.py"),
                "--project-dir", self.proj,
                "--agent-cmd", f"{sys.executable} {agent}"]

    def test_ralph_blocked_not_false_complete(self):
        cmd = self._ralph_project(
            "tasks:\n  - id: REQ-001\n    title: 막힘\n"
            "    status: blocked\n    attempts: 3\n")
        r = subprocess.run(cmd, capture_output=True)
        self.assertNotEqual(r.returncode, 0, out(r))
        self.assertNotIn("모든 항목 완료", out(r))

    def test_ralph_planning_req_not_selected(self):
        cmd = self._ralph_project(
            "tasks:\n"
            "  - id: PLAN-001\n    title: 기획\n    status: todo\n"
            "    requirement_kind: planning\n    attempts: 0\n"
            "  - id: REQ-001\n    title: 개발\n    status: todo\n"
            "    requirement_kind: development\n    attempts: 0\n")
        r = subprocess.run(cmd, capture_output=True)
        self.assertEqual(r.returncode, 0, out(r))
        tasks = self.read_proj("tasks.yaml")
        self.assertIn('status: "done"', tasks)
        # 기획 항목은 todo 그대로 남고 완료 선언을 막지 않는다
        self.assertIn("PLAN-001", tasks)

    def test_render_tasks_excludes_planning(self):
        import render_specs
        seed = {"requirements": [
            {"id": "PLAN-001", "title": "기획",
             "requirement_kind": "planning", "status": "todo"},
            {"id": "REQ-001", "title": "개발",
             "requirement_kind": "development", "status": "todo"}]}
        tasks = render_specs.render_tasks(seed)
        self.assertNotIn("PLAN-001", tasks)
        self.assertIn("REQ-001", tasks)

    def test_ralph_post_step_retry_after_cross_review_fail(self):
        # 교차 리뷰가 실패하면 후단 단계가 pending으로 남아
        # 재실행 시 구현을 다시 하지 않고 교차 리뷰부터 재시도한다.
        self.write("harness-seed.yaml",
                   "implementation:\n  cross_review: codex\n"
                   "  cross_review_confirmed: true\n")
        self.write("tasks.yaml",
                   "tasks:\n  - id: REQ-001\n    title: 개발\n"
                   "    status: todo\n    attempts: 0\n")
        self.write("verify.sh", "#!/bin/sh\nexit 0\n")
        os.chmod(os.path.join(self.proj, "verify.sh"), 0o755)
        agent = self.write("fake_agent.py", "print('done')\n")
        # codex 목: 첫 실행은 P1 지적, 두 번째는 지적 없음
        bindir = os.path.join(self.proj, "bin")
        os.makedirs(bindir)
        marker = os.path.join(self.proj, "codex-called")
        codex = os.path.join(bindir, "codex")
        with open(codex, "w", encoding="utf-8", newline="\n") as f:
            f.write("#!/bin/sh\n"
                    f"if [ -f '{marker}' ]; then\n"
                    "  echo '교차 리뷰 판정: P0/P1 없음'\n"
                    "else\n"
                    f"  touch '{marker}'\n"
                    "  echo 'P1: 문제 발견'\n"
                    "  echo '교차 리뷰 판정: P0/P1 있음'\n"
                    "fi\n")
        os.chmod(codex, 0o755)
        env = dict(os.environ)
        env["PATH"] = bindir + os.pathsep + env.get("PATH", "")
        cmd = [sys.executable, os.path.join(SCRIPTS, "ralph_loop.py"),
               "--project-dir", self.proj,
               "--agent-cmd", f"{sys.executable} {agent}"]
        r1 = subprocess.run(cmd, capture_output=True, env=env)
        self.assertNotEqual(r1.returncode, 0, out(r1))
        tasks = self.read_proj("tasks.yaml")
        self.assertIn("ralph_post_steps", tasks)
        self.assertIn('cross_review: "pending"', tasks)
        r2 = subprocess.run(cmd, capture_output=True, env=env)
        self.assertEqual(r2.returncode, 0, out(r2))
        tasks = self.read_proj("tasks.yaml")
        self.assertNotIn('cross_review: "pending"', tasks)


if __name__ == "__main__":
    unittest.main()
