#!/usr/bin/env python3
"""v0.10.0 안티그래비티 점검 수용 항목 반영.

1. reward main 직접 커밋 약화 누수 (경고 병행 HEAD~1 폴백)
4. 교차 리뷰 시작 SHA 기준 diff (앞선 커밋분 포함)
2. 공허 명령 탐지 보강 (괄호 우회·python -c pass·echo 오탐)
7. Windows 테스트 subprocess.run 목 처리
3. verify echo 셸 확장 이스케이프
5. ralph orchestration off/external 경고
6. render P2 마이그레이션 안내 노출
10. product_direction/topology 불일치 P2
8. 가이드 last-verify.json 설명
9. 교차 리뷰 2라운드 표기 구분 (랄프 1회 vs 메인 세션 절차)
11. 의미적 assert 약화 P2 경고
"""
import importlib.util
import os
os.environ.setdefault("PYTHONIOENCODING", "utf-8")
import subprocess
import sys
import tempfile
import unittest
from unittest import mock
from pathlib import Path

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPTS = os.path.join(ROOT, "scripts")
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


def write(path, text):
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)


def git(proj, *args):
    return subprocess.run(["git", *args], cwd=proj, capture_output=True,
                          text=True, encoding="utf-8")


def init_repo(proj, branch="main"):
    for cmd in (["init", "-q", "-b", branch],
                ["config", "user.email", "t@example.com"],
                ["config", "user.name", "t"]):
        git(proj, *cmd)


