"""전수감사 P1 render 쪽 회귀 테스트.

1. 공허 verify 변형 (cd fallback·함수 재정의·PYTEST_ADDOPTS·
   --exit-zero·필터 0건 러너·정보 전용 명령)
5. network=ask 래퍼 경유 승인 우회
6. 하네스 상태 파일 보호·settings.local.json·보존 권한 세탁 방지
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


def load_seed_example():
    import render_harness as rh
    path = os.path.join(ROOT, "examples", "harness-seed.example.yaml")
    if not os.path.exists(path):
        for name in os.listdir(os.path.join(ROOT, "examples")):
            if name.endswith(".yaml"):
                path = os.path.join(ROOT, "examples", name)
                break
    return rh, rh.load_seed(path), path


class VacuousAuditVariantTest(unittest.TestCase):
    def test_variants_blocked(self):
        import render_harness as rh
        for cmd in (
                "pytest || cd /tmp",
                "pytest || cd ..",
                "pytest || cd /",
                "pytest() { true; }; pytest",
                "function pytest { true; }; pytest",
                "alias pytest=true; pytest",
                "PYTEST_ADDOPTS=--collect-only pytest",
                "PYTEST_ADDOPTS='--ignore=tests' python3 -m pytest",
                "pytest -k 'not test_a and not test_b'",
                "mvn test -Dmaven.test.failure.ignore=true",
                "ruff check . --exit-zero",
                "eslint . --exit-zero",
                "go test -run '^$' ./...",
                "go test -run TestNothing ./...",
                "cargo test nonexistent_xyz",
                "jest -t nonexistent_xyz",
                "python3 -m unittest -k nonexistent_xyz",
                "python3 -c 'import os; os.system(\"pytest\")'",
                "python3 -c 'import subprocess; subprocess.run([\"pytest\"])'",
                "pip list",
                "docker ps",
                "find . -name '*.py'",
        ):
            self.assertTrue(rh._vacuous_cmd(cmd), cmd)

    def test_normal_not_flagged(self):
        import render_harness as rh
        for cmd in (
                "pytest",
                "pytest -k 'not slow'",
                "pytest -k 'not test_slow'",
                "go test ./...",
                "go test ./... && go test -run TestOrder ./...",
                "cargo test",
                "cargo test && cargo test order",
                "jest",
                "python3 -m unittest",
                "pip check",
                "docker build .",
                "find . -name '*.py' -exec grep -q TODO {} +",
                "mvn test -Dtest=OrderTest",
                "mvn test -Dmaven.test.failure.ignore=false",
                "python3 -c 'import subprocess,sys; "
                "sys.exit(subprocess.run([\"pytest\"]).returncode)'",
                "cd backend && pytest",
                "pytest || cd /nonexistent-dir-xyz",
        ):
            self.assertFalse(rh._vacuous_cmd(cmd), cmd)


def run_hook(seed, payload):
    import render_harness as rh
    with tempfile.TemporaryDirectory() as td:
        hook = os.path.join(td, "protect_paths.py")
        with open(hook, "w", encoding="utf-8", newline="\n") as f:
            f.write(rh.render_protect_paths(seed))
        proc = subprocess.run(
            [sys.executable, hook], input=json.dumps(payload),
            capture_output=True, text=True, encoding="utf-8", cwd=td)
        return proc.returncode, proc.stderr


class NetworkAskWrapperTest(unittest.TestCase):
    def _seed(self, network):
        rh, seed, _ = load_seed_example()
        seed.setdefault("permission", {})["network"] = network
        return seed

    def test_wrapper_network_blocked_in_ask(self):
        seed = self._seed("ask")
        for cmd in ("bash -c 'wget https://example.com/x'",
                    "env wget https://example.com/x",
                    "sudo wget https://example.com/x",
                    "echo x | xargs wget",
                    "FOO=bar wget https://example.com/x",
                    "cd /tmp && wget https://example.com/x",
                    "X=wget; $X https://example.com/x"):
            code, err = run_hook(seed, {"tool_name": "Bash",
                                        "tool_input": {"command": cmd}})
            self.assertEqual(code, 2, cmd + " / " + err)

    def test_direct_network_allowed_in_ask(self):
        # 직접 형태는 settings ask 규칙이 승인 요청을 담당한다.
        seed = self._seed("ask")
        code, err = run_hook(seed, {"tool_name": "Bash", "tool_input": {
            "command": "wget https://example.com/x"}})
        self.assertEqual(code, 0, err)
        code, err = run_hook(seed, {"tool_name": "Bash", "tool_input": {
            "command": "echo wget"}})
        self.assertEqual(code, 0, err)


class StateFileProtectionTest(unittest.TestCase):
    def _seed(self):
        rh, seed, _ = load_seed_example()
        return seed

    def test_state_write_tools_blocked(self):
        seed = self._seed()
        for target in (".claude/settings.json",
                       ".claude/settings.local.json",
                       ".claude/hooks/protect_paths.py",
                       ".codex/hooks.json",
                       ".codex/config.toml",
                       "verify.sh",
                       ".harness/policy.json",
                       ".harness/manifest.yaml",
                       ".mcp.json"):
            code, err = run_hook(seed, {"tool_name": "Edit", "tool_input": {
                "file_path": target}})
            self.assertEqual(code, 2, target + " / " + err)

    def test_state_read_and_normal_edit_allowed(self):
        seed = self._seed()
        code, err = run_hook(seed, {"tool_name": "Read", "tool_input": {
            "file_path": ".claude/settings.json"}})
        self.assertEqual(code, 0, err)
        code, err = run_hook(seed, {"tool_name": "Edit", "tool_input": {
            "file_path": "src/app.py"}})
        self.assertEqual(code, 0, err)
        # seed는 인터뷰가 기록하는 선언 경로라 Edit을 막지 않는다.
        code, err = run_hook(seed, {"tool_name": "Edit", "tool_input": {
            "file_path": "harness-seed.yaml"}})
        self.assertEqual(code, 0, err)

    def test_state_bash_write_blocked_read_allowed(self):
        seed = self._seed()
        for cmd in ("echo x > .claude/settings.local.json",
                    "echo x >> verify.sh",
                    "cp /tmp/x .claude/settings.json",
                    "rm .claude/hooks/protect_paths.py",
                    "sed -i 's/a/b/' .harness/policy.json",
                    "tee .mcp.json < /tmp/x"):
            code, err = run_hook(seed, {"tool_name": "Bash",
                                        "tool_input": {"command": cmd}})
            self.assertEqual(code, 2, cmd + " / " + err)
        code, err = run_hook(seed, {"tool_name": "Bash", "tool_input": {
            "command": "cat .claude/settings.json"}})
        self.assertEqual(code, 0, err)

    def test_apply_patch_state_blocked(self):
        seed = self._seed()
        patch = ("*** Begin Patch\n*** Update File: verify.sh\n"
                 "@@\n-x\n+y\n*** End Patch\n")
        code, err = run_hook(seed, {"tool_name": "apply_patch",
                                    "tool_input": {"command": patch}})
        self.assertEqual(code, 2, err)


class PreservedLaunderingTest(unittest.TestCase):
    def test_rerender_does_not_record_new_allow(self):
        rh, seed, seed_path = load_seed_example()
        with tempfile.TemporaryDirectory() as td:
            rc = rh.main([seed_path, "--project-dir", td])
            self.assertEqual(rc, 0)
            settings_path = os.path.join(td, ".claude", "settings.json")
            with open(settings_path, encoding="utf-8") as f:
                settings = json.load(f)
            settings.setdefault("permissions", {}).setdefault(
                "allow", []).append("Bash(python3:*)")
            with open(settings_path, "w", encoding="utf-8") as f:
                json.dump(settings, f)
            # settings.local.json 광역 allow도 기록·경고 대상이어야 한다.
            local_path = os.path.join(td, ".claude", "settings.local.json")
            with open(local_path, "w", encoding="utf-8") as f:
                json.dump({"permissions": {"allow": ["mcp__*"]}}, f)
            rc = rh.main([seed_path, "--project-dir", td])
            self.assertEqual(rc, 0)
            with open(os.path.join(td, ".harness", "policy.json"),
                      encoding="utf-8") as f:
                policy = json.load(f)
            preserved = policy.get("preserved") or {}
            self.assertNotIn("Bash(python3:*)",
                             preserved.get("settings_allow") or [])
            # 렌더 이후 생긴 local allow도 승인 없이는 기록하지 않는다.
            self.assertNotIn("mcp__*",
                             preserved.get("settings_local_allow") or [])
            # 명시 승인 플래그로만 새 보존 권한을 기록한다.
            rc = rh.main([seed_path, "--project-dir", td,
                          "--accept-preserved"])
            self.assertEqual(rc, 0)
            with open(os.path.join(td, ".harness", "policy.json"),
                      encoding="utf-8") as f:
                policy = json.load(f)
            self.assertIn("Bash(python3:*)",
                          (policy.get("preserved") or {}).get(
                              "settings_allow") or [])
            self.assertIn("mcp__*",
                          (policy.get("preserved") or {}).get(
                              "settings_local_allow") or [])


class GitattributesTest(unittest.TestCase):
    def test_generated_text_eol_lf(self):
        rh, seed, _ = load_seed_example()
        files = rh.plan(seed, [])
        attrs = files[".gitattributes"]
        for needle in ("*.sh text eol=lf", ".claude/** text eol=lf",
                       ".harness/** text eol=lf", "verify.sh text eol=lf",
                       "harness-seed.yaml text eol=lf"):
            self.assertIn(needle, attrs)


if __name__ == "__main__":
    unittest.main()
