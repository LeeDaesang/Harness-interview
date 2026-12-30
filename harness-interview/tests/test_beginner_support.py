"""v0.10.0 초보자 검토 선권고(전제 명시·판단 보조 층) 회귀 테스트."""
import os
os.environ.setdefault("PYTHONIOENCODING", "utf-8")
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def read(rel):
    with open(os.path.join(ROOT, rel), encoding="utf-8") as fh:
        return " ".join(fh.read().split())


def read_outside(name):
    # 패키지 안(가이드 동봉)을 먼저 보고, 없으면 바깥 산출물을 본다.
    path = os.path.join(ROOT, name)
    if not os.path.exists(path):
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

    def test_easy_mode_judgment_aid(self):
        # 판단 보조 상세는 references/easy-mode.md에 있고, SKILL.md는
        # 쉬운 모드/초보자 프리셋일 때 읽으라고 연결한다.
        skill = read("SKILL.md")
        self.assertIn("references/easy-mode.md", skill)
        self.assertIn("전문가 모드에서는 읽지 않아도 된다", skill)
        skill = read("references/easy-mode.md")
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
        guide = read_outside("harness-interview-가이드-v0.12.29.html")
        if guide is None:
            self.skipTest("가이드 파일이 패키지 밖에 없음")
        for phrase in ("누가 쓸 수 있나", "git·터미널 명령 복붙",
                       "개발을 전혀 모르면",
                       "diff 대신 쉬운 말 요약",
                       "방금 만든 것 취소해줘",
                       "토큰 비용 감각"):
            self.assertIn(phrase, guide)



if __name__ == "__main__":
    unittest.main()
