"""v0.10.0 추가: Codex 교차 리뷰 절차와 수정-재리뷰 2라운드 규칙.

- 스펙 확정 게이트의 구현 방식 선택에서 교차 리뷰 사용 여부를 묻는다
  (선권고: codex 있으면 사용). seed implementation.cross_review
  (codex|off) + cross_review_confirmed에 기록한다.
- 구현·verify 통과 후 codex exec -s read-only 또는
  codex review --uncommitted로 읽기 전용 리뷰만 수행한다.
  코덱스에 파일 수정 권한을 주지 않는다.
- P0/P1이면 수정 후 재검증하되 최대 2라운드, 초과하면 사람 확인.
- codex CLI가 없으면 실패 처리하지 않고 경고 후 사람 확인 단계로
  넘어가며, PR 요약에 교차 리뷰 미수행을 표시한다.
- 토큰 고지와 실세션 미검증 표기를 함께 둔다.
- spec.md/tasks.json 새 원본, worktree, doctor 실행 항목, PR 강제는
  넣지 않는다.
"""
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


def read(rel):
    with open(os.path.join(ROOT, rel), encoding="utf-8") as f:
        return f.read()


def run(script, *args, cwd=None):
    return subprocess.run(
        [sys.executable, os.path.join(SCRIPTS, script), *args],
        capture_output=True, text=True, encoding="utf-8", cwd=cwd)


def seed_text(extra):
    text = read("examples/harness-seed.example.yaml")
    text = text.replace("  mode_confirmed: false",
                        "  mode_confirmed: true", 1)
    # 예제의 cross_review 줄을 제거하고 케이스별 extra로 대체
    lines = [ln for ln in text.splitlines()
             if "cross_review" not in ln]
    out = []
    for ln in lines:
        out.append(ln)
        if ln.startswith("  ralph_report_interval:"):
            out.extend(extra.rstrip("\n").splitlines())
    return "\n".join(out) + "\n"


class TestNormalizeCrossReview(unittest.TestCase):
    def test_default_codex_unconfirmed(self):
        from _gate import cross_review_confirmed, normalize_implementation
        impl = normalize_implementation({})
        self.assertEqual(impl["cross_review"], "codex")
        self.assertFalse(impl["cross_review_confirmed"])
        self.assertFalse(cross_review_confirmed({}))

    def test_explicit_value_without_flag_is_confirmed(self):
        from _gate import cross_review_confirmed, normalize_implementation
        seed = {"implementation": {"cross_review": "off"}}
        self.assertTrue(cross_review_confirmed(seed))
        self.assertEqual(normalize_implementation(seed)["cross_review"],
                         "off")

    def test_flag_false_is_unconfirmed(self):
        from _gate import cross_review_confirmed
        self.assertFalse(cross_review_confirmed(
            {"implementation": {"cross_review": "codex",
                                "cross_review_confirmed": False}}))
        self.assertTrue(cross_review_confirmed(
            {"implementation": {"cross_review": "codex",
                                "cross_review_confirmed": True}}))

    def test_invalid_value_defensive_default(self):
        from _gate import normalize_implementation
        impl = normalize_implementation(
            {"implementation": {"cross_review": "auto"}})
        self.assertEqual(impl["cross_review"], "codex")


class TestSeedValidation(unittest.TestCase):
    def _errors(self, impl):
        from _gate import validate_seed_structure
        seed = {"project": {"name": "x"},
                "topology": {"kind": "single"},
                "autonomy": {"level": "ask"},
                "implementation": impl}
        errors, _ = validate_seed_structure(seed)
        return [e for e in errors if "cross_review" in e]

    def test_valid_values(self):
        self.assertEqual(self._errors({"cross_review": "codex"}), [])
        self.assertEqual(self._errors(
            {"cross_review": "off", "cross_review_confirmed": True}), [])

    def test_invalid_value_rejected(self):
        self.assertTrue(self._errors({"cross_review": "auto"}))
        self.assertTrue(self._errors({"cross_review_confirmed": "yes"}))


