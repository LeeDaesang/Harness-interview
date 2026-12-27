# -*- coding: utf-8 -*-
"""다이어트 2차 안전 묶음: SKILL 포인터 축소, OpenCode 실험적 표기,
YAML 파서 두 사본 동일성. 동작·기본값·선택지는 바꾸지 않는다."""
import ast
import hashlib
import os
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def read(*parts):
    with open(os.path.join(ROOT, *parts), encoding="utf-8") as f:
        return f.read()


def section(text, start, end):
    i = text.index(start)
    j = text.index(end, i)
    return text[i:j]


class SkillPointerDietTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.skill = read("SKILL.md")

    def test_phase4_shrunk_to_entry_pointer(self):
        sec = section(self.skill, "## Phase 4", "## Phase 5")
        self.assertLessEqual(len(sec.splitlines()), 40)
        # 단계 진입 조건으로 명시 (참고가 아님)
        self.assertIn("Phase 4 진입 시", sec)
        self.assertIn("references/generation-rules.md", sec)
        self.assertIn("읽고 진행", sec)
        # 실행 명령·게이트는 SKILL에 남는다
        self.assertIn("render_harness.py", sec)
        self.assertIn("--dry-run", sec)
        self.assertIn("--reject", sec)
        # 생성 파일 상세 목록은 SKILL에서 빠진다
        self.assertNotIn("대시보드는 개요/요구사항", sec)
        self.assertNotIn(".claude/rules/ — 경로 스코프 규칙", sec)

    def test_requirement_increment_shrunk_to_entry_pointer(self):
        sec = section(self.skill, "## 요구사항 증분 작업", "## Phase 1")
        self.assertLessEqual(len(sec.splitlines()), 35)
        self.assertIn("진입 시", sec)
        self.assertIn("references/requirement-create.md", sec)
        self.assertIn("references/requirement-grill.md", sec)
        self.assertIn("읽고 진행", sec)

    def test_non_separable_sections_stay(self):
        for marker in ("## 절대 규칙", "## Phase 1", "## 한계"):
            self.assertIn(marker, self.skill)
        phase1 = section(self.skill, "## Phase 1", "## Phase 2")
        self.assertGreater(len(phase1.splitlines()), 150)

    def test_moved_details_live_in_references(self):
        gen = read("references", "generation-rules.md")
        # SKILL에서 뺀 상세는 references가 원본으로 보유한다
        self.assertIn("--accept-preserved", gen)
        self.assertIn("개요/요구사항/데이터베이스/검증", gen)
        create = read("references", "requirement-create.md")
        self.assertIn("RFP 요구사항은 구현 대상이 아니다", create)


class OpenCodeExperimentalLabelTest(unittest.TestCase):
    def test_label_and_removal_condition_in_skill_and_readme(self):
        for name in ("SKILL.md", "README.md"):
            text = read(name)
            self.assertIn("실험적", text, name)
            self.assertIn("실세션 미검증", text, name)
            # 라벨 제거 조건: 실세션에서 .env/.env.local 차단 +
            # session.created 서버 자동 실행 확인
            self.assertIn("라벨 제거 조건", text, name)
            self.assertIn(".env.local", text, name)
            self.assertIn("session.created", text, name)


class YamlParserCopyIdentityTest(unittest.TestCase):
    """pm_report/sync_issues 템플릿은 단일 파일 자립 실행이라 YAML
    파서 사본이 둘 있다. 통합하지 않는 대신 상한·파서 구간이
    어긋나지 않게 동일성을 검사한다."""

    FILES = ("scripts/pm_report_template.py",
             "scripts/sync_issues_template.py")
    FUNCS = ("_yaml_limit_error", "_yaml_check_text", "_yaml_check_value",
             "_yaml_reject_anchors_for_mini", "_mini_strip_comment",
             "_mini_split_top", "_mini_scalar", "_mini_split_key",
             "_mini_yaml_load", "_yaml_load_text")
    CONSTS = ("MAX_YAML_BYTES", "MAX_YAML_DEPTH", "MAX_YAML_ITEMS",
              "MAX_YAML_STRING", "MAX_YAML_EXPANDED_BYTES",
              "MAX_YAML_INDENT")

    def _extract(self, path):
        src = read(*path.split("/"))
        tree = ast.parse(src)
        out = {}
        for node in tree.body:
            if isinstance(node, (ast.FunctionDef, ast.ClassDef)):
                if node.name in self.FUNCS or node.name == "_YamlLimitError":
                    seg = ast.get_source_segment(src, node)
                    out[node.name] = hashlib.sha256(
                        seg.encode("utf-8")).hexdigest()
            elif isinstance(node, ast.Assign):
                for t in node.targets:
                    if isinstance(t, ast.Name) and t.id in self.CONSTS:
                        out[t.id] = ast.dump(node.value)
        return out

    def test_yaml_copies_identical(self):
        a = self._extract(self.FILES[0])
        b = self._extract(self.FILES[1])
        for name in self.FUNCS + self.CONSTS + ("_YamlLimitError",):
            self.assertIn(name, a, name)
            self.assertIn(name, b, name)
            self.assertEqual(a[name], b[name],
                             "%s 사본이 어긋났다" % name)


if __name__ == "__main__":
    unittest.main()
