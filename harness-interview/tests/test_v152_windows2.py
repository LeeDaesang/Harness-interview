#!/usr/bin/env python3
"""v1.5.2 Windows 실검증 2차 시정 테스트.

1) ralph --agent-cmd의 Windows 백슬래시 경로가 shlex posix 모드로 깨지지 않는다.
2) gh/codex 등 목·실행 파일은 Windows PATHEXT(.bat/.cmd)까지 해석한다.
3) 테스트·스크립트의 텍스트 open은 encoding="utf-8" 고정.
4) 대시보드 열기 명령은 환경변수로 주입 가능해 Windows start 내장 없이도
   테스트할 수 있고, 테스트는 파일 핸들을 닫는다.
"""
import ast
import importlib.util
import os
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPTS = os.path.join(ROOT, "scripts")
TESTS = os.path.join(ROOT, "tests")


def _load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _py_files(directory):
    return [os.path.join(directory, n) for n in sorted(os.listdir(directory))
            if n.endswith(".py")]


class AgentCmdSplitTest(unittest.TestCase):
    def test_windows_backslash_path_preserved(self):
        ralph = _load("ralph_loop_v152", os.path.join(SCRIPTS, "ralph_loop.py"))
        argv = ralph.split_agent_cmd(
            r"C:\Users\tomas\python.exe fake_agent.py", windows=True)
        self.assertEqual(argv, [r"C:\Users\tomas\python.exe", "fake_agent.py"])

    def test_windows_quoted_path_with_spaces(self):
        ralph = _load("ralph_loop_v152q", os.path.join(SCRIPTS, "ralph_loop.py"))
        argv = ralph.split_agent_cmd(
            r'"C:\Program Files\Python\python.exe" "my agent.py" --flag "a b"',
            windows=True)
        self.assertEqual(argv, [r"C:\Program Files\Python\python.exe",
                                "my agent.py", "--flag", "a b"])

    def test_posix_quoting_unchanged(self):
        ralph = _load("ralph_loop_v152p", os.path.join(SCRIPTS, "ralph_loop.py"))
        self.assertEqual(
            ralph.split_agent_cmd("claude -p 'hello world'", windows=False),
            ["claude", "-p", "hello world"])

    def test_no_bare_shlex_split_in_scripts(self):
        offenders = []
        for path in _py_files(SCRIPTS):
            with open(path, encoding="utf-8") as fh:
                tree = ast.parse(fh.read(), path)
            for node in ast.walk(tree):
                if (isinstance(node, ast.Call)
                        and isinstance(node.func, ast.Attribute)
                        and node.func.attr == "split"
                        and isinstance(node.func.value, ast.Name)
                        and node.func.value.id == "shlex"
                        and not any(kw.arg == "posix" for kw in node.keywords)):
                    offenders.append(f"{os.path.basename(path)}:{node.lineno}")
        self.assertEqual(offenders, [],
                         "posix 지정 없는 shlex.split: " + ", ".join(offenders))


class ExecutableResolutionTest(unittest.TestCase):
    """Windows CreateProcess는 PATHEXT(.bat/.cmd)를 찾지 못하므로,
    실행 전에 shutil.which로 실제 경로를 해석해야 한다."""

    def test_templates_resolve_executable_via_which(self):
        for name in ("sync_issues_template.py", "create_pr_template.py",
                     "ralph_loop.py"):
            with open(os.path.join(SCRIPTS, name), encoding="utf-8") as fh:
                src = fh.read()
            self.assertIn("shutil.which", src, name)
            self.assertRegex(src, r"which\([^)]*\[0\]\)",
                             f"{name}: 실행 파일 argv[0]를 which로 해석해야 한다")

    def test_mock_sites_create_bat_siblings(self):
        # 목 실행 파일을 만드는 지점마다 .bat 병행 생성이 있어야 한다
        with open(os.path.join(TESTS, "test_harness.py"), encoding="utf-8") as fh:
            src = fh.read()
        # gh 목, codex/claude 목 (.bat 병행)
        self.assertGreaterEqual(src.count(".bat"), 2)


class EncodingPinTest(unittest.TestCase):
    def test_all_text_open_pin_utf8(self):
        offenders = []
        for directory in (TESTS, SCRIPTS):
            for path in _py_files(directory):
                with open(path, encoding="utf-8") as fh:
                    tree = ast.parse(fh.read(), path)
                for node in ast.walk(tree):
                    if not (isinstance(node, ast.Call)
                            and isinstance(node.func, ast.Name)
                            and node.func.id == "open"):
                        continue
                    mode = "r"
                    if len(node.args) >= 2 and isinstance(node.args[1], ast.Constant):
                        mode = node.args[1].value
                    for kw in node.keywords:
                        if kw.arg == "mode" and isinstance(kw.value, ast.Constant):
                            mode = kw.value.value
                    if not isinstance(mode, str) or "b" in mode:
                        continue
                    enc = next((kw.value for kw in node.keywords
                                if kw.arg == "encoding"), None)
                    if not (isinstance(enc, ast.Constant) and enc.value == "utf-8"):
                        offenders.append(
                            f"{os.path.basename(path)}:{node.lineno} mode={mode!r}")
        self.assertEqual(offenders, [],
                         "encoding='utf-8' 없는 텍스트 open: "
                         + ", ".join(offenders))


class VersionTest(unittest.TestCase):
    def test_version_152(self):
        for rel in ("README.md", "SKILL.md", "CHANGELOG.md"):
            with open(os.path.join(ROOT, rel), encoding="utf-8") as fh:
                self.assertIn("0.10.0", fh.read(), rel)
        with open(os.path.join(SCRIPTS, "render_harness.py"),
                  encoding="utf-8") as fh:
            self.assertIn('SKILL_VERSION = "0.10.0"', fh.read())


if __name__ == "__main__":
    unittest.main()
