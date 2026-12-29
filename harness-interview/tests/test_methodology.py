"""v0.9.2: 개발 방법론 최소 보강 (절차 추가 없이 개념 연결만)."""
import pathlib
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent


def read(rel):
    return (ROOT / rel).read_text(encoding="utf-8")


class TestMethodologyDocs(unittest.TestCase):
    def test_methodology_minimal_notes_and_version(self):
        readme = read("README.md")
        skill = read("SKILL.md")
        create = read("references/requirement-create.md")
        grill = read("references/requirement-grill.md")

        # ATDD 명시: 수용 기준이 곧 합격 기준, 판정 주체 연결
        for text in (readme, skill, create, grill):
            self.assertIn("합격 기준(ATDD)", text)
        self.assertIn("Grill Me", readme)
        self.assertIn("req_check", readme)

        # BDD 선택 안내: Given-When-Then + 도구 선택, 강제 아님
        for text in (readme, skill, create):
            self.assertIn("Given-When-Then", text)
            self.assertIn("BDD", text)
        self.assertIn("강제하지 않", readme)

        # 방법론 관계 한 줄 (README/SKILL)
        for text in (readme, skill):
            for token in ("SDD", "TDD", "ATDD", "BDD", "DDD", "FDD"):
                self.assertIn(token, text)

        # 버전 동기화
        self.assertIn("0.12.25", readme)
        self.assertIn("버전: 0.12.25", skill)
        self.assertIn("## 0.9.2", read("CHANGELOG.md"))
        self.assertIn('SKILL_VERSION = "0.12.25"',
                      read("scripts/render_harness.py"))


if __name__ == "__main__":
    unittest.main()
