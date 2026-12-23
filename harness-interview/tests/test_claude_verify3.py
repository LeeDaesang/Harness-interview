"""v0.10.0 클로드 코드 검증 3차 검토 수용 항목 회귀 테스트.

1. Windows doctor broken shim 끝단 테스트: .cmd 목 병행 생성 +
   재발 방지 정적 검사 범위 확대(확장자 없는 목 전반).
2. 비git fallback 교차 리뷰: 비정상 출력(NUL·UTF-16·대체 문자 과다)
   fail-closed, 정상 codex review 출력 통과 유지, fallback 비고 구분.
"""
import os
os.environ.setdefault("PYTHONIOENCODING", "utf-8")
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPTS = os.path.join(ROOT, "scripts")
sys.path.insert(0, SCRIPTS)


def read(rel):
    with open(os.path.join(ROOT, rel), encoding="utf-8") as f:
        return f.read()


class WindowsShimMockTest(unittest.TestCase):
    def test_hook_probe_creates_cmd_mocks_alongside(self):
        # Windows PATHEXT는 확장자 없는 목을 찾지 못한다. python3/bash
        # 목은 .cmd 병행 생성이 있어야 끝단 테스트가 Windows에서 돈다.
        src = read(os.path.join("tests", "test_hook_probe.py"))
        self.assertIn('name + ".cmd"', src)
        self.assertIn("exit /b 1", src)

    def test_extensionless_mock_guard_covers_all_commands(self):
        # 재발 방지 정적 검사가 codex만이 아니라 python3/bash/gh 등
        # 확장자 없는 PATH 목 전반을 봐야 한다.
        src = read(os.path.join("tests", "test_claude_verify.py"))
        for name in ("codex", "python3", "bash", "gh"):
            self.assertIn('"%s"' % name, src)


class FallbackCrossReviewTest(unittest.TestCase):
    def setUp(self):
        import ralph_loop
        self.ralph = ralph_loop
        self.tmp = tempfile.TemporaryDirectory()
        self.proj = self.tmp.name
        with open(os.path.join(self.proj, "harness-seed.yaml"), "w",
                  encoding="utf-8", newline="\n") as f:
            f.write("implementation:\n  cross_review: codex\n"
                    "  cross_review_confirmed: true\n")
        self.old = os.environ.get("HARNESS_CODEX_CMD")

    def tearDown(self):
        if self.old is None:
            os.environ.pop("HARNESS_CODEX_CMD", None)
        else:
            os.environ["HARNESS_CODEX_CMD"] = self.old
        self.tmp.cleanup()

    def run_review(self, body, start_sha=None):
        path = os.path.join(self.proj, "fake_codex.py")
        with open(path, "w", encoding="utf-8", newline="\n") as f:
            f.write(body)
        os.environ["HARNESS_CODEX_CMD"] = f"{sys.executable} {path}"
        logs = []
        ok, note = self.ralph.run_cross_review(
            self.proj, logs.append, timeout=30, start_sha=start_sha)
        return ok, note, "\n".join(logs)

    def test_fallback_utf16_findings_blocked(self):
        ok, note, _log = self.run_review(
            "import sys\n"
            "sys.stdout.buffer.write("
            "'교차 리뷰 판정: P0/P1 있음\\n'.encode('utf-16'))\n")
        self.assertFalse(ok, note)
        self.assertIn("미수행", note)

    def test_fallback_utf16_no_findings_also_blocked(self):
        # 인코딩이 깨진 출력은 지적 유무를 알 수 없어 통과시키지 않는다.
        ok, note, _log = self.run_review(
            "import sys\n"
            "sys.stdout.buffer.write("
            "'교차 리뷰 판정: P0/P1 없음\\n'.encode('utf-16'))\n")
        self.assertFalse(ok, note)
        self.assertIn("미수행", note)

    def test_fallback_nul_and_replacement_chars_blocked(self):
        ok, note, _log = self.run_review(
            "import sys\n"
            "sys.stdout.buffer.write(b'review\\x00done\\n')\n")
        self.assertFalse(ok, note)
        ok, note, _log = self.run_review(
            "import sys\n"
            "sys.stdout.buffer.write(('\\ufffd' * 30).encode('utf-8'))\n")
        self.assertFalse(ok, note)

    def test_fallback_normal_review_passes_with_fallback_note(self):
        ok, note, _log = self.run_review(
            "print('검토 완료. 치명적 결함은 보이지 않습니다.')\n"
            "print('테스트 커버리지도 충분합니다.')\n")
        self.assertTrue(ok, note)
        self.assertIn("fallback", note)
        self.assertIn("토큰", note)

    def test_fallback_garbage_note_distinguishes_guarantee(self):
        # 쓰레기 출력은 정상 리뷰 문장과 신호로 구분할 수 없다.
        # 통과하더라도 비고가 보장 수준(fallback·토큰 검사만)을 말해야 한다.
        ok, note, _log = self.run_review("print('garbage no verdict')\n")
        self.assertTrue(ok, note)
        self.assertIn("fallback", note)

    def test_fallback_p1_token_still_blocked(self):
        ok, note, _log = self.run_review(
            "print('P1: auth bypass in login handler')\n")
        self.assertFalse(ok, note)
        self.assertIn("지적", note)

    def test_fallback_ansi_colored_output_passes(self):
        ok, note, _log = self.run_review(
            "import sys\n"
            "sys.stdout.buffer.write("
            "b'\\x1b[32mreview ok\\x1b[0m no issues found\\n')\n")
        self.assertTrue(ok, note)

    def test_prompt_mode_verdict_still_normal_note(self):
        ok, note, _log = self.run_review(
            "print('검토 완료')\nprint('교차 리뷰 판정: P0/P1 없음')\n",
            start_sha="abc1234deadbeef")
        self.assertTrue(ok, note)
        self.assertNotIn("fallback", note)


if __name__ == "__main__":
    unittest.main()
