"""v0.10.0 audit 재점검 후속 회귀 테스트.

1. 랄프 preflight 에이전트 CLI 확인: CLI가 없으면 시도 횟수를
   소모하지 않고 시작 전에 중단한다 (dry-run은 경고만).
2. --force-gate 문서화: 승인 없이 우회 금지 명시.
3. 래퍼 경유 재귀 검색 우회 차단: find -exec / xargs 암묵
   피연산자, git grep·ag·ack 미등록 head.
4. sandbox filesystem.denyRead 렌더 + doctor 검증.
5. 문서 소항목: spec-seed interview.mode 검증, README ci.yml,
   grill 모드 테스트 목록, SKILL 오타, 전송 명령 목록 동기화,
   생성물 라이선스 안내, 랄프 프롬프트 지정 항목 문구,
   미확정 착수 이벤트 기록.
"""
import copy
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

import render_harness as rh  # noqa: E402
from _gate import load_seed  # noqa: E402

EXAMPLE = os.path.join(ROOT, "examples", "harness-seed.example.yaml")


def read(rel):
    with open(os.path.join(ROOT, rel), encoding="utf-8") as fh:
        return fh.read()


def write(path, text):
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(text)


def run(script, *args, cwd=None):
    return subprocess.run(
        [sys.executable, os.path.join(SCRIPTS, script), *args],
        capture_output=True, text=True, encoding="utf-8", cwd=cwd)


class RalphAgentCliPreflightTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.proj = os.path.join(self.tmp.name, "proj")
        os.makedirs(self.proj)
        write(os.path.join(self.proj, "verify.sh"), "#!/bin/bash\nexit 0\n")
        write(os.path.join(self.proj, "tasks.yaml"),
              "tasks:\n  - id: REQ-001\n    title: \"작업\"\n"
              "    status: todo\n    attempts: 0\n")

    def tearDown(self):
        self.tmp.cleanup()

    def attempts(self):
        with open(os.path.join(self.proj, "tasks.yaml"),
                  encoding="utf-8") as fh:
            return fh.read()

    def test_missing_agent_cmd_blocks_before_attempts(self):
        r = run("ralph_loop.py", "--project-dir", self.proj,
                "--agent-cmd", "harness-nonexistent-cli-xyz -p")
        self.assertNotEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("harness-nonexistent-cli-xyz", r.stdout + r.stderr)
        self.assertIn("attempts: 0", self.attempts())
        self.assertIn("status: todo", self.attempts())

    def test_missing_agent_cmd_dry_run_warns_only(self):
        r = run("ralph_loop.py", "--project-dir", self.proj,
                "--agent-cmd", "harness-nonexistent-cli-xyz -p",
                "--dry-run")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("harness-nonexistent-cli-xyz", r.stdout + r.stderr)
        self.assertIn("attempts: 0", self.attempts())

    def test_agent_cmd_available_unit(self):
        import ralph_loop
        self.assertTrue(ralph_loop.agent_cmd_available(
            [sys.executable, "fake.py"], self.proj))
        self.assertFalse(ralph_loop.agent_cmd_available(
            ["harness-nonexistent-cli-xyz"], self.proj))
        # 상대 경로 실행 파일은 프로젝트 루트 기준으로 본다
        script = os.path.join(self.proj, "myagent.sh")
        write(script, "#!/bin/sh\nexit 0\n")
        os.chmod(script, 0o755)
        self.assertTrue(ralph_loop.agent_cmd_available(
            ["./myagent.sh"], self.proj))
        self.assertFalse(ralph_loop.agent_cmd_available(
            ["./nope.sh"], self.proj))

    def test_unconfirmed_start_recorded_in_event_ledger(self):
        write(os.path.join(self.proj, "harness-seed.yaml"),
              "targets: [claude-code]\n"
              "verification:\n  tdd: recommended\n"
              "  tdd_confirmed: false\n"
              "implementation:\n  mode: ralph\n"
              "  mode_confirmed: false\n"
              "  cross_review: codex\n"
              "  cross_review_confirmed: false\n"
              "  orchestration: sequential\n"
              "  orchestration_confirmed: false\n")
        write(os.path.join(self.proj, "fake_agent.py"),
              "import sys\nsys.stdin.read()\nprint('done')\n")
        r = run("ralph_loop.py", "--project-dir", self.proj,
                "--agent-cmd", f"{sys.executable} fake_agent.py")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        events = os.path.join(self.proj, "reports",
                              "execution-events.jsonl")
        with open(events, encoding="utf-8") as fh:
            body = fh.read()
        self.assertIn("preflight_unconfirmed", body)

    def test_prompt_names_designated_task(self):
        import ralph_loop
        self.assertNotIn("todo인 첫 항목", ralph_loop.PROMPT)
        self.assertIn("지정 항목", ralph_loop.PROMPT)
        self.assertIn("tasks.yaml", ralph_loop.PROMPT)
        self.assertIn("spec-seed", ralph_loop.PROMPT)


class HookWrapperSearchTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.proj = self.tmp.name
        write(os.path.join(self.proj, ".env"), "SECRET=x\n")
        write(os.path.join(self.proj, ".env.example"), "SECRET=\n")
        write(os.path.join(self.proj, "src", "main.py"), "x = 1\n")
        seed = {"permission": {
            "deny_paths": [".env", "~/.ssh/**"],
            "deny_commands": ["rm -rf"],
            "network": "ask",
        }}
        self.hook_path = os.path.join(self.proj, "protect_paths.py")
        write(self.hook_path, rh.render_protect_paths(seed))

    def tearDown(self):
        self.tmp.cleanup()

    def bash(self, command):
        return subprocess.run(
            [sys.executable, self.hook_path],
            input=json.dumps({"tool_name": "Bash",
                              "tool_input": {"command": command}}),
            capture_output=True, text=True, encoding="utf-8",
            cwd=self.proj)

    def assertBlocked(self, cmd):
        r = self.bash(cmd)
        self.assertEqual(r.returncode, 2, (cmd, r.stdout, r.stderr))

    def assertAllowed(self, cmd):
        r = self.bash(cmd)
        self.assertEqual(r.returncode, 0, (cmd, r.stdout, r.stderr))

    def test_wrapper_implicit_operands_blocked(self):
        for cmd in (
                "find . -exec grep -n SECRET {} +",
                "find . -exec grep -n SECRET {} ;",
                "find . -type f -exec cat {} +",
                "find -exec head -1 {} +",
                "ls -a | xargs grep -n SECRET",
                "ls -a | xargs cat",
                "find . -print0 | xargs -0 grep -n SECRET",
                "git grep -n SECRET",
                "git grep -n SECRET -- .",
                "ag SECRET",
                "ack SECRET",
                "ag SECRET .",
        ):
            self.assertBlocked(cmd)

    def test_wrapper_allowed_cases(self):
        for cmd in (
                "find src -exec grep -n SECRET {} +",
                "find src -type f -exec cat {} +",
                "find . -name '*.py' -exec grep -n SECRET {} +",
                "find . -name '*.md' -exec cat {} +",
                "find . -exec echo {} +",
                "git grep -n SECRET -- src",
                "git grep -n SECRET -- src/main.py",
                "ag SECRET src",
                "ack SECRET src",
                "ag --ignore=.env SECRET src",
                "xargs echo",
                "ls -a | xargs echo",
        ):
            self.assertAllowed(cmd)


