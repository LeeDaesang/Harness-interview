"""v0.10.0 서브에이전트 모델 상속·상향 승인 회귀 테스트.

기본은 사용자가 현재 쓰는 모델 상속이다. 티어 구분이나 reviewer 등
검증 역할 상향은 seed의 명시 승인 기록이 있을 때만 적용하고, 승인이
없거나 불완전하면 상속으로 되돌린다.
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
sys.path.insert(0, SCRIPTS)


def run(script, *args):
    return subprocess.run(
        [sys.executable, os.path.join(SCRIPTS, script), *args],
        capture_output=True, text=True, encoding="utf-8")


def read(rel):
    with open(os.path.join(ROOT, rel), encoding="utf-8") as fh:
        return fh.read()


APPROVAL = """  model_upgrade_approval:
    approved: true
    scope: {scope}
    approver: "팀장"
    approved_at: "2026-12-21"
    reason: "낮은 현재 모델의 검증 품질 보완을 승인함"
"""


class ModelInheritRenderTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.proj = os.path.join(self.tmp.name, "proj")
        os.makedirs(self.proj)
        with open(EXAMPLE_SEED, encoding="utf-8") as fh:
            self.seed_text = fh.read()

    def tearDown(self):
        self.tmp.cleanup()

    def render(self, text):
        seed = os.path.join(self.proj, "harness-seed.yaml")
        with open(seed, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(text)
        return run("render_harness.py", seed, "--project-dir", self.proj)

    def agent_text(self, name):
        path = os.path.join(self.proj, ".claude", "agents", name + ".md")
        with open(path, encoding="utf-8") as fh:
            return fh.read()

    def policy(self):
        path = os.path.join(self.proj, ".harness", "policy.json")
        with open(path, encoding="utf-8") as fh:
            return json.load(fh)

    def with_cost(self, *lines):
        text = self.seed_text.replace(
            "  model_policy: inherit   # 현재 사용자가 쓰는 모델 상속(선권고). tiered는 상위 모델 승인 기록 필요\n"
            "  verification_model_tier: inherit   # reviewer 등 검증 역할만 standard/deep 상향 시 선택, 명시 승인 필요\n",
            "".join(lines))
        self.assertNotEqual(text, self.seed_text)
        return text

    def test_example_defaults_to_inherit_for_agent_and_reviewer(self):
        result = self.render(self.seed_text)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("model: inherit", self.agent_text("contract-reviewer"))
        self.assertIn("model: inherit", self.agent_text("reviewer"))
        self.assertEqual(self.policy()["cost"]["model_policy"], "inherit")
        self.assertEqual(
            self.policy()["cost"]["verification_model_tier"], "inherit")

    def test_unspecified_and_single_policies_inherit_current_model(self):
        for lines in ([], ["  model_policy: single\n"]):
            with self.subTest(lines=lines):
                result = self.render(self.with_cost(*lines))
                self.assertEqual(
                    result.returncode, 0, result.stdout + result.stderr)
                self.assertIn(
                    "model: inherit", self.agent_text("contract-reviewer"))
                self.assertIn("model: inherit", self.agent_text("reviewer"))
                self.assertNotIn("model: sonnet", self.agent_text("reviewer"))

    def test_tiered_without_approval_falls_back_to_inherit(self):
        result = self.render(self.with_cost("  model_policy: tiered\n"))
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("model: inherit", self.agent_text("contract-reviewer"))
        self.assertIn("model: inherit", self.agent_text("reviewer"))
        self.assertIn("승인", result.stdout + result.stderr)
        self.assertEqual(
            self.policy()["cost"]["effective_model_policy"], "inherit")

    def test_tiered_with_explicit_approval_uses_tiers(self):
        text = self.with_cost(
            "  model_policy: tiered\n", APPROVAL.format(scope="tiered"))
        result = self.render(text)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("model: sonnet", self.agent_text("contract-reviewer"))
        self.assertIn("model: sonnet", self.agent_text("reviewer"))
        self.assertEqual(
            self.policy()["cost"]["effective_model_policy"], "tiered")
        self.assertTrue(
            self.policy()["cost"]["model_upgrade_approval"]["approved"])

    def test_verification_upgrade_requires_approval(self):
        text = self.with_cost(
            "  model_policy: inherit\n",
            "  verification_model_tier: deep\n")
        result = self.render(text)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("model: inherit", self.agent_text("reviewer"))
        self.assertIn("승인", result.stdout + result.stderr)

    def test_verification_only_upgrade_with_approval(self):
        text = self.with_cost(
            "  model_policy: inherit\n",
            "  verification_model_tier: deep\n",
            APPROVAL.format(scope="verification"))
        text = text.replace(
            "agents:\n  - {name: contract-reviewer, role: \"서비스 간 계약 변경의 영향 범위 검토\", model_tier: standard, verification: true}",
            "agents:\n"
            "  - {name: contract-reviewer, role: \"서비스 간 계약 변경의 영향 범위 검토\", model_tier: standard, verification: true}\n"
            "  - {name: explorer, role: \"코드 탐색\", model_tier: deep}")
        result = self.render(text)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("model: opus", self.agent_text("reviewer"))
        self.assertIn("model: opus", self.agent_text("contract-reviewer"))
        self.assertIn("model: inherit", self.agent_text("explorer"))

    def test_incomplete_or_wrong_scope_approval_falls_back(self):
        incomplete = APPROVAL.format(scope="verification").replace(
            'approver: "팀장"', 'approver: ""')
        wrong_scope = APPROVAL.format(scope="tiered")
        for approval in (incomplete, wrong_scope):
            with self.subTest(approval=approval):
                text = self.with_cost(
                    "  model_policy: inherit\n",
                    "  verification_model_tier: standard\n",
                    approval)
                result = self.render(text)
                self.assertEqual(
                    result.returncode, 0, result.stdout + result.stderr)
                self.assertIn("model: inherit", self.agent_text("reviewer"))

    def test_codex_instructions_use_current_model_and_approval_rule(self):
        result = self.render(self.seed_text)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        with open(os.path.join(self.proj, "AGENTS.md"),
                  encoding="utf-8") as fh:
            agents = fh.read()
        self.assertIn("현재 사용자가 쓰는 모델", agents)
        self.assertIn("상위 모델", agents)
        self.assertIn("승인", agents)

    def test_doctor_accepts_inherit_and_detects_reviewer_mismatch(self):
        result = self.render(self.seed_text)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        doctor = run("doctor.py", self.proj)
        self.assertEqual(doctor.returncode, 0, doctor.stdout + doctor.stderr)
        self.assertIn("FAIL 0", doctor.stdout)
        reviewer = os.path.join(
            self.proj, ".claude", "agents", "reviewer.md")
        with open(reviewer, encoding="utf-8") as fh:
            body = fh.read().replace("model: inherit", "model: opus")
        with open(reviewer, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(body)
        doctor = run("doctor.py", self.proj)
        self.assertNotEqual(doctor.returncode, 0)
        self.assertIn("reviewer", doctor.stdout + doctor.stderr)


class ModelPolicyGateTest(unittest.TestCase):
    def setUp(self):
        import _gate
        self.gate = _gate

    def seed(self, cost, agents=None):
        return {"cost": cost, "agents": agents or []}

    def errors(self, seed):
        errors, _warnings = self.gate.validate_seed_structure(seed)
        return "\n".join(errors)

    def warnings(self, seed):
        _errors, warnings = self.gate.validate_seed_structure(seed)
        return "\n".join(warnings)

    def test_gate_accepts_inherit_verification_and_approval(self):
        seed = self.seed({
            "model_policy": "inherit",
            "verification_model_tier": "deep",
            "model_upgrade_approval": {
                "approved": True, "scope": "verification",
                "approver": "팀장", "approved_at": "2026-12-21",
                "reason": "낮은 현재 모델의 검증 품질 보완을 승인함",
            },
        }, [{"name": "checker", "role": "검증", "verification": True}])
        self.assertNotIn("model_policy", self.errors(seed))
        self.assertNotIn("verification_model_tier", self.errors(seed))
        self.assertNotIn("model_upgrade_approval", self.errors(seed))
        self.assertNotIn("agents[0].verification", self.errors(seed))

    def test_gate_rejects_invalid_model_policy_values(self):
        seed = self.seed({
            "model_policy": "always-opus",
            "verification_model_tier": "fast",
            "model_upgrade_approval": {
                "approved": "yes", "scope": "everything",
                "approver": 3, "approved_at": "2999-01-01",
                "reason": "짧음",
            },
        }, [{"name": "checker", "role": "검증", "verification": "yes"}])
        errors = self.errors(seed)
        for field in ("cost.model_policy",
                      "cost.verification_model_tier",
                      "agents[0].verification"):
            self.assertIn(field, errors)
        # 불완전한 승인 기록은 렌더 차단이 아니라 상향 무효화+경고다.
        self.assertIn("cost.model_upgrade_approval", self.warnings(seed))


class ModelInheritDocsTest(unittest.TestCase):
    def test_init_seed_defaults_to_inherit(self):
        text = read("scripts/init_seed.py")
        self.assertIn("model_policy: inherit", text)
        self.assertIn("verification_model_tier: inherit", text)
        self.assertIn("model_upgrade_approval", text)

    def test_interview_warns_about_low_current_model(self):
        text = read("references/interview-dimensions.md")
        for word in ("현재 모델 상속", "낮은 모델", "reviewer",
                     "검증 품질", "명시 승인", "model_upgrade_approval",
                     "승인 없으면"):
            self.assertIn(word, text)

    def test_schema_and_generation_rules_document_approval(self):
        schema = read("references/harness-seed-schema.md")
        rules = read("references/generation-rules.md")
        for text in (schema, rules):
            self.assertIn("model: inherit", text)
            self.assertIn("verification_model_tier", text)
            self.assertIn("model_upgrade_approval", text)
            self.assertIn("승인 없으면", text)


if __name__ == "__main__":
    unittest.main()
