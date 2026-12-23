"""v0.9.8 추가: 랄프 방식 개발 선택을 스펙 확정 게이트에서 묻는다.

- 게이트 통과 시 TDD 모드와 함께 구현 방식을 묻는다:
  일반 구현(interactive, 선권고) / 랄프 루프 자율 개발(ralph)
- 랄프 선택 시 진행 상황 보고 주기도 그 자리에서 묻고
  seed implementation.ralph_report_interval(--report-every 값)에 기록
- 선택 결과는 seed implementation.mode에 기록하고 mode_confirmed: true로
  재렌더. 기존 seed에 mode가 있고 mode_confirmed가 없으면 확정으로 보고
  다시 묻지 않는다. mode 자체가 없으면 미확정으로 보고 안내를 생성한다
- 생성 문서(CLAUDE.md/AGENTS.md) 구현 착수 전 확인 안내에 반영
- 랄프 실행 자체와 PR 단계 연동은 유지
"""
import os
os.environ.setdefault("PYTHONIOENCODING", "utf-8")
import json
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPTS = os.path.join(ROOT, "scripts")
sys.path.insert(0, SCRIPTS)


def read(rel):
    with open(os.path.join(ROOT, rel), encoding="utf-8") as f:
        return f.read()


def run(script, *args, cwd=None):
    return subprocess.run(
        [sys.executable, os.path.join(SCRIPTS, script), *args],
        capture_output=True, text=True, encoding="utf-8", cwd=cwd)


class TestImplementationHelper(unittest.TestCase):
    def test_unconfirmed_when_flag_false(self):
        from _gate import implementation_confirmed
        self.assertFalse(implementation_confirmed(
            {"implementation": {"mode": "interactive",
                                "mode_confirmed": False}}))

    def test_existing_value_without_flag_is_confirmed(self):
        from _gate import implementation_confirmed
        self.assertTrue(implementation_confirmed(
            {"implementation": {"mode": "ralph"}}))
        self.assertTrue(implementation_confirmed(
            {"implementation": {"mode": "interactive"}}))

    def test_missing_mode_is_unconfirmed(self):
        from _gate import implementation_confirmed
        self.assertFalse(implementation_confirmed({"implementation": {}}))
        self.assertFalse(implementation_confirmed({}))

    def test_flag_true_is_confirmed(self):
        from _gate import implementation_confirmed
        self.assertTrue(implementation_confirmed(
            {"implementation": {"mode": "ralph", "mode_confirmed": True}}))

    def test_normalize_defaults_and_interval(self):
        from _gate import normalize_implementation
        self.assertEqual(normalize_implementation({}),
                         {"mode": "interactive", "mode_confirmed": False,
                          "ralph_report_interval": 0,
                          "ralph_max_iterations": None,
                          "ralph_max_attempts": None,
                          "cross_review": "codex",
                          "cross_review_confirmed": False,
                          "orchestration": "sequential",
                          "orchestration_confirmed": False})
        self.assertEqual(
            normalize_implementation({"implementation": {
                "mode": "ralph", "mode_confirmed": True,
                "ralph_report_interval": 3}}),
            {"mode": "ralph", "mode_confirmed": True,
             "ralph_report_interval": 3,
                          "ralph_max_iterations": None,
                          "ralph_max_attempts": None,
             "cross_review": "codex",
             "cross_review_confirmed": False,
                          "orchestration": "sequential",
                          "orchestration_confirmed": False})
        # 깨진 값은 방어적으로 기본값
        bad = normalize_implementation({"implementation": {
            "mode": "auto", "ralph_report_interval": -1}})
        self.assertEqual(bad["mode"], "interactive")
        self.assertEqual(bad["ralph_report_interval"], 0)


class TestSeedValidation(unittest.TestCase):
    def _errors(self, impl):
        from _gate import validate_seed_structure
        seed = {"project": {"name": "x"},
                "topology": {"kind": "single"},
                "autonomy": {"level": "ask"},
                "implementation": impl}
        errors, _ = validate_seed_structure(seed)
        return [e for e in errors if "implementation" in e]

    def test_valid_modes(self):
        self.assertEqual(self._errors({"mode": "interactive"}), [])
        self.assertEqual(self._errors(
            {"mode": "ralph", "mode_confirmed": True,
             "ralph_report_interval": 2}), [])

    def test_invalid_mode_rejected(self):
        self.assertTrue(self._errors({"mode": "auto"}))

    def test_invalid_interval_rejected(self):
        self.assertTrue(self._errors(
            {"mode": "ralph", "ralph_report_interval": -1}))
        self.assertTrue(self._errors(
            {"mode": "ralph", "ralph_report_interval": "자주"}))
        self.assertTrue(self._errors(
            {"mode": "ralph", "mode_confirmed": "yes"}))


