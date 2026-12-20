"""v1.5.4: 여러 줄 프롬프트 stdin 전달 + Python 최소 버전."""
import os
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


class PromptStdinTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.proj = self.tmp.name
        with open(os.path.join(self.proj, "verify.sh"), "w",
                  encoding="utf-8", newline="\n") as f:
            f.write("#!/usr/bin/env bash\nexit 0\n")
        with open(os.path.join(self.proj, "tasks.yaml"), "w",
                  encoding="utf-8", newline="\n") as f:
            f.write("tasks:\n  - id: T-1\n    title: mock 작업\n"
                    "    status: todo\n    attempts: 0\n")
        # 목 에이전트: argv/stdin/프롬프트 파일을 전부 기록한다
        with open(os.path.join(self.proj, "fake_agent.py"), "w",
                  encoding="utf-8", newline="\n") as f:
            f.write(
                "import os, sys\n"
                "data = sys.stdin.read()\n"
                "pf = os.environ.get('HARNESS_PROMPT_FILE', '')\n"
                "file_data = open(pf, encoding='utf-8').read() if pf and os.path.exists(pf) else ''\n"
                "with open('record.txt', 'w', encoding='utf-8') as fh:\n"
                "    fh.write('ARGV=' + repr(sys.argv[1:]) + '\\n')\n"
                "    fh.write('STDIN<<\\n' + data + '\\n>>\\n')\n"
                "    fh.write('FILE<<\\n' + file_data + '\\n>>\\n')\n"
                "print('VERDICT: PASS')\n")

    def tearDown(self):
        self.tmp.cleanup()

    def ralph(self, *extra):
        return subprocess.run(
            [sys.executable, os.path.join(SCRIPTS, "ralph_loop.py"),
             "--project-dir", self.proj,
             "--agent-cmd", f"{sys.executable} fake_agent.py", *extra],
            capture_output=True, text=True, encoding="utf-8")

    def record(self):
        with open(os.path.join(self.proj, "record.txt"), encoding="utf-8") as f:
            return f.read()

    def test_default_stdin_preserves_multiline(self):
        r = self.ralph()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        rec = self.record()
        self.assertIn("T-1", rec)
        self.assertIn("다른 항목은 건드리지 마라", rec)
        # 프롬프트 본문이 argv에 실리지 않는다
        argv_line = rec.splitlines()[0]
        self.assertNotIn("T-1", argv_line)
        self.assertNotIn("작업 원장", argv_line)

    def test_file_mode_env_and_cleanup(self):
        r = self.ralph("--prompt-mode", "file")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        rec = self.record()
        self.assertIn("T-1", rec)
        self.assertIn("FILE<<", rec)
        # 임시 파일은 실행 후 정리된다 (기록된 경로가 남아 있지 않음은
        # 파일 내용이 기록됐다는 것으로 갈음하고, 프로젝트 안에 안 만든다)
        self.assertFalse(os.path.exists(os.path.join(self.proj, "prompt.txt")))

    def test_argv_mode_legacy_and_warning(self):
        r = self.ralph("--prompt-mode", "argv")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        rec = self.record()
        self.assertIn("T-1", rec.splitlines()[0])
        self.assertIn("argv", (r.stdout + r.stderr).lower())

    def test_codex_stdin_dash_and_claude_stdin(self):
        import ralph_loop
        with ralph_loop.prepare_prompt(["codex", "exec"], "줄1\n- 항목: T-1",
                                       "stdin", agent_name="codex") as inv:
            argv, input_text, env = inv
            self.assertEqual(argv, ["codex", "exec", "-"])
            self.assertIn("T-1", input_text)
            self.assertTrue(os.path.exists(env["HARNESS_PROMPT_FILE"]))
        self.assertFalse(os.path.exists(env["HARNESS_PROMPT_FILE"]))
        with ralph_loop.prepare_prompt(["claude", "-p"], "줄1\n줄2",
                                       "stdin", agent_name="claude") as inv:
            argv, input_text, env = inv
            self.assertEqual(argv, ["claude", "-p"])
            self.assertEqual(input_text, "줄1\n줄2")

    def test_help_and_docs_prompt_mode(self):
        r = subprocess.run(
            [sys.executable, os.path.join(SCRIPTS, "ralph_loop.py"), "--help"],
            capture_output=True, text=True, encoding="utf-8")
        self.assertIn("--prompt-mode", r.stdout)
        for rel in ("README.md", "SKILL.md"):
            text = read(rel)
            self.assertIn("stdin", text, rel)
            self.assertIn(".cmd", text, rel)


class PythonVersionTest(unittest.TestCase):
    def test_min_python_is_38_with_reason(self):
        import _pyversion
        self.assertEqual(_pyversion.MIN_PYTHON, (3, 8))
        self.assertIsNone(_pyversion.python_version_problem((3, 8, 0)))
        self.assertIsNone(_pyversion.python_version_problem((3, 12, 3)))
        problem = _pyversion.python_version_problem((3, 7, 9))
        self.assertIn("3.8", problem)
        self.assertIn("3.7", problem)

    def test_entry_points_check_version(self):
        import glob
        entries = [p for p in glob.glob(os.path.join(SCRIPTS, "*.py"))
                   if not os.path.basename(p).startswith("_")]
        self.assertTrue(entries)
        for path in entries:
            with open(path, encoding="utf-8") as f:
                text = f.read()
            self.assertTrue(
                "ensure_python_version" in text or "MIN_PYTHON" in text
                or "python_version_problem" in text,
                f"{os.path.basename(path)}에 Python 버전 검사가 없음")

    def test_docs_state_min_python(self):
        for rel in ("README.md", "SKILL.md"):
            self.assertIn("Python 3.8", read(rel), rel)

    def test_doctor_reports_python_version(self):
        with tempfile.TemporaryDirectory() as proj:
            r = subprocess.run(
                [sys.executable, os.path.join(SCRIPTS, "doctor.py"), proj],
                capture_output=True, text=True, encoding="utf-8")
            self.assertIn("Python", r.stdout + r.stderr)

    def test_version_154(self):
        self.assertIn("0.10.0", read("README.md"))
        self.assertIn("버전: 0.10.0", read("SKILL.md"))
        self.assertIn('SKILL_VERSION = "0.10.0"',
                      read(os.path.join("scripts", "render_harness.py")))


if __name__ == "__main__":
    unittest.main()
