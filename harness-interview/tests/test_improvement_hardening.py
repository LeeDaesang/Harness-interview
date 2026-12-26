#!/usr/bin/env python3
"""v0.11.0 개선 하드닝 3건.

1. CI 하드닝: 자체 ci.yml·생성 워크플로에 permissions contents:read,
   checkout persist-credentials:false, timeout-minutes, 액션 SHA 핀.
2. MCP 핀 판정 강화: 범위·태그(@^1·@next 등)는 핀 아님, uvx·docker·
   원격 URL도 검사 대상, 보존된 기존 서버도 핀 검사 (WARN+기록 유지).
3. 공허 verify: 테스트 0건 통과(gradle NO-SOURCE, go no test files 등)를
   실패로 판정하되, 정상 테스트 실행 출력은 막지 않는다 (허용 쌍).
"""
import contextlib
import io
import json
import os
os.environ.setdefault("PYTHONIOENCODING", "utf-8")
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPTS = str(ROOT / "scripts")
sys.path.insert(0, SCRIPTS)

import render_harness as rh  # noqa: E402


def assert_workflow_hardened(case, text):
    # 최소 권한: 최상위 permissions contents: read
    case.assertRegex(text, r"(?m)^permissions:\s*\n\s+contents:\s*read\s*$")
    # 잡 타임아웃 상한
    case.assertRegex(text, r"(?m)^\s+timeout-minutes:\s*[0-9]+\s*$")
    # checkout 자격증명 잔류 방지
    case.assertIn("persist-credentials: false", text)
    # 모든 uses:는 40자 SHA 핀 + 버전 주석 (이동 가능한 태그 금지)
    uses = re.findall(r"(?m)^\s*-?\s*uses:\s*(\S+)(.*)$", text)
    case.assertTrue(uses, text)
    for ref, rest in uses:
        case.assertRegex(ref, r"^[\w.-]+/[\w.-]+@[0-9a-f]{40}$", ref)
        case.assertRegex(rest, r"#\s*v[0-9]", ref)


class CiHardeningTest(unittest.TestCase):
    def test_own_ci_workflow_hardened(self):
        text = (ROOT / ".github" / "workflows" / "ci.yml").read_text(
            encoding="utf-8")
        assert_workflow_hardened(self, text)

    def test_generated_ci_workflow_hardened(self):
        # verify.sh 경유와 폴백(명령 직접 실행) 양쪽 모두 같은 하드닝
        for seed in (
                {"verification": {"verify_script": True, "ci_gate": True},
                 "stack": {"test_cmd": "pytest -q"}},
                {"verification": {"verify_script": False, "ci_gate": True},
                 "stack": {"test_cmd": "pytest -q"}}):
            with self.subTest(seed=seed):
                assert_workflow_hardened(
                    self, rh.render_ci_workflow(seed, []))