class TestRenderCrossReview(unittest.TestCase):
    def _render(self, extra):
        tmp = tempfile.mkdtemp()
        seed = os.path.join(tmp, "harness-seed.yaml")
        with open(seed, "w", encoding="utf-8") as f:
            f.write(seed_text(extra))
        out = os.path.join(tmp, "proj")
        os.makedirs(out)
        r = run("render_harness.py", seed, "--project-dir", out)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        docs = {}
        for rel in ("CLAUDE.md", "AGENTS.md",
                    os.path.join(".claude", "agents", "reviewer.md"),
                    os.path.join(".harness", "policy.json")):
            path = os.path.join(out, rel)
            if os.path.exists(path):
                with open(path, encoding="utf-8") as f:
                    docs[rel] = f.read()
        return docs

    def test_unconfirmed_asks_at_gate_with_recommendation(self):
        docs = self._render(
            "  cross_review: codex\n  cross_review_confirmed: false\n")
        for rel in ("CLAUDE.md", "AGENTS.md"):
            self.assertIn("교차 리뷰", docs[rel], rel)
            self.assertIn("선권고", docs[rel], rel)
            self.assertIn("cross_review_confirmed", docs[rel], rel)

    def test_confirmed_codex_procedure(self):
        docs = self._render(
            "  cross_review: codex\n  cross_review_confirmed: true\n")
        text = docs["CLAUDE.md"]
        for needle in ("codex exec -s read-only",
                       "codex review --uncommitted",
                       "파일:줄", "실패 시나리오", "재현 테스트",
                       "최대 2라운드", "사람 확인",
                       "교차 리뷰 미수행", "AGENTS.md", "REVIEW.md",
                       "spec-seed", "토큰", "미검증"):
            self.assertIn(needle, text, needle)
        self.assertIn("수정 권한", text)
        reviewer = docs[os.path.join(".claude", "agents", "reviewer.md")]
        self.assertIn("교차 리뷰", reviewer)
        self.assertIn("codex exec -s read-only", reviewer)
        policy = json.loads(docs[os.path.join(".harness", "policy.json")])
        self.assertEqual(policy["implementation"]["cross_review"], "codex")
        self.assertTrue(policy["implementation"]["cross_review_confirmed"])

    def test_confirmed_off_no_procedure(self):
        docs = self._render(
            "  cross_review: off\n  cross_review_confirmed: true\n")
        self.assertIn("교차 리뷰", docs["CLAUDE.md"])
        self.assertNotIn("codex exec -s read-only", docs["CLAUDE.md"])

    def test_no_new_canonical_files(self):
        docs = self._render(
            "  cross_review: codex\n  cross_review_confirmed: true\n")
        self.assertNotIn("spec.md", docs["CLAUDE.md"])
        self.assertNotIn("tasks.json", docs["CLAUDE.md"])
        self.assertNotIn("worktree", docs["CLAUDE.md"])


class TestDocsAndRalph(unittest.TestCase):
    def test_skill_and_references(self):
        for rel in ("SKILL.md", "references/generation-rules.md",
                    "references/harness-seed-schema.md",
                    "references/requirement-create.md"):
            text = read(rel)
            self.assertIn("cross_review", text, rel)
            self.assertIn("2라운드", text, rel)

    def test_init_seed_and_example(self):
        self.assertIn("cross_review: codex", read("scripts/init_seed.py"))
        self.assertIn("cross_review_confirmed: false",
                      read("scripts/init_seed.py"))
        self.assertIn("cross_review",
                      read("examples/harness-seed.example.yaml"))

    def test_ralph_flow_mentions_cross_review(self):
        text = read("scripts/ralph_loop.py")
        self.assertIn("교차 리뷰", text)
        self.assertIn("2라운드", text)

    def test_changelog_entry(self):
        text = read("CHANGELOG.md")
        self.assertIn("교차 리뷰", text)


if __name__ == "__main__":
    unittest.main()
