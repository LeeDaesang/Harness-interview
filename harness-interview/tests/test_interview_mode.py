"""v0.10.0 인터뷰 수준 모드(쉬운/전문가) 회귀 테스트."""
import os
os.environ.setdefault("PYTHONIOENCODING", "utf-8")
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPTS = os.path.join(ROOT, "scripts")
sys.path.insert(0, SCRIPTS)


def read(rel):
    with open(os.path.join(ROOT, rel), encoding="utf-8") as fh:
        return fh.read()


class InterviewModeTest(unittest.TestCase):
    def test_normalize_default_easy_and_aliases(self):
        from _gate import normalize_interview_mode
        self.assertEqual(normalize_interview_mode({}), "easy")
        self.assertEqual(normalize_interview_mode(
            {"interview": {"mode": "쉬운 모드"}}), "easy")
        self.assertEqual(normalize_interview_mode(
            {"interview": {"mode": "전문가"}}), "expert")
        self.assertEqual(normalize_interview_mode(
            {"interview": {"mode": "expert"}}), "expert")

    def test_invalid_mode_rejected(self):
        from _gate import load_seed, validate_seed_structure
        import copy
        seed = load_seed(os.path.join(
            ROOT, "examples/harness-seed.example.yaml"))
        seed = copy.deepcopy(seed)
        seed["interview"]["mode"] = "turbo"
        errors, _ = validate_seed_structure(seed)
        self.assertTrue(any("interview.mode" in e for e in errors), errors)

    def test_example_and_init_seed_record_mode(self):
        self.assertIn("mode: easy", read("examples/harness-seed.example.yaml"))
        with tempfile.TemporaryDirectory() as td:
            r = subprocess.run(
                [sys.executable, os.path.join(SCRIPTS, "init_seed.py"), td, "x"],
                capture_output=True, text=True, encoding="utf-8")
            self.assertEqual(r.returncode, 0, r.stderr)
            with open(os.path.join(td, "harness-seed.yaml"),
                      encoding="utf-8") as fh:
                self.assertIn("mode: easy", fh.read())
            with open(os.path.join(td, ".harness/interview-state.yaml"),
                      encoding="utf-8") as fh:
                self.assertIn("mode: easy", fh.read())

    def test_policy_records_mode(self):
        import render_harness
        from _gate import load_seed
        seed = load_seed(os.path.join(
            ROOT, "examples/harness-seed.example.yaml"))
        policy = render_harness.build_policy(seed, "0" * 64)
        self.assertEqual(policy["interview_mode"], "easy")

    def test_skill_documents_modes(self):
        skill = read("SKILL.md")
        for phrase in ("쉬운 모드", "전문가 모드", "interview.mode",
                       "전문가가 알아서 해", "판정 기준은 모드와 무관",
                       "전문 용어를 병기", "references/easy-mode.md",
                       "전문가 모드에서는 읽지 않아도 된다"):
            self.assertIn(phrase, skill)

    def test_references_document_modes(self):
        for rel in ("references/interview-dimensions.md",
                    "references/spec-interview.md",
                    "references/requirement-create.md",
                    "references/requirement-grill.md",
                    "references/perspective-expansion.md",
                    "references/harness-seed-schema.md"):
            text = read(rel)
            self.assertIn("쉬운 모드", text, rel)
            self.assertIn("전문가 모드", text, rel)

    def test_mode_switch_notice_documented(self):
        phrases = ("전문가 모드로 바꿔줘", "쉬운 모드로 바꿔줘",
                   "그 시점부터 질문 방식이 바뀌", "다음 세션에도 유지",
                   "단계가 바뀔 때마다 한 줄로 안내", "매 질문마다는 아니")
        for rel in ("SKILL.md",
                    "references/interview-dimensions.md",
                    "references/spec-interview.md",
                    "references/requirement-create.md",
                    "references/requirement-grill.md",
                    "references/perspective-expansion.md"):
            text = " ".join(read(rel).split())
            for phrase in phrases:
                self.assertIn(phrase, text, f"{rel}: {phrase}")
        # 패키지 안 동봉 가이드를 먼저 본다 (zip 해제본에서도 skip 방지).
        guide = os.path.join(ROOT, "harness-interview-가이드-v0.12.17.html")
        if not os.path.exists(guide):
            guide = os.path.normpath(os.path.join(
                os.path.dirname(ROOT), "..",
                "harness-interview-가이드-v0.12.17.html"))
        if not os.path.exists(guide):
            self.skipTest("가이드 파일이 패키지 밖에 없음")
        with open(guide, encoding="utf-8") as fh:
            text = " ".join(fh.read().split())
        for phrase in phrases:
            self.assertIn(phrase, text, f"guide: {phrase}")


if __name__ == "__main__":
    unittest.main()