class McpPinTest(unittest.TestCase):
    def pinned(self, config):
        return rh._mcp_pinned(config)

    def test_npm_range_and_tag_not_pinned(self):
        for spec in ("pkg", "pkg@latest", "pkg@next", "pkg@beta",
                     "pkg@^1", "pkg@^1.2.3", "pkg@~1.2", "pkg@1",
                     "pkg@1.2", "pkg@1.x", "pkg@*", "pkg@>=1.0.0",
                     "@scope/pkg", "@scope/pkg@next", "@scope/pkg@^2"):
            with self.subTest(spec=spec):
                self.assertFalse(self.pinned(
                    {"command": "npx", "args": ["-y", spec]}))

    def test_npm_exact_version_pinned(self):
        for spec in ("pkg@1.2.3", "@scope/pkg@1.2.3",
                     "pkg@1.2.3-beta.1", "pkg@v1.2.3"):
            with self.subTest(spec=spec):
                self.assertTrue(self.pinned(
                    {"command": "npx", "args": ["-y", spec]}))
        # --registry 주입(사내 미러)이 있어도 패키지 인자를 찾는다
        self.assertTrue(self.pinned(
            {"command": "npx",
             "args": ["--registry=https://mirror.example.com", "-y",
                      "@upstash/context7-mcp@1.0.0"]}))
        self.assertFalse(self.pinned(
            {"command": "bunx", "args": ["pkg@next"]}))

    def test_uvx_pin_checked(self):
        cases = [
            (["pkg"], False),
            (["pkg>=1"], False),
            (["pkg~=1.2"], False),
            (["pkg==1.2.*"], False),
            (["pkg==1.2.3"], True),
            (["pkg==1.2"], True),
            (["pkg@1.2.3"], True),
            (["--from", "pkg", "cmd"], False),
            (["--from", "pkg==1.0.0", "cmd"], True),
            (["--with", "dep", "pkg==1.0.0"], False),
            (["--with", "dep==2.0", "pkg==1.0.0"], True),
        ]
        for args, want in cases:
            with self.subTest(args=args):
                self.assertEqual(
                    self.pinned({"command": "uvx", "args": args}), want)

    def test_docker_pin_checked(self):
        digest = "sha256:" + "a" * 64
        cases = [
            (["run", "-i", "--rm", "mcp/server"], False),
            (["run", "-i", "--rm", "mcp/server:latest"], False),
            (["run", "--rm", "mcp/server:1"], False),
            (["run", "--rm", "mcp/server:1.2"], False),
            (["run", "--rm", "mcp/server:main"], False),
            (["run", "--rm", "localhost:5000/mcp/server"], False),
            (["run", "-i", "--rm", "-e", "TOKEN=x",
              "mcp/server:1.2.3"], True),
            (["run", "--rm", "mcp/server:v1.2.3-alpine"], True),
            (["run", "--rm", "mcp/server@" + digest], True),
            (["run", "--rm", "localhost:5000/mcp/server:1.2.3"], True),
        ]
        for args, want in cases:
            with self.subTest(args=args):
                self.assertEqual(
                    self.pinned({"command": "docker", "args": args}), want)

    def test_remote_url_and_local_command(self):
        # 원격 URL 서버는 버전 고정이 안 되므로 무핀으로 기록 대상
        self.assertFalse(self.pinned(
            {"type": "http", "url": "https://example.com/mcp"}))
        self.assertFalse(self.pinned({"url": "https://example.com/sse"}))
        # 로컬 실행 명령은 내려받는 코드가 없어 핀 개념 없음 (기존 유지)
        self.assertTrue(self.pinned(
            {"command": "node", "args": ["server.js"]}))
        self.assertTrue(self.pinned(
            {"command": "python3", "args": ["-m", "my_mcp"]}))

    def test_mcp_info_warns_and_records_unpinned(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            info = rh.mcp_info_for({
                "range": {"command": "npx", "args": ["pkg@^1"]},
                "remote": {"url": "https://example.com/mcp"},
                "exact": {"command": "npx", "args": ["pkg@1.2.3"]},
            })
        self.assertEqual(sorted(info["unpinned"]), ["range", "remote"])
        self.assertIn("WARN", out.getvalue())
        self.assertIn("공급망", out.getvalue())

    def _merge(self, existing, allowlist, entries):
        with tempfile.TemporaryDirectory() as td:
            Path(td, ".mcp.json").write_text(
                json.dumps({"mcpServers": existing}), encoding="utf-8")
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                info = rh.merge_mcp(td, allowlist, False, entries)
            return info, out.getvalue()

    def test_preserved_server_pin_checked(self):
        # allowlist 밖 보존 서버도 핀 검사해 unpinned에 기록한다
        info, out = self._merge(
            {"old-uvx": {"command": "uvx", "args": ["some-mcp"]},
             "old-exact": {"command": "npx", "args": ["pkg@1.2.3"]}},
            ["context7"],
            {"context7": {"command": "npx",
                          "args": ["-y", "@upstash/context7-mcp@1.0.0"]}})
        self.assertEqual(sorted(info["preserved"]),
                         ["old-exact", "old-uvx"])
        self.assertIn("old-uvx", info["unpinned"])
        self.assertNotIn("old-exact", info["unpinned"])
        self.assertNotIn("context7", info["unpinned"])
        self.assertIn("WARN", out)

    def test_preserved_server_pin_checked_empty_allowlist(self):
        # allowlist가 비어도 보존 서버 핀 검사는 한다
        info, _out = self._merge(
            {"old-docker": {"command": "docker",
                            "args": ["run", "--rm", "mcp/server"]},
             "old-remote": {"url": "https://example.com/mcp"}},
            [], {})
        self.assertEqual(sorted(info["preserved"]),
                         ["old-docker", "old-remote"])
        self.assertEqual(sorted(info["unpinned"]),
                         ["old-docker", "old-remote"])


class ZeroTestOutputTest(unittest.TestCase):
    def test_zero_test_outputs_detected(self):
        outputs = [
            # gradle: test 태스크가 소스 없음/건너뜀으로 통과
            "> Task :compileJava\n> Task :test NO-SOURCE\n"
            "BUILD SUCCESSFUL in 1s\n",
            "> Task :app:testDebugUnitTest NO-SOURCE\nBUILD SUCCESSFUL\n",
            "> Task :test SKIPPED\nBUILD SUCCESSFUL\n",
            # go: 전 패키지 테스트 없음 / 실행할 테스트 없음
            "?   \texample.com/pkg\t[no test files]\n"
            "?   \texample.com/cmd\t[no test files]\n",
            "ok  \texample.com/pkg\t0.001s [no tests to run]\n",
            "testing: warning: no tests to run\nPASS\n",
            # python
            "Ran 0 tests in 0.000s\n\nOK\n",
            "collected 0 items\n\nno tests ran in 0.01s\n",
            # maven / cargo / jest / rspec / phpunit / dotnet
            "[INFO] Tests run: 0, Failures: 0, Errors: 0, Skipped: 0\n",
            "running 0 tests\n\ntest result: ok. 0 passed; 0 failed\n",
            "Tests:       0 total\n",
            "No tests found, exiting with code 0\n",
            "0 examples, 0 failures\n",
            "No tests executed!\n",
            "No test is available in /tmp/x.dll.\n",
        ]
        for output in outputs:
            with self.subTest(output=output.splitlines()[0]):
                self.assertTrue(rh._zero_test_output(output), output)

    def test_normal_test_outputs_not_flagged(self):
        outputs = [
            # gradle: test 태스크 실제 실행 / 일부 모듈만 NO-SOURCE
            "> Task :compileJava\n> Task :test\nBUILD SUCCESSFUL in 3s\n",
            "> Task :app:test NO-SOURCE\n> Task :lib:test\n"
            "BUILD SUCCESSFUL\n",
            # gradle: 테스트 아닌 태스크의 NO-SOURCE는 0건 증거 아님
            "> Task :compileJava NO-SOURCE\n> Task :processResources "
            "NO-SOURCE\nBUILD SUCCESSFUL\n",
            "> Task :test UP-TO-DATE\nBUILD SUCCESSFUL\n",
            # go: 일부 패키지만 테스트 없음 / 캐시 통과
            "ok  \texample.com/pkg\t0.123s\n"
            "?   \texample.com/cmd\t[no test files]\n",
            "ok  \texample.com/pkg\t(cached)\n",
            "=== RUN   TestAdd\n--- PASS: TestAdd (0.00s)\nPASS\n",
            # python
            "Ran 5 tests in 0.010s\n\nOK\n",
            "collected 5 items\n\n5 passed in 0.12s\n",
            # maven 멀티모듈: 한 모듈 0건 + 다른 모듈 실행
            "[INFO] Tests run: 0, Failures: 0, Errors: 0, Skipped: 0\n"
            "[INFO] Tests run: 3, Failures: 0, Errors: 0, Skipped: 0\n",
            # cargo: 바이너리 하나는 0건, 다른 하나는 실행
            "running 0 tests\ntest result: ok. 0 passed\n"
            "running 4 tests\ntest result: ok. 4 passed; 0 failed\n",
            "Tests:       2 failed, 5 passed, 7 total\n",
            "10 examples, 0 failures\n",
            # 일반 린트 출력·빈 출력은 0건 증거가 아니다
            "All checks passed!\n",
            "",
        ]
        for output in outputs:
            with self.subTest(output=output.splitlines()[:1]):
                self.assertFalse(rh._zero_test_output(output), output)


class VerifyZeroTestIntegrationTest(unittest.TestCase):
    def _run_verify(self, td, stack, scripts):
        import ralph_loop
        shell = ralph_loop.resolve_verify_shell()
        if not shell:
            self.skipTest("verify.sh 실행 셸 없음")
        for name, body in scripts.items():
            path = Path(td, name)
            path.write_text(body, encoding="utf-8", newline="\n")
            os.chmod(str(path), 0o755)
        body = rh.render_verify({"stack": stack}, [])
        Path(td, "verify.sh").write_text(body, encoding="utf-8",
                                         newline="\n")
        return subprocess.run([shell, "./verify.sh"], capture_output=True,
                              text=True, encoding="utf-8", cwd=td)

    def test_verify_fails_on_zero_tests(self):
        with tempfile.TemporaryDirectory() as td:
            r = self._run_verify(
                td, {"test_cmd": "./run_tests.sh"},
                {"run_tests.sh": "#!/bin/sh\n"
                                 "echo '> Task :test NO-SOURCE'\n"
                                 "echo 'BUILD SUCCESSFUL'\n"})
            self.assertNotEqual(r.returncode, 0, r.stdout + r.stderr)
            self.assertIn("테스트 0건", r.stdout + r.stderr)

    def test_verify_passes_on_real_tests(self):
        with tempfile.TemporaryDirectory() as td:
            r = self._run_verify(
                td, {"lint_cmd": "./run_lint.sh",
                     "test_cmd": "./run_tests.sh"},
                {"run_lint.sh": "#!/bin/sh\n"
                                "echo '> Task :compileJava NO-SOURCE'\n",
                 "run_tests.sh": "#!/bin/sh\n"
                                 "printf 'ok  \\texample.com/pkg\\t0.1s\\n'\n"
                                 "printf '?   \\texample.com/cmd\\t"
                                 "[no test files]\\n'\n"})
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            self.assertIn("[verify] OK", r.stdout)

    def test_verify_still_fails_on_command_failure(self):
        with tempfile.TemporaryDirectory() as td:
            r = self._run_verify(
                td, {"test_cmd": "./run_tests.sh"},
                {"run_tests.sh": "#!/bin/sh\necho boom\nexit 3\n"})
            self.assertNotEqual(r.returncode, 0, r.stdout + r.stderr)
            self.assertIn("[verify] FAIL: test", r.stdout + r.stderr)


if __name__ == "__main__":
    unittest.main()
