"""v0.12.27: 훅 자가진단(hook_selftest.py) — fixture 단일 원본, --json,
파일 무변경, 세션 발동과 다르다는 명시."""
import os
os.environ.setdefault("PYTHONIOENCODING", "utf-8")
import json
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPTS = os.path.join(ROOT, "scripts")
sys.path.insert(0, SCRIPTS)


def snapshot(root):
    out = {}
    for dirpath, dirs, names in os.walk(root):
        dirs[:] = [d for d in dirs if d != "__pycache__"]
        for name in names:
            path = os.path.join(dirpath, name)
            with open(path, "rb") as f:
                out[os.path.relpath(path, root)] = f.read()
    return out


class HookSelftestTest(unittest.TestCase):
    def setUp(self):
        import hook_selftest
        import render_harness as rh
        self.selftest = hook_selftest
        self.tmp = tempfile.TemporaryDirectory()
        self.proj = self.tmp.name
        hook = os.path.join(self.proj, ".claude", "hooks",
                            "protect_paths.py")
        os.makedirs(os.path.dirname(hook))
        seed = {"permission": {"deny_paths": [".env", "~/.ssh/**"],
                               "deny_commands": ["rm -rf"],
                               "network": "ask"}}
        with open(hook, "w", encoding="utf-8", newline="\n") as f:
            f.write(rh.render_protect_paths(seed))

    def tearDown(self):
        self.tmp.cleanup()

    def test_fixture_has_blocked_and_allowed_pairs(self):
        cases = self.selftest.load_cases()
        blocked = [c for c in cases if c["expect_exit"] == 2]
        allowed = [c for c in cases if c["expect_exit"] == 0]
        self.assertGreaterEqual(len(blocked), 5)
        self.assertGreaterEqual(len(allowed), 5)
        self.assertEqual(len({c["id"] for c in cases}), len(cases))
        for c in cases:  # 스키마: 키·expect_exit·payload/raw 배타 (N52·N54)
            self.assertTrue({"id", "label", "expect_exit"} <= set(c), c)
            self.assertIn(c["expect_exit"], (0, 2), c)
            self.assertNotEqual("payload" in c, "raw" in c, c)

    def test_selftest_passes_and_changes_no_files(self):
        before = snapshot(self.proj)
        report = self.selftest.selftest(self.proj)
        self.assertEqual(report["failed"], 0, report["cases"])
        self.assertEqual(report["passed"], len(report["cases"]))
        self.assertIn("세션에서", report["note"])
        self.assertEqual(snapshot(self.proj), before)

    def test_cli_json_and_exit_codes(self):
        script = os.path.join(SCRIPTS, "hook_selftest.py")
        ok = subprocess.run([sys.executable, script, self.proj, "--json"],
                            capture_output=True, text=True,
                            encoding="utf-8")
        self.assertEqual(ok.returncode, 0, ok.stderr)
        report = json.loads(ok.stdout)
        self.assertEqual(report["failed"], 0)
        self.assertTrue(all("exit_code" in c for c in report["cases"]))
        with tempfile.TemporaryDirectory() as empty:
            missing = subprocess.run([sys.executable, script, empty],
                                     capture_output=True, text=True,
                                     encoding="utf-8")
            self.assertEqual(missing.returncode, 2)
            self.assertIn("찾지 못했습니다", missing.stdout)

    def test_bad_or_empty_fixture_is_error_exit_2(self):
        # N51: fixture 없음·손상·빈 케이스는 트레이스백이 아니라 error 보고
        for content in (None, "not json", '{"cases": []}',
                        '{"cases": [{"id": "x"}]}'):
            with tempfile.TemporaryDirectory() as d:
                path = os.path.join(d, "cases.json")
                if content is not None:
                    with open(path, "w", encoding="utf-8") as f:
                        f.write(content)
                report = self.selftest.selftest(self.proj, cases_path=path)
                self.assertIn("error", report, content)
                self.assertEqual(report["cases"], [])

    def test_quote_in_project_path_and_timeout(self):
        # N51: 경로에 따옴표가 있어도 payload JSON이 깨지지 않는다
        case = {"id": "abs", "label": "abs", "expect_exit": 2,
                "payload": {"tool_name": "Read",
                            "tool_input": {"file_path": "{project}/.env"}}}
        seen = {}

        def fake_runner(cmd, **kw):
            seen["stdin"] = kw["input"]
            seen["timeout"] = kw["timeout"]
            raise subprocess.TimeoutExpired(cmd, kw["timeout"])

        result = self.selftest.run_case(
            "hook", '/tmp/a"b', case, runner=fake_runner, timeout=7)
        self.assertEqual(json.loads(seen["stdin"])["tool_input"]["file_path"],
                         '/tmp/a"b/.env')
        self.assertEqual(seen["timeout"], 7)
        self.assertIsNone(result["exit_code"])
        self.assertFalse(result["ok"])

    def test_cli_bad_fixture_and_timeout_exit_2(self):
        # N56: 손상 fixture·잘못된 --timeout은 CLI에서도 exit 2 (트레이스백 없음)
        import shutil
        with tempfile.TemporaryDirectory() as d:
            for name in ("hook_selftest.py", "_pyversion.py"):
                shutil.copy(os.path.join(SCRIPTS, name), os.path.join(d, name))
            with open(os.path.join(d, "hook_selftest_cases.json"), "w",
                      encoding="utf-8") as f:
                f.write('{"cases": "abc"}')
            bad = subprocess.run(
                [sys.executable, os.path.join(d, "hook_selftest.py"), self.proj],
                capture_output=True, text=True, encoding="utf-8")
            self.assertEqual(bad.returncode, 2, bad.stdout + bad.stderr)
            self.assertIn("리스트여야", bad.stdout)
            self.assertNotIn("Traceback", bad.stderr)
        script = os.path.join(SCRIPTS, "hook_selftest.py")
        for value in ("0", "-1", "nan", "inf"):
            result = subprocess.run(
                [sys.executable, script, self.proj, "--timeout", value],
                capture_output=True, text=True, encoding="utf-8")
            self.assertEqual(result.returncode, 2, value)
        # 타입이 틀린 fixture도 ValueError로 거부
        for content in ('{"cases": [{"id": "x", "label": 1,'
                        ' "expect_exit": 0, "payload": {}}]}',
                        '{"cases": [{"id": "x", "label": "x",'
                        ' "expect_exit": 0, "raw": 1}]}',
                        '{"cases": [{"id": ["a"], "label": "x",'
                        ' "expect_exit": 0, "payload": {}}]}',
                        '{"cases": [{"id": "x", "label": "x",'
                        ' "expect_exit": false, "payload": {}}]}'):
            with tempfile.TemporaryDirectory() as d:
                path = os.path.join(d, "cases.json")
                with open(path, "w", encoding="utf-8") as f:
                    f.write(content)
                with self.assertRaises(ValueError):
                    self.selftest.load_cases(path)

    def test_broken_hook_reports_failure_exit_1(self):
        hook = os.path.join(self.proj, ".claude", "hooks",
                            "protect_paths.py")
        with open(hook, "w", encoding="utf-8", newline="\n") as f:
            f.write("import sys\nsys.exit(0)\n")
        script = os.path.join(SCRIPTS, "hook_selftest.py")
        result = subprocess.run([sys.executable, script, self.proj],
                                capture_output=True, text=True,
                                encoding="utf-8")
        self.assertEqual(result.returncode, 1)
        self.assertIn("FAIL", result.stdout)
        # N59: 깨진 훅의 같은 stderr는 텍스트에서 한 번만, JSON은 케이스별 유지
        with open(hook, "w", encoding="utf-8", newline="\n") as f:
            f.write("def broken(:\n")
        result = subprocess.run([sys.executable, script, self.proj],
                                capture_output=True, text=True,
                                encoding="utf-8")
        self.assertEqual(result.returncode, 1)
        self.assertEqual(result.stdout.count("(위와 같은 stderr)"), 20)
        self.assertEqual(result.stdout.count("def broken"), 1)
        result = subprocess.run([sys.executable, script, self.proj, "--json"],
                                capture_output=True, text=True,
                                encoding="utf-8")
        self.assertEqual(result.returncode, 1)
        report = json.loads(result.stdout)
        self.assertTrue(all(c["stderr"] for c in report["cases"]))


if __name__ == "__main__":
    unittest.main()
