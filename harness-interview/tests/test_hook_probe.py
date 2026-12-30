"""v0.9.5: doctor 훅 명령 실행 프로브와 Windows 테스트 기대값 수정."""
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


def read(rel):
    with open(os.path.join(ROOT, rel), encoding="utf-8") as f:
        return f.read()


class Completed:
    def __init__(self, returncode=0, stdout="", stderr=""):
        self.returncode = returncode
        self.stdout = stdout
        self.stderr = stderr


class HookCommandProbeTest(unittest.TestCase):
    def setUp(self):
        import doctor
        self.doctor = doctor
        self.commands = [
            'python3 "${CLAUDE_PROJECT_DIR:-.}/.claude/hooks/'
            'protect_paths.py"',
            'python3 "${CLAUDE_PROJECT_DIR:-.}/scripts/nag_on_start.py"',
            'bash "${CLAUDE_PROJECT_DIR:-.}/.claude/hooks/'
            'stop_verify.sh"',
        ]

    def test_broken_python_shim_is_detected_by_execution(self):
        calls = []

        def runner(argv, **kwargs):
            calls.append((argv, kwargs))
            if "python3" in argv[0]:
                return Completed(1, stderr="pyenv: python3 not configured")
            return Completed(0, stdout="GNU bash, version 5.2.15")

        problems = self.doctor.hook_command_problems(
            self.commands,
            which=lambda name: "/fake/bin/" + name,
            runner=runner,
            system="Windows")
        self.assertTrue(any("python3" in p and "실행" in p
                            for p in problems), problems)
        # 같은 python3 명령이 여러 개여도 프로브는 한 번만 실행한다.
        self.assertEqual(
            sum(1 for argv, _ in calls if "python3" in argv[0]), 1)
        self.assertTrue(all(kwargs.get("timeout") for _, kwargs in calls))

    def test_old_python_version_is_detected(self):
        def runner(argv, **kwargs):
            if "python3" in argv[0]:
                return Completed(0, stdout="Python 3.7.17")
            return Completed(0, stdout="GNU bash, version 5.2.15")

        problems = self.doctor.hook_command_problems(
            self.commands,
            which=lambda name: "/fake/bin/" + name,
            runner=runner,
            system="Linux")
        self.assertTrue(any("3.8" in p and "3.7" in p
                            for p in problems), problems)

    def test_missing_python_and_bash_are_detected(self):
        problems = self.doctor.hook_command_problems(
            self.commands, which=lambda name: None,
            runner=lambda *a, **k: self.fail("없는 명령은 실행하면 안 됨"),
            system="Windows")
        self.assertTrue(any("python3" in p for p in problems), problems)
        self.assertTrue(any("bash" in p and "Git Bash" in p
                            for p in problems), problems)

    def test_broken_bash_shim_is_detected_by_execution(self):
        def runner(argv, **kwargs):
            if "bash" in argv[0]:
                return Completed(1, stderr="bash shim is broken")
            return Completed(0, stdout="Python 3.12.1")

        problems = self.doctor.hook_command_problems(
            self.commands,
            which=lambda name: "/fake/bin/" + name,
            runner=runner,
            system="Windows")
        self.assertTrue(any("bash" in p and "실행" in p
                            for p in problems), problems)

    def test_wsl_bash_is_not_accepted_on_windows(self):
        def which(name):
            if name == "bash":
                return r"C:\Windows\System32\bash.exe"
            return r"C:\Python312\python3.exe"

        problems = self.doctor.hook_command_problems(
            self.commands, which=which,
            runner=lambda argv, **kwargs: Completed(
                0, stdout="Python 3.12.1"),
            system="Windows")
        self.assertTrue(any("WSL" in p and "Git Bash" in p
                            for p in problems), problems)

    def test_healthy_python_and_bash_pass(self):
        seen = []

        def runner(argv, **kwargs):
            seen.append(argv)
            if "python3" in argv[0]:
                return Completed(0, stdout="Python 3.12.1")
            return Completed(0, stdout="GNU bash, version 5.2.15")

        problems = self.doctor.hook_command_problems(
            self.commands,
            which=lambda name: "/fake/bin/" + name,
            runner=runner,
            system="Windows")
        self.assertEqual(problems, [])
        self.assertEqual(len(seen), 2)

    def test_doctor_warns_for_broken_shims_in_path(self):
        with tempfile.TemporaryDirectory() as proj:
            seed = os.path.join(proj, "harness-seed.yaml")
            with open(EXAMPLE_SEED, encoding="utf-8") as f:
                seed_text = f.read()
            with open(seed, "w", encoding="utf-8", newline="\n") as f:
                f.write(seed_text)
            rendered = subprocess.run(
                [sys.executable, os.path.join(SCRIPTS, "render_harness.py"),
                 seed, "--project-dir", proj],
                capture_output=True, text=True, encoding="utf-8")
            self.assertEqual(rendered.returncode, 0,
                             rendered.stdout + rendered.stderr)

            fake_bin = os.path.join(proj, "fake-bin")
            os.mkdir(fake_bin)
            for name in ("python3", "bash"):
                path = os.path.join(fake_bin, name)
                with open(path, "w", encoding="utf-8", newline="\n") as f:
                    f.write("#!/bin/sh\necho broken shim >&2\nexit 1\n")
                os.chmod(path, 0o755)
                # Windows PATHEXT는 확장자 없는 목을 찾지 못하므로
                # .cmd 목을 병행 생성한다(gh 목과 같은 기존 관례).
                cmd_path = os.path.join(fake_bin, name + ".cmd")
                with open(cmd_path, "w", encoding="utf-8",
                          newline="\r\n") as f:
                    f.write("@echo off\r\necho broken shim 1>&2\r\n"
                            "exit /b 1\r\n")
            env = dict(os.environ)
            env["PATH"] = fake_bin + os.pathsep + env.get("PATH", "")
            doctor = subprocess.run(
                [sys.executable, os.path.join(SCRIPTS, "doctor.py"), proj],
                capture_output=True, text=True, encoding="utf-8", env=env)
            self.assertIn("FAIL 0", doctor.stdout, doctor.stdout)
            self.assertIn("훅 명령의 python3", doctor.stdout)
            self.assertIn("훅 명령의 bash", doctor.stdout)
            self.assertNotIn("훅 명령 실행 가능", doctor.stdout)


class WindowsWarnExpectationTest(unittest.TestCase):
    def test_security_tests_do_not_require_warn_zero(self):
        text = read(os.path.join("tests", "test_security_hardening.py"))
        self.assertNotIn('assertIn("WARN 0"', text)
        self.assertGreaterEqual(text.count('assertIn("FAIL 0"'), 2)


class Version095Test(unittest.TestCase):
    def test_version_and_windows_prerequisites(self):
        self.assertIn("0.12.26", read("README.md"))
        self.assertIn("버전: 0.12.26", read("SKILL.md"))
        self.assertIn('SKILL_VERSION = "0.12.26"',
                      read(os.path.join("scripts", "render_harness.py")))
        self.assertIn("## 0.9.5", read("CHANGELOG.md"))
        readme = read("README.md")
        self.assertIn("`python3` 별칭이 실제 Python 3.8+", readme)
        self.assertIn("PATH에 Git Bash의 `bash`", readme)


if __name__ == "__main__":
    unittest.main()
