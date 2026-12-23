"""v0.10.0 클로드 코드 검증 2차 검토 수용 P1 회귀 테스트.

1. Windows bash 백슬래시 경로: 테스트가 절대 경로를 bash에 넘기지
   않고 상대 경로 + resolve_verify_shell을 쓴다 (정적 검사).
2. cp949 교차 리뷰 false pass: run() 바이트 캡처 후
   UTF-8→cp949 fallback 디코드, 빈 출력·판정 줄 없음 fail-closed.
"""
import importlib.util
import os
os.environ.setdefault("PYTHONIOENCODING", "utf-8")
import sys
import tempfile
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPTS = os.path.join(ROOT, "scripts")
sys.path.insert(0, SCRIPTS)


def load(name):
    spec = importlib.util.spec_from_file_location(
        name, os.path.join(SCRIPTS, name + ".py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


ralph = load("ralph_loop")


def child_printing(payload_bytes):
    """payload_bytes를 그대로 stdout에 쓰는 자식 명령."""
    code = ("import sys; sys.stdout.buffer.write(%r); "
            "sys.stdout.buffer.flush()" % (payload_bytes,))
    return [sys.executable, "-c", code]


class RunDecodeTest(unittest.TestCase):
    def test_run_decodes_cp949_output(self):
        payload = "교차 리뷰 판정: P0/P1 있음\n".encode("cp949")
        r = ralph.run(child_printing(payload), cwd=ROOT, timeout=60)
        self.assertEqual(r.returncode, 0)
        self.assertIn("교차 리뷰 판정: P0/P1 있음", r.stdout)

    def test_run_decodes_utf8_and_broken_bytes(self):
        payload = "정상 리뷰 없음\n".encode("utf-8") + b"\xff\xfe\n"
        r = ralph.run(child_printing(payload), cwd=ROOT, timeout=60)
        self.assertEqual(r.returncode, 0)
        self.assertIn("정상 리뷰 없음", r.stdout)

    def test_run_decodes_cp949_with_broken_tail(self):
        payload = "교차 리뷰 판정: P0/P1 있음\n".encode("cp949") + b"\xff\n"
        r = ralph.run(child_printing(payload), cwd=ROOT, timeout=60)
        self.assertEqual(r.returncode, 0)
        self.assertIn("P0/P1 있음", r.stdout)


class CrossReviewEncodingTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.proj = os.path.join(self.tmp.name, "proj")
        os.makedirs(self.proj)
        with open(os.path.join(self.proj, "harness-seed.yaml"), "w",
                  encoding="utf-8", newline="\n") as f:
            f.write("implementation:\n  cross_review: codex\n"
                    "  cross_review_confirmed: true\n")

    def tearDown(self):
        self.tmp.cleanup()

    def fake_codex(self, payload_bytes):
        path = os.path.join(self.proj, "fake_codex.py")
        with open(path, "w", encoding="utf-8", newline="\n") as f:
            f.write("import sys\nsys.stdin.read()\n"
                    "sys.stdout.buffer.write(%r)\n" % (payload_bytes,))
        return '"%s" "%s"' % (sys.executable, path)

    def review(self, payload_bytes, start_sha="abc1234"):
        cmd = self.fake_codex(payload_bytes)
        logs = []
        with mock.patch.dict(os.environ, {"HARNESS_CODEX_CMD": cmd}):
            return ralph.run_cross_review(
                self.proj, logs.append, timeout=60, start_sha=start_sha)

    def test_cp949_p0p1_verdict_detected(self):
        ok, note = self.review(
            "지적 1건\n교차 리뷰 판정: P0/P1 있음\n".encode("cp949"))
        self.assertFalse(ok)
        self.assertIn("P0/P1 지적", note)

    def test_cp949_no_p0p1_verdict_passes(self):
        ok, note = self.review(
            "문제 없음\n교차 리뷰 판정: P0/P1 없음\n".encode("cp949"))
        self.assertTrue(ok, note)
        self.assertIn("수행", note)

    def test_empty_output_fail_closed(self):
        ok, note = self.review(b"")
        self.assertFalse(ok)
        self.assertIn("출력 없음", note)

    def test_garbage_without_verdict_fail_closed_in_prompt_mode(self):
        ok, note = self.review("hello world\n".encode("utf-8"))
        self.assertFalse(ok)
        self.assertIn("판정 줄 없음", note)

    def test_utf16_output_fail_closed_in_prompt_mode(self):
        ok, note = self.review(
            "교차 리뷰 판정: P0/P1 있음\n".encode("utf-16"))
        self.assertFalse(ok)


class BashPathPatternTest(unittest.TestCase):
    def test_no_absolute_bash_path_in_tests(self):
        for name in ("test_false_assurance.py", "test_review_p1_remediation.py"):
            with open(os.path.join(ROOT, "tests", name),
                      encoding="utf-8") as f:
                src = f.read()
            self.assertNotIn('["bash", path]', src, name)
            self.assertNotIn('["bash", hook]', src, name)
            self.assertIn("resolve_verify_shell", src, name)


if __name__ == "__main__":
    unittest.main()
