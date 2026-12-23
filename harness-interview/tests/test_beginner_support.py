"""v0.10.0 초보자 검토 선권고(전제 명시·판단 보조 층) 회귀 테스트."""
import os
os.environ.setdefault("PYTHONIOENCODING", "utf-8")
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def read(rel):
    with open(os.path.join(ROOT, rel), encoding="utf-8") as fh:
        return " ".join(fh.read().split())


def read_outside(name):
    path = os.path.normpath(os.path.join(ROOT, "..", "..", name))
    if not os.path.exists(path):
        return None
    with open(path, encoding="utf-8") as fh:
        return " ".join(fh.read().split())


class BeginnerSupportTest(unittest.TestCase):
    def test_readme_states_prerequisite_level(self):
        readme = read("README.md")
        for phrase in ("누가 쓸 수 있나", "git·터미널 명령 복붙",
                       "Claude Code/Codex 기본 사용",
                       "개발을 전혀 모르면",
                       "쉬운 모드는 질문의 말만 쉽게"):
            self.assertIn(phrase, readme)

    def test_skill_easy_mode_judgment_aid(self):
        skill = read("SKILL.md")
        for phrase in ("쉬운 모드 판단 보조",
                       "diff 대신 쉬운 말 요약",
                       "무엇이 바뀌고 무엇이 안 바뀌는지",
                       "방금 만든 것 취소해줘",
                       "경고의 쉬운 말 번역",
                       "그대로 두면 어떻게 되는지",
                       "고치려면 뭐라고 말하면 되는지",
                       "토큰 비용 감각",
                       "일반 구현을 기준 1",
                       "정확한 금액은 단정하지 않는다",
                       "훅 신뢰·권한 승인은 대행하지 않는다",
                       "판정 기준은 모드와 무관하게 동일"):
            self.assertIn(phrase, skill)

    def test_guide_states_prerequisite_and_aid(self):
        guide = read_outside("harness-interview-가이드-v0.11.0.html")
        if guide is None:
            self.skipTest("가이드 파일이 패키지 밖에 없음")
        for phrase in ("누가 쓸 수 있나", "git·터미널 명령 복붙",
                       "개발을 전혀 모르면",
                       "diff 대신 쉬운 말 요약",
                       "방금 만든 것 취소해줘",
                       "토큰 비용 감각"):
            self.assertIn(phrase, guide)

    def test_changelog_records_beginner_support(self):
        changelog = read("CHANGELOG.md")
        self.assertIn("초보자 검토 선권고", changelog)


if __name__ == "__main__":
    unittest.main()