class TestDocsGate(unittest.TestCase):
    def test_skill_asks_at_gate_not_before_ralph(self):
        skill = read("SKILL.md")
        self.assertIn("implementation.mode", skill)
        self.assertIn("일반 구현", skill)
        self.assertNotIn("랄프 루프를 시작하기 전에는 진행 상황 보고 주기를 먼저 묻는다",
                         skill)

    def test_requirement_create_gate_step(self):
        doc = read("references/requirement-create.md")
        self.assertIn("implementation.mode", doc)
        self.assertIn("ralph_report_interval", doc)

    def test_skill_ralph_token_warning_and_reconfirm(self):
        skill = read("SKILL.md")
        self.assertIn("토큰", skill)
        self.assertIn("한 번 더 확인", skill)

    def test_init_seed_default_unconfirmed(self):
        init = read("scripts/init_seed.py")
        self.assertIn("mode: interactive", init)
        self.assertIn("mode_confirmed: false", init)


class TestRenderNotice(unittest.TestCase):
    def _render(self, seed_text):
        tmp = tempfile.mkdtemp()
        seed = os.path.join(tmp, "harness-seed.yaml")
        with open(seed, "w", encoding="utf-8") as f:
            f.write(seed_text)
        out = os.path.join(tmp, "proj")
        os.makedirs(out)
        r = run("render_harness.py", seed, "--project-dir", out)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        with open(os.path.join(out, "CLAUDE.md"), encoding="utf-8") as f:
            claude = f.read()
        with open(os.path.join(out, ".harness", "policy.json"),
                  encoding="utf-8") as f:
            policy = json.load(f)
        return claude, policy, out, seed

    def _example(self):
        return read("examples/harness-seed.example.yaml")

    def test_unconfirmed_seed_renders_ask_notice(self):
        claude, policy, _, _ = self._render(self._example())
        self.assertIn("구현 방식 선택", claude)
        self.assertIn("일반 구현(선권고", claude)
        self.assertIn("implementation.mode", claude)
        self.assertIn("ralph_report_interval", claude)
        self.assertIn("토큰", claude)
        self.assertIn("한 번 더 확인", claude)
        self.assertEqual(policy["implementation"]["mode"], "interactive")
        self.assertFalse(policy["implementation"]["mode_confirmed"])

    def test_confirmed_ralph_no_ask_notice(self):
        text = self._example().replace(
            "  mode: interactive", "  mode: ralph", 1).replace(
            "  mode_confirmed: false", "  mode_confirmed: true", 1).replace(
            "  ralph_report_interval: 0", "  ralph_report_interval: 3", 1)
        claude, policy, out, seed = self._render(text)
        self.assertNotIn("구현 방식 선택", claude)
        self.assertIn("랄프 루프 자율 개발", claude)
        self.assertIn("--report-every 3", claude)
        self.assertEqual(policy["implementation"],
                         {"mode": "ralph", "mode_confirmed": True,
                          "ralph_report_interval": 3,
                          "ralph_max_iterations": None,
                          "ralph_max_attempts": None,
                          "cross_review": "codex",
                          "cross_review_confirmed": False,
                          "orchestration": "sequential",
                          "orchestration_confirmed": False})
        import shutil
        shutil.copy(seed, os.path.join(out, "harness-seed.yaml"))
        r = run("doctor.py", out)
        self.assertIn("FAIL 0", r.stdout, r.stdout + r.stderr)

    def test_legacy_seed_without_implementation_asks_once(self):
        # 구버전 seed: implementation 절 자체가 없으면 미확정으로 안내 생성
        lines, skip = [], False
        for ln in self._example().splitlines():
            if ln.startswith("implementation:"):
                skip = True
                continue
            if skip and ln.startswith("  "):
                continue
            skip = False
            lines.append(ln)
        claude, policy, _, _ = self._render("\n".join(lines) + "\n")
        self.assertIn("구현 방식 선택", claude)
        self.assertFalse(policy["implementation"]["mode_confirmed"])


if __name__ == "__main__":
    unittest.main()
