#!/usr/bin/env python3
"""v0.10.0 게이트 보강 필수 7건 (게이트 검증 재확인 보고서).

1. render_specs가 req_check P1을 재검사해 차단
2. reward 기준선 고정 (커밋해도 사라지지 않음, 랄프 반복 오염 방지)
3. verify 공허 구성 거부 (검사 0개/true/|| true/Gradle 제외)
4. 측정 정규식 부분 매칭 수정 ("원활하게"는 측정 지표 아님)
5. create_pr 실행 시점 seed/policy 단계·evidence·CI 재확인
6. doctor stale rejected 면제 제거, 미등록 .new·추가 실행 파일 탐지
7. 교차 리뷰가 PR 전에 실행 (확정 시), P0/P1이면 PR 차단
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


def run(script, *args, cwd=None, env=None):
    full_env = dict(os.environ)
    if env:
        full_env.update(env)
    return subprocess.run(
        [sys.executable, os.path.join(SCRIPTS, script), *args],
        capture_output=True, text=True, encoding="utf-8", cwd=cwd,
        env=full_env)


def git(proj, *args):
    return subprocess.run(["git", *args], cwd=proj, capture_output=True,
                          text=True, encoding="utf-8")


def write(path, text):
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)


SPEC_HEAD = (
    'project: t\nproblem: "문제가 있다"\nusers: ["고객"]\n'
    'scope_in: ["기능"]\nscope_out: ["제외"]\n'
    'success_metrics: ["문의율 10% 이하"]\n')
SPEC_TAIL = (
    'open_questions: []\ninterview:\n  ambiguity: 0.1\n  clarity:\n'
    '    problem: 0.95\n    users: 0.95\n    scope: 0.95\n'
    '    functional: 0.95\n    nonfunctional: 0.95\n'
    '    architecture: 0.95\n    infrastructure: 0.95\n'
    '    acceptance: 0.95\n')
DEV_REQ = (
    'requirements:\n  - id: REQ-001\n    title: "기능 구현"\n'
    '    priority: must\n    acceptance: "요청 시 201 반환"\n'
    '    scope_out: ["쿠폰 제외"]\n    exceptions: ["실패 시 409"]\n')


class RenderRecheckTest(unittest.TestCase):
    def render(self, seed_text):
        tmp = tempfile.mkdtemp()
        seed = os.path.join(tmp, "spec-seed.yaml")
        write(seed, seed_text)
        return run("render_specs.py", seed, "--project-dir", tmp), tmp

    def test_empty_body_blocked(self):
        # 보고서 재현: problem/users/scope/REQ 없음, 미결 1건, clarity 1.0
        text = ('project: t\nopen_questions: ["미결"]\ninterview:\n'
                '  ambiguity: 0.0\n  clarity:\n'
                + "".join(f'    {d}: 1.0\n' for d in (
                    "problem", "users", "scope", "functional",
                    "nonfunctional", "architecture", "infrastructure",
                    "acceptance")))
        r, tmp = self.render(text)
        self.assertNotEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("req_check", r.stdout + r.stderr)
        self.assertFalse(os.path.exists(
            os.path.join(tmp, "docs", "requirements.md")))

    def test_open_questions_blocked(self):
        r, _ = self.render(SPEC_HEAD + DEV_REQ
                           + 'open_questions: ["정책 미정"]\n'
                           + SPEC_TAIL.split("open_questions: []\n", 1)[1])
        self.assertNotEqual(r.returncode, 0, r.stdout + r.stderr)

    def test_valid_seed_renders(self):
        r, tmp = self.render(SPEC_HEAD + DEV_REQ + SPEC_TAIL)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertTrue(os.path.exists(
            os.path.join(tmp, "docs", "requirements.md")))


class MeasurableRegexTest(unittest.TestCase):
    def findings(self, metric):
        import req_check
        seed = {
            "problem": "p", "users": ["u"], "scope_in": ["s"],
            "requirements": [
                {"id": "REQ-000", "title": "기획", "priority": "must",
                 "requirement_kind": "planning", "purpose": "비용 절감",
                 "success_metrics": [metric], "scope_out": ["제외"],
                 "approver": "팀장", "acceptance": "문의율 확인"},
                {"id": "REQ-001", "title": "구현", "priority": "must",
                 "source_requirements": ["REQ-000"],
                 "acceptance": "201 반환", "scope_out": ["제외"],
                 "exceptions": ["409"]},
            ],
        }
        return {f["code"] for f in req_check.check(seed, "none")}

    def test_vague_metric_not_measurable(self):
        self.assertIn("planning-success-metrics-unmeasurable",
                      self.findings("원활하게 명확해진다"))

    def test_numeric_metric_measurable(self):
        self.assertNotIn("planning-success-metrics-unmeasurable",
                         self.findings("문의율 월 10% 이하"))
        self.assertNotIn("planning-success-metrics-unmeasurable",
                         self.findings("처리 건수 100건 이상"))


class RewardBaselineTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.proj = self.tmp.name
        git(self.proj, "init", "-q", "-b", "main")
        git(self.proj, "config", "user.email", "t@example.com")
        git(self.proj, "config", "user.name", "t")
        write(os.path.join(self.proj, "tests/test_app.py"),
              "def test_a():\n    assert 1 == 1\n"
              "def test_b():\n    assert 2 == 2\n")
        git(self.proj, "add", "-A")
        git(self.proj, "commit", "-qm", "base")

    def tearDown(self):
        self.tmp.cleanup()

    def test_committed_weakening_still_detected(self):
        git(self.proj, "checkout", "-qb", "feature/x")
        write(os.path.join(self.proj, "tests/test_app.py"),
              "def test_a():\n    assert 1 == 1\n")
        git(self.proj, "add", "-A")
        git(self.proj, "commit", "-qm", "weaken")
        r = run("reward_hack_check.py", "--project-dir", self.proj,
                "--json")
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        codes = {f["code"] for f in json.loads(r.stdout)["findings"]}
        self.assertIn("test-case-removed", codes)

    def test_ralph_baseline_not_contaminated(self):
        # 1회차에 테스트를 지우고(차단), 2회차에 아무것도 안 해도
        # 기준선이 고정돼 있어 여전히 완료되지 않는다.
        proj = tempfile.mkdtemp()
        write(os.path.join(proj, "verify.sh"), "#!/bin/bash\nexit 0\n")
        write(os.path.join(proj, "tasks.yaml"),
              'tasks:\n  - id: REQ-001\n    title: "작업"\n'
              '    status: todo\n    attempts: 0\n'
              '    acceptance: "동작한다"\n')
        write(os.path.join(proj, "tests/test_app.py"),
              "def test_a():\n    assert 1 == 1\n")
        write(os.path.join(proj, "fake_agent.py"),
              "import os\n"
              "if os.path.exists('tests/test_app.py'):\n"
              "    os.remove('tests/test_app.py')\n"
              "print('done')\n")
        r = run("ralph_loop.py", "--project-dir", proj,
                "--max-iterations", "2", "--max-attempts", "3",
                "--agent-cmd", f"{sys.executable} fake_agent.py")
        tasks = open(os.path.join(proj, "tasks.yaml"),
                     encoding="utf-8").read()
        self.assertNotIn('status: "done"', tasks, r.stdout + r.stderr)


class VerifyVacuousTest(unittest.TestCase):
    def render_verify(self, stack):
        import render_harness
        warnings = []
        body = render_harness.render_verify({"stack": stack}, warnings)
        return body, warnings

    def test_no_checks_fails(self):
        body, warnings = self.render_verify({})
        self.assertIn("exit 1", body)
        self.assertTrue(warnings)

    def test_true_command_rejected(self):
        body, _ = self.render_verify({"test_cmd": "true"})
        self.assertIn("exit 1", body)

    def test_or_true_rejected(self):
        body, _ = self.render_verify({"test_cmd": "pytest -q || true"})
        self.assertIn("exit 1", body)

    def test_gradle_exclude_keeps_test_step(self):
        body, _ = self.render_verify(
            {"lint_cmd": "./gradlew check -x test",
             "test_cmd": "./gradlew test"})
        self.assertIn("./gradlew test", body)
        self.assertNotIn("중복 제거: test", body)

    def test_pipefail_set(self):
        body, _ = self.render_verify(
            {"test_cmd": "pytest -q | tee reports/test.log"})
        self.assertIn("pipefail", body)

    def test_real_command_ok(self):
        body, warnings = self.render_verify({"test_cmd": "pytest -q"})
        self.assertIn("pytest -q", body)
        self.assertNotIn("공허", body)


class CreatePrRecheckTest(unittest.TestCase):
    def make_script(self, automation, policy):
        tmp = tempfile.mkdtemp()
        with open(os.path.join(SCRIPTS, "create_pr_template.py"),
                  encoding="utf-8") as f:
            template = f.read()
        body = template.replace("__PR_AUTOMATION__", automation).replace(
            "__PR_CONFIG_JSON__",
            json.dumps({"automation": automation,
                        "base_branch": "main",
                        "branch_prefix": "feature/",
                        "labels": [], "reviewers": [],
                        "merge_method": "squash"}))
        script = os.path.join(tmp, "create_pr.py")
        write(script, body)
        if policy is not None:
            write(os.path.join(tmp, ".harness/policy.json"),
                  json.dumps(policy))
        return tmp, script

    def dry(self, tmp, script):
        return subprocess.run([sys.executable, script, "--dry-run"],
                              capture_output=True, text=True,
                              encoding="utf-8", cwd=tmp)

    def test_stage_downgrade_blocks_stale_script(self):
        tmp, script = self.make_script(
            "auto-merge",
            {"pr": {"automation": "none"},
             "verification": {"ci_gate": True},
             "approval_evidence": {"type": "pr", "ref": "https://x/1"}})
        r = self.dry(tmp, script)
        self.assertNotEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("재확인", r.stdout + r.stderr)

    def test_auto_merge_without_evidence_blocks(self):
        tmp, script = self.make_script(
            "auto-merge",
            {"pr": {"automation": "auto-merge"},
             "verification": {"ci_gate": True},
             "approval_evidence": None})
        r = self.dry(tmp, script)
        self.assertNotEqual(r.returncode, 0, r.stdout + r.stderr)

    def test_ready_without_ci_blocks(self):
        tmp, script = self.make_script(
            "ready",
            {"pr": {"automation": "ready"},
             "verification": {"ci_gate": False},
             "approval_evidence": None})
        r = self.dry(tmp, script)
        self.assertNotEqual(r.returncode, 0, r.stdout + r.stderr)

    def test_matching_policy_ok(self):
        tmp, script = self.make_script(
            "draft",
            {"pr": {"automation": "draft"},
             "verification": {"ci_gate": False},
             "approval_evidence": None})
        r = self.dry(tmp, script)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)


class DoctorRejectedTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.proj = os.path.join(self.tmp.name, "proj")
        os.makedirs(self.proj)
        seed = os.path.join(self.proj, "harness-seed.yaml")
        with open(os.path.join(
                ROOT, "examples/harness-seed.example.yaml"),
                encoding="utf-8") as f:
            write(seed, f.read())
        r = run("render_harness.py", seed, "--project-dir", self.proj)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)

    def tearDown(self):
        self.tmp.cleanup()

    def doctor(self):
        return run("doctor.py", self.proj)

    def test_baseline_ok(self):
        self.assertEqual(self.doctor().returncode, 0,
                         self.doctor().stdout)

    def test_stale_rejected_does_not_exempt_missing_entry(self):
        manifest = os.path.join(self.proj, ".harness/manifest.yaml")
        lines = open(manifest, encoding="utf-8").read().splitlines(True)
        out, skip = [], False
        for line in lines:
            if line.strip() == "- path: verify.sh":
                skip = True
                continue
            if skip and line.strip().startswith("sha256:"):
                skip = False
                continue
            out.append(line)
        write(manifest, "".join(out))
        write(os.path.join(self.proj, ".harness/rejected.yaml"),
              "rejected:\n  - path: verify.sh\n"
              "    sha256: " + "0" * 64 + "\n")
        r = self.doctor()
        self.assertNotEqual(r.returncode, 0, r.stdout)

    def test_unlisted_new_detected(self):
        write(os.path.join(self.proj, "docs/evil.md.new"), "x\n")
        r = self.doctor()
        self.assertNotEqual(r.returncode, 0, r.stdout)

    def test_added_script_detected(self):
        write(os.path.join(self.proj, "scripts/evil.py"), "x = 1\n")
        r = self.doctor()
        self.assertNotEqual(r.returncode, 0, r.stdout)


class CrossReviewOrderTest(unittest.TestCase):
    def setup(self, codex_body):
        proj = tempfile.mkdtemp()
        os.makedirs(os.path.join(proj, "scripts"))
        write(os.path.join(proj, "verify.sh"), "#!/bin/bash\nexit 0\n")
        write(os.path.join(proj, "tasks.yaml"),
              "tasks:\n  - id: REQ-1\n    title: 작업\n"
              "    status: pending\n    attempts: 0\n")
        write(os.path.join(proj, "harness-seed.yaml"),
              "implementation:\n  cross_review: codex\n"
              "  cross_review_confirmed: true\n")
        write(os.path.join(proj, "fake_agent.py"),
              "print('VERDICT: PASS')\n")
        write(os.path.join(proj, "fake_codex.py"), codex_body)
        write(os.path.join(proj, "scripts/create_pr.py"),
              "open('order.txt', 'a', encoding='utf-8')"
              ".write('pr\\n')\n")
        for cmd in (["git", "init", "-q", "-b", "feature/test"],
                    ["git", "config", "user.email", "t@example.com"],
                    ["git", "config", "user.name", "t"]):
            subprocess.run(cmd, cwd=proj, capture_output=True)
        return proj

    def ralph(self, proj):
        return run("ralph_loop.py", "--project-dir", proj,
                   "--pr", "--reviewer",
                   "--agent-cmd", f"{sys.executable} fake_agent.py",
                   env={"HARNESS_CODEX_CMD":
                        f"{sys.executable} fake_codex.py"})

    def test_cross_review_runs_before_pr(self):
        proj = self.setup(
            "open('order.txt', 'a', encoding='utf-8')"
            ".write('cross\\n')\nprint('지적 없음')\n")
        r = self.ralph(proj)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        order = open(os.path.join(proj, "order.txt"),
                     encoding="utf-8").read().split()
        self.assertEqual(order, ["cross", "pr"], r.stdout)

    def test_cross_review_p1_blocks_pr(self):
        proj = self.setup(
            "print('P1 scripts/app.py:3 실패 시나리오: 중복 발송')\n")
        r = self.ralph(proj)
        self.assertNotEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertFalse(os.path.exists(os.path.join(proj, "order.txt")))


if __name__ == "__main__":
    unittest.main()
