#!/usr/bin/env python3
"""v0.10.0 외부 리뷰 후속: doctor 중첩 git 거짓 FAIL + 랄프 최소 preflight.

1. doctor Codex 훅 git 루트 검사: 프로젝트 자체가 git 루트(.git 디렉터리
   또는 worktree/submodule .git 파일)면 상위 .git이 있어도 FAIL이 아니다.
   프로젝트가 루트가 아니고 상위가 루트면 기존 FAIL을 유지한다.
2. 랄프 preflight: 시작 시 seed 미확정 플래그(mode/tdd/cross_review/
   orchestration)를 경고하고, spec-seed req_check P0/P1이 있으면 기본
   차단한다. --force-gate로만 우회하며 우회 기록을 남긴다. dry-run도
   preflight 결과를 보여준다. seed/spec-seed가 없거나 구버전 seed
   (값만 있고 확정 플래그 없음)는 차단하지 않는다.
"""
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

# req_check P1이 정확히 1건(open-questions-remaining) 나오는 최소 spec-seed
SPEC_P1 = (
    'problem: "p"\nusers: ["u"]\nscope_in: ["s"]\n'
    'requirements: []\nopen_questions: ["아직 미정인 질문"]\n')

SEED_UNCONFIRMED = (
    "targets: [claude-code]\n"
    "verification:\n  tdd: recommended\n  tdd_confirmed: false\n"
    "implementation:\n  mode: ralph\n  mode_confirmed: false\n"
    "  cross_review: codex\n  cross_review_confirmed: false\n"
    "  orchestration: sequential\n  orchestration_confirmed: false\n")

# 구버전 seed: 값만 있고 확정 플래그가 없다 (_gate 기준 이미 정한 값)
SEED_OLD = (
    "targets: [claude-code]\n"
    "verification:\n  tdd: recommended\n"
    "implementation:\n  mode: ralph\n  cross_review: codex\n"
    "  orchestration: sequential\n")


def run(script, *args, cwd=None):
    return subprocess.run(
        [sys.executable, os.path.join(SCRIPTS, script), *args],
        capture_output=True, text=True, encoding="utf-8", cwd=cwd)


def write(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)
    return path


class DoctorNestedGitUnitTest(unittest.TestCase):
    """codex_hook_git_mismatch: 어긋난 git 루트 경로 또는 None."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.repo = os.path.join(self.tmp.name, "repo")
        self.proj = os.path.join(self.repo, "sub")
        os.makedirs(self.proj)

    def tearDown(self):
        self.tmp.cleanup()

    def mismatch(self, proj=None, **kw):
        import doctor
        # git 없는 환경으로 고정해 파일시스템 폴백을 검사한다
        kw.setdefault("which", lambda name: None)
        return doctor.codex_hook_git_mismatch(proj or self.proj, **kw)

    def test_own_git_dir_with_parent_git_is_ok(self):
        os.makedirs(os.path.join(self.repo, ".git"))
        os.makedirs(os.path.join(self.proj, ".git"))
        self.assertIsNone(self.mismatch())

    def test_own_git_file_with_parent_git_is_ok(self):
        # worktree/submodule: .git이 파일(gitdir 포인터)
        os.makedirs(os.path.join(self.repo, ".git"))
        write(os.path.join(self.proj, ".git"),
              "gitdir: ../.git/modules/sub\n")
        self.assertIsNone(self.mismatch())

    def test_subdir_of_parent_repo_still_mismatch(self):
        os.makedirs(os.path.join(self.repo, ".git"))
        self.assertEqual(self.mismatch(), self.repo)

    def test_no_git_anywhere_is_ok(self):
        self.assertIsNone(self.mismatch())

    def test_git_toplevel_equal_project_is_ok(self):
        # 실제 git이 프로젝트를 최상위로 답하면 상위 .git이 있어도 OK
        os.makedirs(os.path.join(self.repo, ".git"))
        os.makedirs(os.path.join(self.proj, ".git"))

        class R:
            returncode = 0
            stdout = self.proj + "\n"
            stderr = ""
        result = self.mismatch(which=lambda name: "/usr/bin/git",
                               runner=lambda *a, **k: R())
        self.assertIsNone(result)

    def test_git_toplevel_parent_is_mismatch(self):
        os.makedirs(os.path.join(self.repo, ".git"))

        class R:
            returncode = 0
            stdout = self.repo + "\n"
            stderr = ""
        result = self.mismatch(which=lambda name: "/usr/bin/git",
                               runner=lambda *a, **k: R())
        self.assertEqual(result, self.repo)


class DoctorNestedGitIntegrationTest(unittest.TestCase):
    """렌더된 Codex 프로젝트를 중첩 git 안에 두고 doctor 실행."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.repo = os.path.join(self.tmp.name, "repo")
        self.proj = os.path.join(self.repo, "sub")
        os.makedirs(self.proj)
        with open(EXAMPLE_SEED, encoding="utf-8") as f:
            seed_text = f.read()
        seed = write(os.path.join(self.proj, "harness-seed.yaml"),
                     seed_text)
        r = run("render_harness.py", seed, "--project-dir", self.proj)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)

    def tearDown(self):
        self.tmp.cleanup()

    def test_nested_git_dir_no_false_fail(self):
        os.makedirs(os.path.join(self.repo, ".git"))
        os.makedirs(os.path.join(self.proj, ".git"))
        d = run("doctor.py", self.proj)
        self.assertNotIn("Codex 훅 경로 어긋남", d.stdout + d.stderr)
        self.assertEqual(d.returncode, 0, d.stdout + d.stderr)

    def test_nested_git_file_no_false_fail(self):
        os.makedirs(os.path.join(self.repo, ".git"))
        write(os.path.join(self.proj, ".git"),
              "gitdir: ../.git/modules/sub\n")
        d = run("doctor.py", self.proj)
        self.assertNotIn("Codex 훅 경로 어긋남", d.stdout + d.stderr)

    def test_subdir_without_own_git_still_fails(self):
        os.makedirs(os.path.join(self.repo, ".git"))
        d = run("doctor.py", self.proj)
        self.assertNotEqual(d.returncode, 0, d.stdout + d.stderr)
        self.assertIn("Codex 훅 경로 어긋남", d.stdout + d.stderr)


class RalphPreflightUnitTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.proj = os.path.join(self.tmp.name, "proj")
        os.makedirs(self.proj)

    def tearDown(self):
        self.tmp.cleanup()

    def preflight(self):
        import ralph_loop
        return ralph_loop.preflight(self.proj)

    def test_unconfirmed_flags_listed(self):
        write(os.path.join(self.proj, "harness-seed.yaml"),
              SEED_UNCONFIRMED)
        result = self.preflight()
        joined = " ".join(result["unconfirmed"])
        for flag in ("mode_confirmed", "tdd_confirmed",
                     "cross_review_confirmed", "orchestration_confirmed"):
            self.assertIn(flag, joined)
        self.assertEqual(result["blocking"], [])

    def test_old_seed_values_without_flags_confirmed(self):
        write(os.path.join(self.proj, "harness-seed.yaml"), SEED_OLD)
        result = self.preflight()
        self.assertEqual(result["unconfirmed"], [])
        self.assertEqual(result["blocking"], [])

    def test_no_seed_no_spec_not_blocking(self):
        result = self.preflight()
        self.assertEqual(result["unconfirmed"], [])
        self.assertEqual(result["blocking"], [])
        self.assertTrue(result["warnings"])  # 생략 사실은 경고로 남긴다

    def test_spec_p1_blocking(self):
        write(os.path.join(self.proj, "spec-seed.yaml"), SPEC_P1)
        result = self.preflight()
        codes = [f["code"] for f in result["blocking"]]
        self.assertIn("open-questions-remaining", codes)


class RalphPreflightIntegrationTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.proj = os.path.join(self.tmp.name, "proj")
        os.makedirs(self.proj)
        write(os.path.join(self.proj, "verify.sh"),
              "#!/bin/bash\nexit 0\n")
        write(os.path.join(self.proj, "tasks.yaml"),
              "tasks:\n  - id: REQ-001\n    title: \"작업\"\n"
              "    status: todo\n    attempts: 0\n")
        write(os.path.join(self.proj, "fake_agent.py"),
              "import sys\nsys.stdin.read()\n"
              "open('agent-ran', 'w', encoding='utf-8').write('x')\n"
              "print('done')\n")

    def tearDown(self):
        self.tmp.cleanup()

    def ralph(self, *extra):
        return run("ralph_loop.py", "--project-dir", self.proj,
                   "--agent-cmd", f"{sys.executable} fake_agent.py",
                   *extra)

    def agent_ran(self):
        return os.path.exists(os.path.join(self.proj, "agent-ran"))

    def test_p1_blocks_by_default(self):
        write(os.path.join(self.proj, "spec-seed.yaml"), SPEC_P1)
        r = self.ralph()
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertIn("preflight", r.stdout)
        self.assertIn("open-questions-remaining", r.stdout)
        self.assertIn("--force-gate", r.stdout + r.stderr)
        self.assertFalse(self.agent_ran())

    def test_force_gate_bypasses_and_records(self):
        write(os.path.join(self.proj, "spec-seed.yaml"), SPEC_P1)
        r = self.ralph("--force-gate")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertTrue(self.agent_ran())
        self.assertIn("--force-gate", r.stdout)
        self.assertIn("우회", r.stdout)
        with open(os.path.join(self.proj, "reports", "ralph.log"),
                  encoding="utf-8") as f:
            self.assertIn("우회", f.read())

    def test_dry_run_shows_preflight_without_blocking(self):
        write(os.path.join(self.proj, "spec-seed.yaml"), SPEC_P1)
        r = self.ralph("--dry-run")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("preflight", r.stdout)
        self.assertIn("open-questions-remaining", r.stdout)
        self.assertIn("dry-run", r.stdout)
        self.assertFalse(self.agent_ran())

    def test_unconfirmed_seed_warns_but_runs(self):
        write(os.path.join(self.proj, "harness-seed.yaml"),
              SEED_UNCONFIRMED)
        r = self.ralph()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("preflight", r.stdout)
        self.assertIn("mode_confirmed", r.stdout)
        self.assertTrue(self.agent_ran())

    def test_no_seed_no_spec_runs(self):
        r = self.ralph()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertTrue(self.agent_ran())


if __name__ == "__main__":
    unittest.main()
