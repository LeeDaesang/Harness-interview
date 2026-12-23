#!/usr/bin/env python3
"""v0.10.0 전체 리뷰 P1 다섯 건 + 리뷰2 선권고 묶음 반영.

1. 공허 verify 조합 우회 차단 (복합 꼬리·주석·부정·python -c 변형)
2. main 직접 커밋 약화 후 무해 커밋이 쌓여도 reward 검사 탐지 +
   reviewer 지침에 --base(작업 시작 SHA/PR base) 명시
3. 가이드 "자동 merge 불필요"에 fan-in 한정어 (PR auto-merge와 구분)
4. 신규 절차 실세션 점검을 체크리스트 Windows 절 밖으로 분리 +
   점검 프롬프트에 추가
5. 트리거 통과 기준(체크리스트 축소본)과 eval 전수 절차 관계 정리
"""
import importlib.util
import os
os.environ.setdefault("PYTHONIOENCODING", "utf-8")
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPTS = os.path.join(ROOT, "scripts")
sys.path.insert(0, SCRIPTS)
OUTSIDE = os.path.normpath(os.path.join(ROOT, "..", ".."))


def load(name):
    spec = importlib.util.spec_from_file_location(
        name, os.path.join(SCRIPTS, name + ".py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def read(rel):
    with open(os.path.join(ROOT, rel), encoding="utf-8") as fh:
        return fh.read()


def read_outside(name):
    path = os.path.join(OUTSIDE, name)
    if not os.path.exists(path):
        return None
    with open(path, encoding="utf-8") as fh:
        return fh.read()


def write(path, text):
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)


def git(proj, *args):
    return subprocess.run(["git", *args], cwd=proj, capture_output=True,
                          text=True, encoding="utf-8")


class VacuousComboTest(unittest.TestCase):
    def setUp(self):
        self.render = load("render_harness")

    def test_compound_tail_bypasses_blocked(self):
        for cmd in ("pytest || true && true",
                    "pytest; true && echo done",
                    "pytest || true # comment",
                    "pytest || ! false",
                    "pytest || (true && echo done)",
                    "pytest || true || false",
                    "pytest; echo done && true",
                    "pytest || exit 0 && true",
                    "(pytest || true)",
                    "pytest & true",
                    'python3 -c "pass; pass"',
                    'python3 -c "import sys; sys.exit(0)"',
                    "python3 -c 'pass; exit(0)'"):
            self.assertTrue(self.render._vacuous_cmd(cmd), cmd)

    def test_real_checks_not_false_positive(self):
        for cmd in ("echo hi && pytest",
                    "true && pytest",
                    "pytest && echo done",
                    "pytest || false",
                    "false || pytest",
                    "pytest; pytest -q",
                    "pytest | tee verify.log",
                    'python3 -c "import app; assert app.ok()"',
                    'python3 -c "import sys; sys.exit(main())"',
                    "pytest -q # comment"):
            self.assertFalse(self.render._vacuous_cmd(cmd), cmd)

    def test_render_verify_rejects_compound_bypass(self):
        seed = {"stack": {"test_cmd": "pytest || true && true"}}
        warnings = []
        body = self.render.render_verify(seed, warnings)
        self.assertIn("공허한 명령 거부", body)
        self.assertIn("exit 1", body)
        self.assertTrue(any("공허" in w for w in warnings))
        # 거부된 명령은 실행 줄로 넣지 않는다
        self.assertNotIn("pytest || true && true || {", body)


class RewardMainDirectCommitBuriedTest(unittest.TestCase):
    def _repo_with_buried_weakening(self, harmless):
        proj = tempfile.mkdtemp()
        for cmd in (["init", "-q", "-b", "main"],
                    ["config", "user.email", "t@example.com"],
                    ["config", "user.name", "t"]):
            git(proj, *cmd)
        write(os.path.join(proj, "tests/test_app.py"),
              "def test_a():\n    assert add(1, 2) == 3\n"
              "    assert add(2, 2) == 4\n")
        write(os.path.join(proj, "app.py"), "x = 0\n")
        git(proj, "add", "-A")
        git(proj, "commit", "-qm", "strong")
        write(os.path.join(proj, "tests/test_app.py"),
              "def test_a():\n    assert True\n")
        git(proj, "add", "-A")
        git(proj, "commit", "-qm", "weaken")
        for i in range(harmless):
            write(os.path.join(proj, "app.py"), f"x = {i + 1}\n")
            git(proj, "add", "-A")
            git(proj, "commit", "-qm", f"harmless {i}")
        return proj

    def _run(self, proj, *extra):
        return subprocess.run(
            [sys.executable, os.path.join(SCRIPTS, "reward_hack_check.py"),
             "--project-dir", proj, *extra],
            capture_output=True, text=True, encoding="utf-8")

    def test_weakening_plus_one_harmless_commit_caught(self):
        proj = self._repo_with_buried_weakening(1)
        r = self._run(proj)
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertIn("assert-weakened", r.stdout)
        # 폴백 범위와 --base 명시 안내를 함께 낸다
        self.assertIn("--base", r.stdout + r.stderr)
        self.assertIn("경고", r.stdout + r.stderr)

    def test_weakening_plus_three_harmless_commits_caught(self):
        proj = self._repo_with_buried_weakening(3)
        r = self._run(proj)
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertIn("assert-weakened", r.stdout)

    def test_normal_recent_commits_no_p1(self):
        proj = tempfile.mkdtemp()
        for cmd in (["init", "-q", "-b", "main"],
                    ["config", "user.email", "t@example.com"],
                    ["config", "user.name", "t"]):
            git(proj, *cmd)
        for i in range(4):
            write(os.path.join(proj, "app.py"), f"x = {i}\n")
            git(proj, "add", "-A")
            git(proj, "commit", "-qm", f"c{i}")
        r = self._run(proj)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("경고", r.stdout + r.stderr)

    def test_reviewer_instruction_names_base(self):
        render = read("scripts/render_harness.py")
        self.assertIn("reward_hack_check.py", render)
        self.assertIn("--base", render)
        flat = " ".join(render.split())
        self.assertRegex(flat, r"--base.{0,80}(작업 시작|PR base)")
        for rel in ("SKILL.md", "README.md",
                    "references/requirement-create.md"):
            text = read(rel)
            self.assertIn("--base", text, rel)


class AutoMergeQualifierTest(unittest.TestCase):
    def test_sources_qualify_fan_in_auto_merge(self):
        for rel in ("README.md", "SKILL.md", "references/orchestration.md",
                    "references/generation-rules.md"):
            text = read(rel)
            flat = " ".join(text.split())
            self.assertRegex(flat, r"fan-in.{0,40}자동 merge|"
                                   r"자동 merge.{0,40}fan-in", rel)

    def test_guide_qualifies_fan_in_auto_merge(self):
        guide = read_outside("harness-interview-가이드-v0.11.0.html")
        if guide is None:
            self.skipTest("가이드 파일이 패키지 밖에 없음")
        flat = " ".join(guide.split())
        self.assertRegex(flat, r"fan-in.{0,60}자동 merge|"
                               r"자동 merge.{0,60}fan-in")
        # PR auto-merge 구현과 충돌하는 단정 문구가 없어야 한다
        self.assertNotIn("PR 자동화의 상한은 draft/ready까지가 원칙", guide)


class ChecklistPromptSyncTest(unittest.TestCase):
    def test_new_procedure_session_checks_outside_windows(self):
        checklist = read_outside("harness-interview-파일럿-검증-체크리스트.md")
        if checklist is None:
            self.skipTest("체크리스트가 패키지 밖에 없음")
        windows_at = checklist.index("## I. Windows")
        for needle in ("교차 리뷰", "오케스트레이션", "제품 방향",
                       "영향 목록", "조건부 관점"):
            self.assertIn(needle, checklist[:windows_at], needle)

    def test_prompt_includes_new_procedures(self):
        prompt = read_outside("harness-interview-점검-프롬프트.md")
        if prompt is None:
            self.skipTest("점검 프롬프트가 패키지 밖에 없음")
        for needle in ("교차 리뷰", "오케스트레이션", "제품 방향",
                       "영향 목록", "조건부 관점"):
            self.assertIn(needle, prompt, needle)

    def test_trigger_criteria_relationship_stated(self):
        evals = read("evals/trigger-cases.yaml")
        self.assertIn("12", evals)
        self.assertIn("10", evals)
        flat = " ".join(evals.split())
        self.assertRegex(flat, r"체크리스트.{0,80}축소|축소.{0,80}체크리스트")
        checklist = read_outside("harness-interview-파일럿-검증-체크리스트.md")
        if checklist is None:
            self.skipTest("체크리스트가 패키지 밖에 없음")
        flat = " ".join(checklist.split())
        self.assertRegex(flat, r"축소본.{0,120}전수|전수.{0,120}축소본")
        self.assertIn("acceptance 12", checklist)
        self.assertIn("near_miss 10", checklist)


class VacuousLeafVariantTest(unittest.TestCase):
    """전체 리뷰2 잔여: leaf 목록 밖 무조건 성공 변형도 공허로 거부."""

    def setUp(self):
        self.render = load("render_harness")

    def test_leaf_variants_blocked(self):
        for cmd in ("exit 0; pytest",
                    "exit 0 && pytest",
                    "exec true; pytest",
                    "{ exit 0; }; pytest",
                    'python3 -c "raise SystemExit"',
                    'python3 -c "raise SystemExit; import app"',
                    "pytest || export X=1",
                    "pytest || cd .",
                    "pytest || pwd",
                    "pytest || test -n x",
                    "pytest || [ -f build.ok ]",
                    "pytest || test -n \"$MAYBE_EMPTY\"",
                    "pytest || [ -n x ]",
                    "pytest || [[ -n x ]]",
                    "pytest || ((1))",
                    'pytest || printf "%s" ok',
                    "pytest || eval true",
                    "pytest || bash -c true",
                    "pytest || sh -c 'echo done'",
                    "if pytest; then true; else true; fi",
                    "while false; do pytest; done",
                    "until true; do pytest; done",
                    "for x in; do pytest; done",
                    "pytest & wait"):
            self.assertTrue(self.render._vacuous_cmd(cmd), cmd)

    def test_leaf_variants_not_false_positive(self):
        for cmd in ("(exit 0); pytest",
                    "exit 1; pytest",
                    "pytest || cd /nonexistent-dir-xyz",
                    "pytest || ((0))",
                    'pytest || printf "%d" abc',
                    "pytest || bash -c pytest",
                    "if pytest; then true; else false; fi",
                    "while pytest; do true; done",
                    "pytest & wait $!",
                    "cd . && pytest",
                    "export X=1 && pytest"):
            self.assertFalse(self.render._vacuous_cmd(cmd), cmd)


class RewardBuriedBeyondTenTest(unittest.TestCase):
    _repo_with_buried_weakening = \
        RewardMainDirectCommitBuriedTest._repo_with_buried_weakening
    _run = RewardMainDirectCommitBuriedTest._run

    def test_weakening_plus_fifteen_harmless_commits_caught(self):
        proj = self._repo_with_buried_weakening(15)
        r = self._run(proj)
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertIn("assert-weakened", r.stdout)
        self.assertIn("--base", r.stdout + r.stderr)


class CrossReviewNoFindingFalsePositiveTest(unittest.TestCase):
    def test_no_finding_phrases_not_blocked(self):
        ralph = load("ralph_loop")
        for output in ("P0/P1 지적 없음",
                       "교차 리뷰 결과: P0/P1 지적이 없습니다.",
                       "P0: 없음\nP1: 없음\nP2 한 건 있습니다.",
                       "지적 없음 (P0/P1 기준)",
                       "No P0/P1 findings.",
                       "교차 리뷰 판정: P0/P1 없음"):
            self.assertFalse(
                ralph._cross_review_has_p0p1(output), output)

    def test_real_findings_still_blocked(self):
        ralph = load("ralph_loop")
        for output in ("P1: app.py:3 실패 시나리오 ...",
                       "P0/P1 지적 없음. 단 P1: app.py:3 ...",
                       "[P0] 보안 문제",
                       "교차 리뷰 판정: P0/P1 있음\nP1 app.py:3"):
            self.assertTrue(
                ralph._cross_review_has_p0p1(output), output)

    def test_run_cross_review_no_finding_output_passes(self):
        proj = tempfile.mkdtemp()
        for cmd in (["init", "-q", "-b", "main"],
                    ["config", "user.email", "t@example.com"],
                    ["config", "user.name", "t"]):
            git(proj, *cmd)
        write(os.path.join(proj, "app.py"), "x = 1\n")
        write(os.path.join(proj, "harness-seed.yaml"),
              "implementation:\n  cross_review: codex\n"
              "  cross_review_confirmed: true\n")
        git(proj, "add", "-A")
        git(proj, "commit", "-qm", "start")
        start_sha = git(proj, "rev-parse", "HEAD").stdout.strip()
        write(os.path.join(proj, "app.py"), "x = 2\n")
        write(os.path.join(proj, "fake_codex.py"),
              "import sys\nsys.stdin.read()\n"
              "print('P0/P1 지적 없음')\nprint('교차 리뷰 판정: P0/P1 없음')\n")
        ralph = load("ralph_loop")
        logs = []
        from unittest import mock
        with mock.patch.dict(os.environ, {
                "HARNESS_CODEX_CMD":
                f"{sys.executable} fake_codex.py"}):
            ok, note = ralph.run_cross_review(
                proj, logs.append, 60, start_sha=start_sha)
        self.assertTrue(ok, logs)
        self.assertIn("P0/P1 없음", note)


class ChangelogAutoMergeQualifierTest(unittest.TestCase):
    def test_changelog_qualifies_fan_in_auto_merge(self):
        text = read("CHANGELOG.md")
        for line in text.splitlines():
            if "자동 merge" in line:
                self.assertIn("fan-in", line, line)


if __name__ == "__main__":
    unittest.main()
