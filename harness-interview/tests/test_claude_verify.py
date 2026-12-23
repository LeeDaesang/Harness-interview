"""v0.10.0 클로드 코드 검증 검토 수용 항목 회귀 테스트.

1. 확정된 교차 리뷰 실행 실패·CLI 없음: 완료 선언 금지,
   cross_review pending 유지 + 비정상 종료, 재실행 시 재시도.
2. Windows 임시 폴더 정리 경합: 재시도 헬퍼 (Python 3.8 호환).
3. create_pr 기본 본문 교차 리뷰 섹션: 원장 cross_note 자동 연동,
   없으면 미기록 표시, --cross-review 옵션 명시.
"""
import argparse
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


def load(name, path=None):
    spec = importlib.util.spec_from_file_location(
        name, path or os.path.join(SCRIPTS, name + ".py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def out(r):
    return (r.stdout or b"").decode("utf-8", "replace") + \
        (r.stderr or b"").decode("utf-8", "replace")


class CrossReviewFailurePolicyTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.proj = os.path.join(self.tmp.name, "proj")
        os.makedirs(self.proj)

    def tearDown(self):
        self.tmp.cleanup()

    def write(self, rel, text):
        path = os.path.join(self.proj, rel)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8", newline="\n") as f:
            f.write(text)
        return path

    def setup_project(self, codex_body):
        self.write("harness-seed.yaml",
                   "implementation:\n  cross_review: codex\n"
                   "  cross_review_confirmed: true\n")
        self.write("tasks.yaml",
                   "tasks:\n  - id: REQ-001\n    title: 개발\n"
                   "    status: todo\n    attempts: 0\n")
        self.write("verify.sh", "#!/bin/sh\nexit 0\n")
        os.chmod(os.path.join(self.proj, "verify.sh"), 0o755)
        agent = self.write("fake_agent.py", "print('done')\n")
        codex = self.write("fake_codex.py", codex_body)
        env = dict(os.environ)
        env["HARNESS_CODEX_CMD"] = f"{sys.executable} {codex}"
        cmd = [sys.executable, os.path.join(SCRIPTS, "ralph_loop.py"),
               "--project-dir", self.proj,
               "--agent-cmd", f"{sys.executable} {agent}"]
        return cmd, env

    def read_tasks(self):
        with open(os.path.join(self.proj, "tasks.yaml"),
                  encoding="utf-8") as f:
            return f.read()

    def test_cross_review_exec_failure_pending_and_retry(self):
        # 첫 실행은 실행 실패(exit 1, 판정 줄 없음), 두 번째는 성공.
        marker = os.path.join(self.proj, "codex-called")
        body = (
            "import os, sys\n"
            f"marker = {marker!r}\n"
            "if os.path.exists(marker):\n"
            "    print('교차 리뷰 판정: P0/P1 없음')\n"
            "else:\n"
            "    open(marker, 'w', encoding='utf-8').write('1')\n"
            "    print('Not inside a trusted directory', file=sys.stderr)\n"
            "    raise SystemExit(1)\n")
        cmd, env = self.setup_project(body)
        r1 = subprocess.run(cmd, capture_output=True, env=env)
        self.assertNotEqual(r1.returncode, 0, out(r1))
        self.assertNotIn("모든 항목 완료", out(r1))
        tasks = self.read_tasks()
        self.assertIn('cross_review: "pending"', tasks)
        self.assertIn("cross_note", tasks)
        self.assertIn("실행 실패", tasks)
        # 재실행: 구현을 다시 하지 않고 교차 리뷰부터 재시도해 완료.
        r2 = subprocess.run(cmd, capture_output=True, env=env)
        self.assertEqual(r2.returncode, 0, out(r2))
        tasks = self.read_tasks()
        self.assertNotIn('cross_review: "pending"', tasks)
        self.assertIn("교차 리뷰 수행", tasks)

    def test_cross_review_cli_missing_pending(self):
        cmd, env = self.setup_project("print('x')\n")
        env["HARNESS_CODEX_CMD"] = "   "
        r = subprocess.run(cmd, capture_output=True, env=env)
        self.assertNotEqual(r.returncode, 0, out(r))
        self.assertNotIn("모든 항목 완료", out(r))
        self.assertIn('cross_review: "pending"', self.read_tasks())

    def test_no_extensionless_path_mock_in_tests(self):
        # Windows PATHEXT에 안 잡히는 확장자 없는 PATH 목 재발 방지.
        # codex만이 아니라 python3/bash/gh 등 명령 전반을 본다.
        # 확장자 없는 목을 만들면 같은 파일에 .cmd/.bat/.exe 병행
        # 생성이 있어야 한다.
        import re
        commands = ("codex", "claude", "python3", "python", "bash",
                    "gh", "git", "node", "npm")
        tests_dir = os.path.join(ROOT, "tests")
        offenders = []
        for name in sorted(os.listdir(tests_dir)):
            if not name.endswith(".py") or \
                    name == os.path.basename(__file__):
                continue
            with open(os.path.join(tests_dir, name),
                      encoding="utf-8") as f:
                src = f.read()
            mocked = set()
            for cmd in commands:
                if re.search(r'join\(\w*(?:bin|bindir)\w*,\s*"%s"\)'
                             % cmd, src):
                    mocked.add(cmd)
            # for name in ("python3", "bash"): join(fake_bin, name) 형태
            for group in re.findall(
                    r'for \w+ in \(([^)]*)\):\s*\n\s*\w+ = '
                    r'os\.path\.join\(\w*(?:bin|bindir)\w*,', src):
                mocked.update(re.findall(r'"(\w+)"', group))
            for cmd in sorted(mocked & set(commands)):
                if not any(('%s%s' % (cmd, ext)) in src
                           or ('+ "%s"' % ext) in src
                           for ext in (".cmd", ".bat", ".exe")):
                    offenders.append("%s:%s" % (name, cmd))
        self.assertEqual(offenders, [])


class CleanupHelperTest(unittest.TestCase):
    def test_remove_tree_retry_absorbs_transient_lock(self):
        mod = load("test_false_assurance",
                   os.path.join(ROOT, "tests",
                                "test_false_assurance.py"))
        calls = []

        def flaky_rmtree(path):
            calls.append(path)
            if len(calls) < 3:
                raise PermissionError(32, "file in use")

        orig = mod.shutil.rmtree
        mod.shutil.rmtree = flaky_rmtree
        try:
            ok = mod.remove_tree_retry("some/path", attempts=5, delay=0)
        finally:
            mod.shutil.rmtree = orig
        self.assertTrue(ok)
        self.assertEqual(len(calls), 3)


class CreatePrCrossReviewBodyTest(unittest.TestCase):
    def setUp(self):
        self.mod = load("create_pr_template")
        self.tmp = tempfile.TemporaryDirectory()
        self.old_cwd = os.getcwd()
        os.chdir(self.tmp.name)

    def tearDown(self):
        os.chdir(self.old_cwd)
        self.tmp.cleanup()

    def args(self, **over):
        base = dict(title="제목", body=None, dry_run=True,
                    verify_result="verify.sh 통과", cross_review=None)
        base.update(over)
        return argparse.Namespace(**base)

    def write_tasks(self, text):
        with open("tasks.yaml", "w", encoding="utf-8", newline="\n") as f:
            f.write(text)

    def test_default_body_marks_cross_review_unrecorded(self):
        self.write_tasks(
            "tasks:\n  - id: REQ-001\n    title: 개발\n"
            "    status: done\n")
        _title, body = self.mod.resolve_title_body(self.args())
        self.assertIn("## 교차 리뷰", body)
        self.assertIn("미기록", body)

    def test_ledger_cross_note_auto_linked(self):
        self.write_tasks(
            "tasks:\n  - id: REQ-001\n    title: 개발\n"
            "    status: done\n"
            "    ralph_post_steps:\n"
            "      cross_review: \"done\"\n"
            "      cross_note: \"교차 리뷰 미수행 (codex CLI 없음)\"\n")
        _title, body = self.mod.resolve_title_body(self.args())
        self.assertIn("## 교차 리뷰", body)
        self.assertIn("교차 리뷰 미수행 (codex CLI 없음)", body)
        self.assertNotIn("미기록", body)

    def test_explicit_cross_review_option(self):
        self.write_tasks(
            "tasks:\n  - id: REQ-001\n    title: 개발\n"
            "    status: done\n")
        _t, body = self.mod.resolve_title_body(
            self.args(cross_review="performed"))
        self.assertIn("교차 리뷰 수행", body)
        _t, body = self.mod.resolve_title_body(
            self.args(cross_review="skipped:codex CLI 없음"))
        self.assertIn("교차 리뷰 미수행 (codex CLI 없음)", body)


if __name__ == "__main__":
    unittest.main()
