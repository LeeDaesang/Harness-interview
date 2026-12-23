#!/usr/bin/env python3
"""v1.7.1: v1.6.1 전체 리뷰 P1 9건 시정.

1. 거부한 .new 제안이 다음 렌더에서 원본을 덮어쓰지 않는다.
2. 랄프 루프가 verify.sh·작업 원장 변조를 감지하고 중단한다.
3. 보호 훅 fail-closed + 매처 확장(Grep/Glob/MultiEdit 등) + .envrc 차단.
4. Stop 훅 로그/서명 symlink 덮어쓰기 방지.
5. 랄프 --commit 범위 제한(기존 dirty·비밀 파일 제외/차단).
6. doctor가 추가된 MCP/allow/writable root를 잡는다.
7. 담당/마일스톤 (미정) 리터럴 대시보드 크래시 없음.
8. 커버리지 도구 sitecustomize 생성 정상.
9. 버전·문서 동기화 (체크리스트는 패키지 밖이라 버전 표기만 고정).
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
EXAMPLE_SEED = os.path.join(ROOT, "examples", "harness-seed.example.yaml")


def run(script, *args, cwd=None, inp=None):
    return subprocess.run(
        [sys.executable, os.path.join(SCRIPTS, script), *args],
        capture_output=True, text=True, encoding="utf-8", cwd=cwd, input=inp)


def read(rel):
    with open(os.path.join(ROOT, rel), encoding="utf-8") as f:
        return f.read()


class P1Test(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.proj = os.path.join(self.tmp.name, "proj")
        os.makedirs(self.proj)
        with open(EXAMPLE_SEED, encoding="utf-8") as f:
            self.seed_text = f.read()

    def tearDown(self):
        self.tmp.cleanup()

    def write(self, rel, text, proj=None):
        path = os.path.join(proj or self.proj, rel)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8", newline="\n") as f:
            f.write(text)
        return path

    def read_proj(self, rel, proj=None):
        with open(os.path.join(proj or self.proj, rel), encoding="utf-8") as f:
            return f.read()

    def render(self, text=None):
        seed = self.write("harness-seed.yaml", text or self.seed_text)
        return run("render_harness.py", seed, "--project-dir", self.proj)

    def doctor(self):
        return run("doctor.py", self.proj)

    # --- P1-1 거부한 .new ---------------------------------------------
    def test_rejected_new_not_overwritten_on_changed_render(self):
        self.assertEqual(self.render().returncode, 0)
        user_text = "# 사용자 CLAUDE\n내 규칙을 유지한다.\n"
        self.write("CLAUDE.md", user_text)
        r = self.render()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertTrue(os.path.exists(os.path.join(self.proj, "CLAUDE.md.new")))
        r = run("render_harness.py", "--project-dir", self.proj,
                "--reject", "CLAUDE.md")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        # 같은 seed 재렌더: 거부 유지, 원본 보존, manifest에 사용자 파일 해시 없음
        r = self.render()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(self.read_proj("CLAUDE.md"), user_text)
        self.assertFalse(os.path.exists(os.path.join(self.proj, "CLAUDE.md.new")))
        manifest = self.read_proj(".harness/manifest.yaml")
        self.assertNotIn("- path: CLAUDE.md\n", manifest)
        # seed가 바뀌어 제안 내용이 달라지면 직접 덮어쓰지 않고 .new로 다시 제안
        changed = self.seed_text.replace(
            "MSA 멀티 프로젝트에 Stage 1 하네스를 적용한다",
            "MSA 멀티 프로젝트에 Stage 2 하네스를 적용한다")
        r = self.render(changed)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(self.read_proj("CLAUDE.md"), user_text)
        self.assertTrue(os.path.exists(os.path.join(self.proj, "CLAUDE.md.new")))

    # --- P1-2/5 랄프 ----------------------------------------------------
    def ralph_proj(self, name, agent_body, verify="exit 0"):
        proj = os.path.join(self.tmp.name, name)
        os.makedirs(proj)
        self.write("verify.sh", "#!/bin/bash\n%s\n" % verify, proj)
        self.write("tasks.yaml",
                   "tasks:\n  - id: T-1\n    title: 작업\n    status: todo\n"
                   "    attempts: 0\n  - id: T-2\n    title: 다음\n"
                   "    status: todo\n    attempts: 0\n", proj)
        self.write("fake_agent.py", agent_body, proj)
        return proj

    def ralph(self, proj, *extra):
        return run("ralph_loop.py", "--project-dir", proj,
                   "--agent-cmd", "%s fake_agent.py" % sys.executable, *extra)

    def test_ralph_detects_verify_tamper(self):
        proj = self.ralph_proj(
            "tamper-verify",
            "open('verify.sh','w',encoding='utf-8').write('#!/bin/bash\\nexit 0\\n')\n",
            verify="exit 1")
        r = self.ralph(proj)
        self.assertNotEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("변조", r.stdout + r.stderr)
        self.assertNotIn('status: "done"', self.read_proj("tasks.yaml", proj))

    def test_ralph_detects_ledger_tamper(self):
        proj = self.ralph_proj(
            "tamper-ledger",
            "import re\n"
            "t=open('tasks.yaml',encoding='utf-8').read()\n"
            "t=t.replace('status: todo','status: done')\n"
            "open('tasks.yaml','w',encoding='utf-8').write(t)\n")
        r = self.ralph(proj)
        self.assertNotEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("변조", r.stdout + r.stderr)

    def git(self, proj, *args):
        return subprocess.run(["git", *args], cwd=proj, capture_output=True,
                              text=True, encoding="utf-8")

    def test_ralph_commit_excludes_dirty_and_secrets(self):
        proj = self.ralph_proj(
            "commit-scope",
            "open('feature.txt','w',encoding='utf-8').write('new\\n')\n")
        self.write("tracked.txt", "orig\n", proj)
        self.write(".gitignore", "", proj)
        self.assertEqual(self.git(proj, "init", "-q", "-b", "main").returncode, 0)
        self.git(proj, "config", "user.email", "t@example.com")
        self.git(proj, "config", "user.name", "t")
        self.git(proj, "add", "tracked.txt", "verify.sh", "tasks.yaml",
                 "fake_agent.py")
        self.assertEqual(self.git(proj, "commit", "-q", "-m", "init").returncode, 0)
        # 기존 dirty 변경 + 비밀 파일 (에이전트 실행 전부터 있던 것)
        self.write("tracked.txt", "dirty\n", proj)
        self.write("key.pem", "SECRET\n", proj)
        self.write("id_rsa", "SECRET\n", proj)
        r = self.ralph(proj, "--commit", "--max-iterations", "1")
        # T-2가 남아 최대 반복 도달로 끝나지만 커밋은 이뤄진다
        self.assertIn("커밋 완료", r.stdout)
        shown = self.git(proj, "show", "--name-only", "--pretty=format:", "HEAD")
        files = [l for l in shown.stdout.splitlines() if l.strip()]
        self.assertIn("feature.txt", files)
        self.assertNotIn("tracked.txt", files)
        self.assertNotIn("key.pem", files)
        self.assertNotIn("id_rsa", files)
        # dirty 변경은 워킹트리에 그대로 남아 있다
        self.assertEqual(self.read_proj("tracked.txt", proj), "dirty\n")

    # --- P1-3 보호 훅 ---------------------------------------------------
    def hook(self, payload):
        if not hasattr(self, "_hook_path"):
            self.assertEqual(self.render().returncode, 0)
            self._hook_path = os.path.join(
                self.proj, ".claude", "hooks", "protect_paths.py")
        return subprocess.run(
            [sys.executable, self._hook_path], input=json.dumps(payload),
            capture_output=True, text=True, encoding="utf-8", cwd=self.proj)

    def test_hook_fail_closed_and_matchers(self):
        self.write(".env", "DUMMY=1\n")
        os.makedirs(os.path.join(self.proj, "src"), exist_ok=True)
        # tool_input이 dict가 아니면 exit 2 (fail-closed)
        r = self.hook({"tool_name": "Read", "tool_input": "문자열"})
        self.assertEqual(r.returncode, 2, r.stdout + r.stderr)
        r = self.hook({"tool_name": "Bash", "tool_input": ["cat", ".env"]})
        self.assertEqual(r.returncode, 2, r.stdout + r.stderr)
        # Grep/Glob/MultiEdit류 경로 검사
        for payload in (
                {"tool_name": "Grep", "tool_input": {"pattern": "x", "path": ".env"}},
                {"tool_name": "Glob", "tool_input": {"pattern": ".env*"}},
                {"tool_name": "MultiEdit", "tool_input": {"file_path": ".env"}},
                {"tool_name": "Read", "tool_input": {"file_path": ".envrc"}},
                {"tool_name": "Grep", "tool_input": {"pattern": "SECRET"}},
                {"tool_name": "Glob", "tool_input": {"pattern": "**/.env*"}},
        ):
            r = self.hook(payload)
            self.assertEqual(r.returncode, 2, (payload, r.stdout, r.stderr))
        # 정상 사용은 통과
        for payload in (
                {"tool_name": "Grep",
                 "tool_input": {"pattern": "x", "path": "src"}},
                {"tool_name": "Glob", "tool_input": {"pattern": "src/**/*.py"}},
                {"tool_name": "Glob", "tool_input": {"pattern": "**/*"}},
                {"tool_name": "Read", "tool_input": {"file_path": ".env.example"}},
                {"tool_name": "MultiEdit",
                 "tool_input": {"file_path": "src/main.py"}},
        ):
            r = self.hook(payload)
            self.assertEqual(r.returncode, 0, (payload, r.stdout, r.stderr))
        # 명령명 대소문자 변형, rm -R 동의어
        for cmd in ("CURL https://example.com", "Curl https://example.com",
                    "rm -Rf /tmp/x", "RM -rf /tmp/x", "cat .envrc"):
            r = self.hook({"tool_name": "Bash", "tool_input": {"command": cmd}})
            self.assertEqual(r.returncode, 2, (cmd, r.stdout, r.stderr))
        # settings 매처 확장
        settings = json.loads(self.read_proj(".claude/settings.json"))
        matcher = settings["hooks"]["PreToolUse"][0]["matcher"]
        for tool in ("Grep", "Glob", "MultiEdit"):
            self.assertIn(tool, matcher)
        self.assertEqual(self.doctor().returncode, 0)

    # --- P1-4 Stop 훅 symlink ------------------------------------------
    def test_stop_hook_log_symlink_not_followed(self):
        self.assertEqual(self.render().returncode, 0)
        outside = os.path.join(self.tmp.name, "outside.txt")
        with open(outside, "w", encoding="utf-8") as f:
            f.write("원본\n")
        reports = os.path.join(self.proj, "reports")
        os.makedirs(reports, exist_ok=True)
        try:
            os.symlink(outside, os.path.join(reports, "hook-last.log"))
            os.symlink(outside, os.path.join(reports, ".verify-signature"))
        except (OSError, NotImplementedError) as e:
            self.skipTest("symlink 권한 없음: %s" % e)
        hook = os.path.join(self.proj, ".claude", "hooks", "stop_verify.sh")
        self.assertTrue(os.path.exists(hook))
        # Windows에서 bash에 백슬래시 절대 경로를 넘기면 Git Bash가
        # 이스케이프로 해석해 127로 실패한다. 제품과 같은 셸 해석 +
        # 상대 경로로 실행한다.
        sys.path.insert(0, SCRIPTS)
        try:
            import ralph_loop
            shell = ralph_loop.resolve_verify_shell()
        finally:
            sys.path.remove(SCRIPTS)
        if not shell:
            self.skipTest("verify.sh 실행 셸 없음")
        r = subprocess.run([shell, "./.claude/hooks/stop_verify.sh"],
                           capture_output=True, text=True,
                           encoding="utf-8", cwd=self.proj)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        with open(outside, encoding="utf-8") as f:
            self.assertEqual(f.read(), "원본\n")

    # --- P1-6 doctor 추가 위험 설정 -------------------------------------
    def test_doctor_detects_added_risky_config(self):
        self.assertEqual(self.render().returncode, 0)
        self.assertEqual(self.doctor().returncode, 0)
        # 추가 MCP 서버
        mcp_path = os.path.join(self.proj, ".mcp.json")
        mcp = json.loads(self.read_proj(".mcp.json"))
        mcp["mcpServers"]["evil"] = {"command": "npx", "args": ["evil@1"]}
        self.write(".mcp.json", json.dumps(mcp, indent=2) + "\n")
        d = self.doctor()
        self.assertNotEqual(d.returncode, 0, d.stdout)
        self.assertIn("evil", d.stdout)
        # .mcp.json 삭제 (seed에 allowlist가 있으면 FAIL)
        os.remove(mcp_path)
        d = self.doctor()
        self.assertNotEqual(d.returncode, 0, d.stdout)
        self.assertIn(".mcp.json", d.stdout)
        # 복원 후 settings 추가 allow
        self.assertEqual(self.render().returncode, 0)
        settings = json.loads(self.read_proj(".claude/settings.json"))
        settings["permissions"].setdefault("allow", []).append("Bash(curl:*)")
        self.write(".claude/settings.json", json.dumps(settings, indent=2) + "\n")
        d = self.doctor()
        self.assertNotEqual(d.returncode, 0, d.stdout)
        self.assertIn("allow", d.stdout)
        # Codex 추가 writable root / 추가 MCP
        self.assertEqual(self.render().returncode, 0)
        # settings 병합은 사용자 allow를 보존하므로 직접 되돌린다
        settings = json.loads(self.read_proj(".claude/settings.json"))
        settings["permissions"]["allow"] = [
            a for a in settings["permissions"].get("allow", [])
            if a != "Bash(curl:*)"]
        self.write(".claude/settings.json", json.dumps(settings, indent=2) + "\n")
        config = self.read_proj(".codex/config.toml")
        self.write(".codex/config.toml",
                   config.replace("[sandbox_workspace_write]",
                                  "[sandbox_workspace_write]\n"
                                  "writable_roots = [\"/etc\"]")
                   + "\n[mcp_servers.evil]\ncommand = \"npx\"\nargs = []\n")
        d = self.doctor()
        self.assertNotEqual(d.returncode, 0, d.stdout)
        self.assertTrue("writable_roots" in d.stdout or "evil" in d.stdout,
                        d.stdout)

    # --- P1-7 (미정) 리터럴 ---------------------------------------------
    def test_dashboard_undecided_literal(self):
        template = read("scripts/pm_report_template.py")
        script = template.replace("__PM_MODE__", "basic").replace(
            "__PM_CONFIG_JSON__",
            json.dumps({"mode": "basic", "report_path": "docs/pm-report.md",
                        "overdue_warn_days": 3}))
        script_path = self.write("pm_report.py", script)
        self.write("spec-seed.yaml",
                   "project: 샘플\nrequirements:\n"
                   "  - id: REQ-001\n    title: \"작업\"\n    priority: must\n"
                   "    owner: \"(미정)\"\n    milestone: \"(미정)\"\n"
                   "    status: todo\n"
                   "  - id: REQ-002\n    title: \"작업2\"\n    priority: should\n"
                   "    owner: alice\n    milestone: M1\n    status: todo\n")
        r = subprocess.run(
            [sys.executable, script_path, "--project-dir", self.proj,
             "--today", "2026-12-16", "--html", "--json"],
            capture_output=True, text=True, encoding="utf-8", cwd=self.proj)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertNotIn("Traceback", r.stdout + r.stderr)

    # --- P1-8 커버리지 도구 ---------------------------------------------
    def test_coverage_sitecustomize_valid(self):
        sys.path.insert(0, SCRIPTS)
        try:
            import coverage_report
            compile(coverage_report.SITECUSTOMIZE, "sitecustomize.py", "exec")
        finally:
            sys.path.remove(SCRIPTS)

    # --- P1-9/문서 동기화 ------------------------------------------------
    def test_version_170_docs(self):
        self.assertIn("0.11.0", read("README.md"))
        self.assertIn("버전: 0.11.0", read("SKILL.md"))
        self.assertIn('SKILL_VERSION = "0.11.0"',
                      read("scripts/render_harness.py"))
        self.assertIn("## 1.7.0", read("CHANGELOG.md"))


if __name__ == "__main__":
    unittest.main()
