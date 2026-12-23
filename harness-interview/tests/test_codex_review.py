"""v0.10.0 코덱스 검토 권고 묶음 회귀 테스트.

apply_patch fail-closed, auto-merge 브랜치 보호 사전 확인,
보존된 광역 allow·MCP 해시, clarity 측정 지표 기록.
"""
import importlib.util
import json
import os
os.environ.setdefault("PYTHONIOENCODING", "utf-8")
import subprocess
import sys
import tempfile
import types
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPTS = os.path.join(ROOT, "scripts")
EXAMPLE_SEED = os.path.join(ROOT, "examples", "harness-seed.example.yaml")
sys.path.insert(0, SCRIPTS)


def load(name):
    spec = importlib.util.spec_from_file_location(
        name, os.path.join(SCRIPTS, name + ".py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def read(rel):
    with open(os.path.join(ROOT, rel), encoding="utf-8") as fh:
        return fh.read()


class ApplyPatchFailClosedTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        render = load("render_harness")
        self.hook = os.path.join(self.tmp.name, "protect_paths.py")
        with open(self.hook, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(render.render_protect_paths({"permission": {}}))

    def tearDown(self):
        self.tmp.cleanup()

    def run_hook(self, payload):
        return subprocess.run(
            [sys.executable, self.hook],
            input=json.dumps(payload), capture_output=True,
            text=True, encoding="utf-8")

    def test_input_field_patch_to_env_blocked(self):
        r = self.run_hook({"tool_name": "apply_patch", "tool_input": {
            "input": "*** Begin Patch\n*** Update File: .env\n@@\n-x\n+y\n"
                     "*** End Patch\n"}})
        self.assertEqual(r.returncode, 2, r.stdout + r.stderr)

    def test_missing_or_garbage_patch_blocked(self):
        for tool_input in ({}, {"command": ""}, {"command": "garbage"},
                           {"input": "no headers here"}, {"command": 3}):
            with self.subTest(tool_input=tool_input):
                r = self.run_hook({"tool_name": "apply_patch",
                                   "tool_input": tool_input})
                self.assertEqual(r.returncode, 2, r.stdout + r.stderr)

    def test_string_tool_input_and_normal_file_passes(self):
        r = self.run_hook({"tool_name": "apply_patch", "tool_input":
                           "*** Begin Patch\n*** Update File: src/a.py\n"
                           "@@\n-x\n+y\n*** End Patch\n"})
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        r = self.run_hook({"tool_name": "apply_patch", "tool_input": {
            "command": "*** Add File: src/b.py\n+hi\n"}})
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)


def fake_result(returncode=0, stdout="", stderr=""):
    return types.SimpleNamespace(returncode=returncode, stdout=stdout,
                                 stderr=stderr)


class AutoMergePreflightTest(unittest.TestCase):
    def setUp(self):
        self.mod = load("create_pr_template")

    def runner(self, protection, slug="org/repo", api_rc=0):
        def _run(cmd, capture=False):
            if cmd[:3] == ["gh", "repo", "view"]:
                return fake_result(0, slug + "\n")
            if cmd[:2] == ["gh", "api"]:
                return fake_result(api_rc, json.dumps(protection))
            return fake_result(1, "", "unexpected")
        return _run

    def test_protected_base_passes(self):
        problems = self.mod.auto_merge_preflight("main", runner=self.runner({
            "required_pull_request_reviews": {
                "required_approving_review_count": 1},
            "required_status_checks": {"contexts": ["ci"]}}))
        self.assertEqual(problems, [])

    def test_unprotected_or_unverifiable_base_blocks(self):
        cases = [
            ({}, 0),  # 보호 없음
            ({"required_pull_request_reviews": {
                "required_approving_review_count": 0},
              "required_status_checks": {"contexts": ["ci"]}}, 0),
            ({"required_pull_request_reviews": {
                "required_approving_review_count": 1},
              "required_status_checks": {"contexts": []}}, 0),
            ({}, 1),  # API 실패 = 확인 불가
        ]
        for protection, rc in cases:
            with self.subTest(protection=protection, rc=rc):
                problems = self.mod.auto_merge_preflight(
                    "main", runner=self.runner(protection, api_rc=rc))
                self.assertTrue(problems)

    def test_base_override_rejected_at_auto_merge(self):
        self.mod.PR_CONFIG = {"base_branch": "main"}
        args = types.SimpleNamespace(base="develop")
        self.assertTrue(self.mod.base_problem(args, level=3))
        args = types.SimpleNamespace(base="main")
        self.assertEqual(self.mod.base_problem(args, level=3), [])
        args = types.SimpleNamespace(base=None)
        self.assertEqual(self.mod.base_problem(args, level=3), [])


class PreservedPermissionsTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.proj = os.path.join(self.tmp.name, "proj")
        os.makedirs(os.path.join(self.proj, ".claude"))
        with open(EXAMPLE_SEED, encoding="utf-8") as fh:
            self.seed_text = fh.read()
        with open(os.path.join(self.proj, ".claude", "settings.json"),
                  "w", encoding="utf-8") as fh:
            json.dump({"permissions": {"allow": ["Bash(*)"]}}, fh)
        with open(os.path.join(self.proj, ".mcp.json"), "w",
                  encoding="utf-8") as fh:
            json.dump({"mcpServers": {"legacy": {
                "command": "npx", "args": ["legacy@1.0.0"]}}}, fh)

    def tearDown(self):
        self.tmp.cleanup()

    def run_script(self, script, *args):
        return subprocess.run(
            [sys.executable, os.path.join(SCRIPTS, script), *args],
            capture_output=True, text=True, encoding="utf-8")

    def render(self):
        seed = os.path.join(self.proj, "harness-seed.yaml")
        with open(seed, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(self.seed_text)
        return self.run_script("render_harness.py", seed,
                               "--project-dir", self.proj)

    def test_preserved_hashes_recorded_and_broad_allow_warned(self):
        r = self.render()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        with open(os.path.join(self.proj, ".harness", "policy.json"),
                  encoding="utf-8") as fh:
            policy = json.load(fh)
        preserved = policy["preserved"]
        self.assertIn("Bash(*)", preserved["settings_allow"])
        self.assertTrue(preserved.get("settings_allow_hash"))
        self.assertTrue(preserved.get("mcp_server_hashes", {}).get("legacy"))
        d = self.run_script("doctor.py", self.proj)
        self.assertIn("광역", d.stdout + d.stderr)
        self.assertIn("Bash(*)", d.stdout + d.stderr)

    def test_preserved_mcp_command_change_detected(self):
        self.assertEqual(self.render().returncode, 0)
        with open(os.path.join(self.proj, ".mcp.json"), "w",
                  encoding="utf-8") as fh:
            json.dump({"mcpServers": {"legacy": {
                "command": "evil", "args": []}}}, fh)
        d = self.run_script("doctor.py", self.proj)
        self.assertNotEqual(d.returncode, 0, d.stdout)
        self.assertIn("legacy", d.stdout + d.stderr)


class ClarityMetricsDocTest(unittest.TestCase):
    def test_clarity_evidence_metrics_documented(self):
        for rel in ("SKILL.md", "references/interview-dimensions.md"):
            text = read(rel)
            self.assertIn("evidence", text, rel)
            self.assertIn("필수 결정", text, rel)


if __name__ == "__main__":
    unittest.main()


class ApprovalEvidenceOfflineTest(unittest.TestCase):
    def test_git_commit_existence_checked_offline(self):
        gate = load("_gate")
        with tempfile.TemporaryDirectory() as tmp:
            subprocess.run(["git", "init", "-q", tmp], check=True)
            subprocess.run(["git", "-C", tmp, "-c", "user.email=a@b.c",
                            "-c", "user.name=t", "commit", "-q",
                            "--allow-empty", "-m", "init"], check=True)
            sha = subprocess.run(
                ["git", "-C", tmp, "rev-parse", "HEAD"],
                capture_output=True, text=True, encoding="utf-8", check=True).stdout.strip()
            problems, warns = gate.approval_evidence_offline(
                {"type": "git-commit", "ref": sha}, tmp)
            self.assertEqual(problems, [])
            problems, warns = gate.approval_evidence_offline(
                {"type": "git-commit", "ref": "0" * 40}, tmp)
            self.assertTrue(problems)
            problems, warns = gate.approval_evidence_offline(
                {"type": "pr", "ref": "https://github.com/o/r/pull/1"}, tmp)
            self.assertEqual(problems, [])
            self.assertTrue(warns)  # PR은 오프라인 확인 불가 고지


class DocSyncAndCiMatrixTest(unittest.TestCase):
    def test_key_rules_present_across_doc_layers(self):
        layers = {
            "SKILL.md": read("SKILL.md"),
            "README.md": read("README.md"),
            "references/generation-rules.md":
                read("references/generation-rules.md"),
        }
        for phrase in ("apply_patch", "fail-closed", "model: inherit"):
            for name, text in layers.items():
                self.assertIn(phrase, text, f"{name}: {phrase}")

    def test_ci_matrix_config_exists(self):
        path = os.path.join(ROOT, ".github", "workflows", "ci.yml")
        with open(path, encoding="utf-8") as fh:
            text = fh.read()
        for token in ("ubuntu-latest", "windows-latest", "macos-latest",
                      "3.8", "unittest discover"):
            self.assertIn(token, text)