class RewardMainDirectCommitTest(unittest.TestCase):
    def test_main_direct_committed_weakening_caught_with_warning(self):
        proj = tempfile.mkdtemp()
        init_repo(proj, "main")
        write(os.path.join(proj, "tests/test_app.py"),
              "def test_a():\n    assert add(1, 2) == 3\n"
              "    assert add(2, 2) == 4\n")
        git(proj, "add", "-A")
        git(proj, "commit", "-qm", "strong")
        write(os.path.join(proj, "tests/test_app.py"),
              "def test_a():\n    assert True\n")
        git(proj, "add", "-A")
        git(proj, "commit", "-qm", "weaken")
        r = subprocess.run(
            [sys.executable, os.path.join(SCRIPTS, "reward_hack_check.py"),
             "--project-dir", proj],
            capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertIn("assert-weakened", r.stdout)
        # 기준을 못 찾아 HEAD~1로 폴백했다는 경고를 함께 낸다
        self.assertIn("HEAD~1", r.stdout + r.stderr)
        self.assertIn("경고", r.stdout + r.stderr)

    def test_main_normal_commit_no_p1_but_warning(self):
        proj = tempfile.mkdtemp()
        init_repo(proj, "main")
        write(os.path.join(proj, "app.py"), "x = 1\n")
        git(proj, "add", "-A")
        git(proj, "commit", "-qm", "one")
        write(os.path.join(proj, "app.py"), "x = 2\n")
        git(proj, "add", "-A")
        git(proj, "commit", "-qm", "two")
        r = subprocess.run(
            [sys.executable, os.path.join(SCRIPTS, "reward_hack_check.py"),
             "--project-dir", proj],
            capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("경고", r.stdout + r.stderr)

    def test_semantic_assert_weakening_p2(self):
        reward = load("reward_hack_check")
        before = {"tests/test_app.py":
                  "def test_a():\n    assert add(1, 2) == 4\n"}
        after = {"tests/test_app.py":
                 "def test_a():\n    assert add(1, 2) is not None\n"}
        findings = reward.analyze(before, after)
        codes = {(f["severity"], f["code"]) for f in findings}
        self.assertIn(("P2", "assert-semantically-weakened"), codes)
        self.assertNotIn("P1", {f["severity"] for f in findings})


class VacuousCmdTest(unittest.TestCase):
    def setUp(self):
        self.render = load("render_harness")

    def test_bypasses_blocked(self):
        for cmd in ("pytest || (true)", 'python3 -c "pass"',
                    "python -c 'pass'", 'python3 -c ""',
                    "pytest || true", "pytest; true", "true", "echo hi"):
            self.assertTrue(self.render._vacuous_cmd(cmd), cmd)

    def test_echo_prefix_not_false_positive(self):
        for cmd in ("echo hi && pytest", "true && pytest",
                    'python3 -c "import app; assert app.ok()"',
                    "pytest -q"):
            self.assertFalse(self.render._vacuous_cmd(cmd), cmd)

    def test_verify_echo_escapes_shell_expansion(self):
        seed = {"stack": {"test_cmd":
                          "echo $(touch /tmp/pwned_verify) || true"}}
        body = self.render.render_verify(seed, [])
        self.assertNotIn('echo "[verify] FAIL: test 공허한 명령 거부 '
                         '(echo $(touch', body)
        # 거부 메시지는 단일따옴표로 감싸 명령 치환이 실행되지 않는다
        self.assertIn("공허한 명령 거부", body)
        for line in body.splitlines():
            if "공허한 명령 거부" in line and line.startswith("echo"):
                self.assertNotIn("$(", line.split("'", 1)[0]
                                 if "'" in line else line)

    def test_verify_newline_cmd_rejected_and_not_injected(self):
        seed = {"stack": {"test_cmd": "pytest\ntouch /tmp/injected #"}}
        body = self.render.render_verify(seed, [])
        self.assertNotIn("\ntouch /tmp/injected", body)
        self.assertIn("exit 1", body)


class CrossReviewStartShaTest(unittest.TestCase):
    def test_diff_includes_committed_and_uncommitted(self):
        proj = tempfile.mkdtemp()
        init_repo(proj, "feature/x")
        write(os.path.join(proj, "app.py"), "x = 1\n")
        write(os.path.join(proj, "harness-seed.yaml"),
              "implementation:\n  cross_review: codex\n"
              "  cross_review_confirmed: true\n")
        git(proj, "add", "-A")
        git(proj, "commit", "-qm", "start")
        start_sha = git(proj, "rev-parse", "HEAD").stdout.strip()
        write(os.path.join(proj, "app.py"), "x = 'COMMITTED_MARKER'\n")
        git(proj, "add", "-A")
        git(proj, "commit", "-qm", "task1")
        write(os.path.join(proj, "app.py"),
             "x = 'COMMITTED_MARKER'\ny = 'UNCOMMITTED_MARKER'\n")
        write(os.path.join(proj, "fake_codex.py"),
              "import sys\n"
              "data = sys.stdin.read()\n"
              "open('captured.txt', 'w', encoding='utf-8').write(data)\n"
              "print('지적 없음')\nprint('교차 리뷰 판정: P0/P1 없음')\n")
        ralph = load("ralph_loop")
        logs = []
        with mock.patch.dict(os.environ, {
                "HARNESS_CODEX_CMD":
                f"{sys.executable} fake_codex.py"}):
            ok, note = ralph.run_cross_review(
                proj, logs.append, 60, start_sha=start_sha)
        self.assertTrue(ok, logs)
        captured = Path(os.path.join(proj, "captured.txt")).read_text(encoding="utf-8")
        self.assertIn("COMMITTED_MARKER", captured)
        self.assertIn("UNCOMMITTED_MARKER", captured)
        self.assertIn(start_sha[:7], captured + "\n".join(logs))

    def test_orchestration_warning(self):
        proj = tempfile.mkdtemp()
        ralph = load("ralph_loop")
        for mode in ("off", "external"):
            write(os.path.join(proj, "harness-seed.yaml"),
                  f"implementation:\n  orchestration: {mode}\n"
                  "  orchestration_confirmed: true\n")
            warning = ralph.orchestration_warning(proj)
            self.assertIsNotNone(warning, mode)
            self.assertIn(mode, warning)
        write(os.path.join(proj, "harness-seed.yaml"),
              "implementation:\n  orchestration: sequential\n"
              "  orchestration_confirmed: true\n")
        self.assertIsNone(ralph.orchestration_warning(proj))

    def test_two_round_wording_distinguishes_ralph_single_run(self):
        for rel in ("README.md", "SKILL.md",
                    "references/generation-rules.md"):
            text = read(rel)
            self.assertIn("랄프", text, rel)
            flat = " ".join(text.split())
            self.assertRegex(flat, r"랄프.{0,60}1회|1회.{0,60}랄프",
                             rel)
            self.assertIn("메인 세션", text, rel)


class RenderLegacyWarnTest(unittest.TestCase):
    def test_legacy_acceptance_warn_shown_on_render(self):
        tmp = tempfile.mkdtemp()
        seed = os.path.join(tmp, "spec-seed.yaml")
        write(seed,
              'project: t\nproblem: "문제가 있다"\nusers: ["고객"]\n'
              'scope_in: ["기능"]\nscope_out: ["제외"]\n'
              'success_metrics: ["문의율 10% 이하"]\n'
              'nonfunctional: ["개인정보 암호화, 보안 인증, 데이터 경계"]\n'
              'open_questions: []\n'
              'interview:\n  ambiguity: 0.1\n  clarity:\n'
              '    problem: 0.95\n    users: 0.95\n    scope: 0.95\n'
              '    functional: 0.95\n    nonfunctional: 0.95\n'
              '    architecture: 0.95\n    infrastructure: 0.95\n'
              '    acceptance: 0.95\n'
              'requirements:\n  - id: REQ-001\n    title: "기능 구현"\n'
              '    priority: must\n'
              '    acceptance: "요청 시 201 반환"\n'
              '    scope_out: ["쿠폰 제외"]\n'
              '    exceptions: ["실패 시 409"]\n')
        r = subprocess.run(
            [sys.executable, os.path.join(SCRIPTS, "render_specs.py"),
             seed, "--project-dir", tmp],
            capture_output=True, text=True, encoding="utf-8")
        self.assertIn("acceptance-legacy-format", r.stdout + r.stderr)


class TopologyMismatchTest(unittest.TestCase):
    def _seed(self, architecture):
        return {
            "problem": "주문 문의가 많다", "users": ["고객"],
            "scope_in": ["주문 조회"], "scope_out": ["배송 추적"],
            "nonfunctional": ["개인정보 암호화 저장"],
            "product_direction": {
                "form": "web", "architecture": architecture,
                "deployment": {"environment": "cloud",
                               "runtime": "container"}},
            "decisions": [{"id": "DEC-001", "topic": "제품 방향",
                           "decision": architecture,
                           "decided_by": "po"}],
            "requirements": [{
                "id": "REQ-001", "title": "주문 조회 API",
                "requirement_kind": "development", "priority": "must",
                "status": "in-progress", "scope_out": ["배송 제외"],
                "exceptions": [{"id": "EXC-001", "text": "없으면 404"}],
                "acceptance": [{"id": "AC-001", "format": "checklist",
                                "checklist": ["조회 시 200"],
                                "verifies": ["EXC-001"],
                                "verification": ["TEST-001"]}],
                "tests": [{"id": "TEST-001",
                           "path": "tests/test_order.py"}]}]}

    def test_msa_direction_single_topology_p2(self):
        req_check = load("req_check")
        findings = req_check.check(
            self._seed("msa"), "none",
            harness_seed={"topology": {"kind": "single"}})
        codes = {f["code"] for f in findings if f["severity"] == "P2"}
        self.assertIn("product-direction-topology-mismatch", codes)

    def test_monolith_direction_multi_repo_p2(self):
        req_check = load("req_check")
        findings = req_check.check(
            self._seed("monolith"), "none",
            harness_seed={"topology": {"kind": "multi-repo-msa"}})
        codes = {f["code"] for f in findings if f["severity"] == "P2"}
        self.assertIn("product-direction-topology-mismatch", codes)

    def test_matching_topology_no_warning(self):
        req_check = load("req_check")
        findings = req_check.check(
            self._seed("msa"), "none",
            harness_seed={"topology": {"kind": "multi-repo-msa"}})
        codes = {f["code"] for f in findings}
        self.assertNotIn("product-direction-topology-mismatch", codes)


class GuideAndWindowsTest(unittest.TestCase):
    def test_guide_mentions_last_verify_json(self):
        guide_path = os.path.join(
            os.path.dirname(ROOT), "..",
            "harness-interview-가이드-v0.11.0.html")
        guide_path = os.path.normpath(guide_path)
        if not os.path.exists(guide_path):
            self.skipTest("가이드 파일이 패키지 밖에 없음")
        with open(guide_path, encoding="utf-8") as fh:
            guide = fh.read()
        self.assertIn(".harness/last-verify.json", guide)
        self.assertIn("7일", guide)

    def test_windows_hook_test_mocks_runner(self):
        text = read("tests/test_cp949_traceability.py")
        self.assertIn("runner=", text)


if __name__ == "__main__":
    unittest.main()
