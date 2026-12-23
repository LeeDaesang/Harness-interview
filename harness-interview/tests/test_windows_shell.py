"""v1.5.4 Windows 실검증 3차 시정 테스트.

1) 목 본문 문자열 안 open() 인코딩 미지정 전수 검사
2) verify 셸 해석: HARNESS_VERIFY_SHELL > Git Bash > PATH bash(WSL 제외) > sh
3) .bat 목 인자 기록: echo %* 방식 금지 (cmd 특수문자에서 깨짐)
"""
import importlib.util
import os
import re
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPTS = os.path.join(ROOT, "scripts")


def load_ralph():
    spec = importlib.util.spec_from_file_location(
        "ralph_loop_v153", os.path.join(SCRIPTS, "ralph_loop.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def read(rel):
    with open(os.path.join(ROOT, rel), encoding="utf-8") as f:
        return f.read()


class TestMockBodyEncoding(unittest.TestCase):
    def test_no_open_without_encoding_anywhere(self):
        # 실제 코드뿐 아니라 문자열로 심은 목 본문 안 open()까지 검사한다.
        offenders = []
        for base in ("tests", "scripts"):
            for name in sorted(os.listdir(os.path.join(ROOT, base))):
                if not name.endswith(".py") or name == os.path.basename(__file__):
                    continue
                src = read(os.path.join(base, name))
                for m in re.finditer(r"(?<![\w.])open\(", src):
                    # 괄호 균형으로 호출 전체를 잡는다 (다중행 open 포함)
                    depth, i = 0, m.end() - 1
                    while i < len(src):
                        if src[i] == "(":
                            depth += 1
                        elif src[i] == ")":
                            depth -= 1
                            if depth == 0:
                                break
                        i += 1
                    call = src[m.start():i + 1]
                    if "encoding" in call:
                        continue
                    if re.search(r"""['"][rwa+]*b[rwa+]*['"]""", call):
                        continue  # 바이너리 모드는 인코딩 불필요
                    line = src[:m.start()].count("\n") + 1
                    offenders.append(f"{base}/{name}:{line}: {call[:80]}")
        self.assertEqual(offenders, [])

    def test_bat_mocks_do_not_echo_percent_star(self):
        for name in sorted(os.listdir(os.path.join(ROOT, "tests"))):
            if not name.endswith(".py") or name == os.path.basename(__file__):
                continue
            src = read(os.path.join("tests", name))
            self.assertNotIn("echo %*", src, name)
            self.assertNotIn("%* >>", src, name)


class TestVerifyShellResolution(unittest.TestCase):
    def setUp(self):
        self.ralph = load_ralph()
        self.assertTrue(hasattr(self.ralph, "resolve_verify_shell"),
                        "resolve_verify_shell 헬퍼가 있어야 한다")

    def resolve(self, env=None, which_map=None, existing=(), windows=True):
        which_map = which_map or {}
        return self.ralph.resolve_verify_shell(
            env=env or {}, which=lambda n: which_map.get(n),
            exists=lambda p: p in existing, windows=windows)

    def test_env_override_wins(self):
        shell = self.resolve(
            env={"HARNESS_VERIFY_SHELL": r"D:\tools\bash.exe"},
            which_map={"bash": r"C:\WINDOWS\system32\bash.exe"},
            existing={r"D:\tools\bash.exe"})
        self.assertEqual(shell, r"D:\tools\bash.exe")

    def test_env_override_invalid_returns_none(self):
        shell = self.resolve(
            env={"HARNESS_VERIFY_SHELL": r"D:\nope\bash.exe"},
            which_map={"bash": "/usr/bin/bash"}, existing=set())
        self.assertIsNone(shell)

    def test_wsl_bash_excluded_git_bash_chosen(self):
        git = r"C:\Program Files\Git\bin\bash.exe"
        shell = self.resolve(
            env={"ProgramFiles": r"C:\Program Files"},
            which_map={"bash": r"C:\WINDOWS\system32\bash.exe"},
            existing={git})
        self.assertEqual(shell, git)

    def test_path_bash_non_wsl_chosen(self):
        shell = self.resolve(
            which_map={"bash": r"C:\msys64\usr\bin\bash.exe"}, existing=set())
        self.assertEqual(shell, r"C:\msys64\usr\bin\bash.exe")

    def test_sh_fallback_when_only_wsl_bash(self):
        shell = self.resolve(
            which_map={"bash": r"C:\WINDOWS\system32\bash.exe",
                       "sh": r"C:\msys64\usr\bin\sh.exe"}, existing=set())
        self.assertEqual(shell, r"C:\msys64\usr\bin\sh.exe")

    def test_none_when_no_suitable_shell(self):
        shell = self.resolve(
            which_map={"bash": r"C:\Users\u\AppData\Local\Microsoft"
                               r"\WindowsApps\bash.exe"}, existing=set())
        self.assertIsNone(shell)

    def test_posix_uses_bash_then_sh(self):
        self.assertEqual(
            self.resolve(which_map={"bash": "/bin/bash"}, windows=False),
            "/bin/bash")
        self.assertEqual(
            self.resolve(which_map={"sh": "/bin/sh"}, windows=False), "/bin/sh")

    def test_ralph_fails_clearly_when_shell_missing(self):
        with tempfile.TemporaryDirectory() as proj:
            with open(os.path.join(proj, "verify.sh"), "w",
                      encoding="utf-8", newline="\n") as f:
                f.write("#!/bin/bash\nexit 0\n")
            with open(os.path.join(proj, "tasks.yaml"), "w",
                      encoding="utf-8", newline="\n") as f:
                f.write("tasks:\n  - id: T-1\n    title: 작업\n"
                        "    status: todo\n    attempts: 0\n")
            env = dict(os.environ)
            env["HARNESS_VERIFY_SHELL"] = os.path.join(proj, "no-such-bash.exe")
            r = subprocess.run(
                [sys.executable, os.path.join(SCRIPTS, "ralph_loop.py"),
                 "--project-dir", proj, "--agent-cmd",
                 f"{sys.executable} -c pass"],
                capture_output=True, text=True, encoding="utf-8", env=env)
            self.assertNotEqual(r.returncode, 0, r.stdout + r.stderr)
            self.assertIn("HARNESS_VERIFY_SHELL", r.stdout + r.stderr)
            self.assertIn("Git Bash", r.stdout + r.stderr)

    def test_stop_verify_template_uses_same_resolution(self):
        src = read("scripts/render_harness.py")
        self.assertIn("HARNESS_VERIFY_SHELL", src)
        self.assertNotIn('subprocess.run(["bash", "./verify.sh"]', src)

    def test_version_153(self):
        self.assertIn("0.11.0", read("README.md"))
        self.assertIn("버전: 0.11.0", read("SKILL.md"))
        self.assertIn('SKILL_VERSION = "0.11.0"',
                      read("scripts/render_harness.py"))


if __name__ == "__main__":
    unittest.main()