class SandboxDenyReadTest(unittest.TestCase):
    def seed(self, **overrides):
        seed = copy.deepcopy(load_seed(EXAMPLE))
        seed.setdefault("permission", {}).update(overrides)
        return seed

    def test_settings_render_deny_read(self):
        settings = rh.render_settings(self.seed())
        deny_read = settings["sandbox"]["filesystem"]["denyRead"]
        for path in self.seed()["permission"]["deny_paths"]:
            self.assertIn(path, deny_read)

    def test_merge_settings_unions_deny_read(self):
        generated = rh.render_settings(self.seed())
        existing = {"sandbox": {"enabled": True,
                                "filesystem": {"denyRead": ["~/mine"]}}}
        merged, conflicts = rh.merge_settings(existing, generated)
        deny_read = merged["sandbox"]["filesystem"]["denyRead"]
        self.assertIn("~/mine", deny_read)
        for path in self.seed()["permission"]["deny_paths"]:
            self.assertIn(path, deny_read)
        self.assertEqual(
            [c for c in conflicts if "filesystem" in c], [])

    def test_doctor_fails_when_deny_read_missing(self):
        with tempfile.TemporaryDirectory() as td:
            proj = os.path.join(td, "proj")
            os.makedirs(proj)
            with open(EXAMPLE, encoding="utf-8") as fh:
                seed_text = fh.read()
            seed_path = os.path.join(td, "harness-seed.yaml")
            write(seed_path, seed_text)
            r = run("render_harness.py", seed_path,
                    "--project-dir", proj)
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            settings_path = os.path.join(proj, ".claude",
                                         "settings.json")
            with open(settings_path, encoding="utf-8") as fh:
                settings = json.load(fh)
            self.assertIn("denyRead",
                          settings["sandbox"]["filesystem"])
            del settings["sandbox"]["filesystem"]
            write(settings_path, json.dumps(settings))
            r = run("doctor.py", proj)
            self.assertNotEqual(r.returncode, 0, r.stdout + r.stderr)
            self.assertIn("denyRead", r.stdout + r.stderr)


class DocSyncAuditTest(unittest.TestCase):
    def test_force_gate_documented_with_approval_rule(self):
        for rel in ("SKILL.md", "README.md"):
            text = " ".join(read(rel).split())
            self.assertIn("--force-gate", text, rel)
            self.assertIn("승인 없이", text, rel)
            self.assertIn("preflight", text, rel)

    def test_skill_description_typo_fixed(self):
        self.assertNotIn("( gate", read("SKILL.md"))

    def test_readme_tree_has_ci_yml_and_license_note(self):
        readme = read("README.md")
        self.assertIn(".github/workflows/ci.yml", readme)
        self.assertIn("생성물", readme)
        self.assertIn("사용자 프로젝트", readme)

    def test_network_commands_template_in_sync(self):
        # 템플릿은 복제하지 않고 렌더 때 주입받는다 (R-9)
        self.assertIn("__NETWORK_COMMANDS__", rh.PROTECT_PATHS_TEMPLATE)
        seed = {"permission": {"deny_paths": [".env"],
                               "deny_commands": [],
                               "network": "deny"}}
        rendered = rh.render_protect_paths(seed)
        self.assertNotIn("__NETWORK_COMMANDS__", rendered)
        for name in rh.NETWORK_COMMANDS:
            self.assertIn(f"'{name}'", rendered)

    def test_spec_seed_invalid_mode_rejected(self):
        with tempfile.TemporaryDirectory() as td:
            proj = os.path.join(td, "proj")
            os.makedirs(proj)
            spec = os.path.join(td, "spec-seed.yaml")
            with open(os.path.join(
                    ROOT, "examples", "spec-seed.example.yaml"),
                    encoding="utf-8") as fh:
                text = fh.read()
            if "interview:" in text:
                text = text.replace("interview:",
                                    "interview:\n  mode: bogusmode", 1)
            else:
                text += "\ninterview:\n  mode: bogusmode\n"
            write(spec, text)
            r = run("render_specs.py", spec, "--project-dir", proj)
            self.assertNotEqual(r.returncode, 0, r.stdout + r.stderr)
            self.assertIn("interview.mode", r.stdout + r.stderr)


if __name__ == "__main__":
    unittest.main()
