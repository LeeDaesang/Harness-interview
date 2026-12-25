"""v0.10.0 안에서 UX 디자인 담당 인터뷰 반영.

- 제품 방향 형태가 화면 있는 형태(web/mobile-app/desktop)면 디자인
  관점 신호로 본다. UX 인터뷰 기록(perspective_reviews design)이
  없으면 req_check P1이다.
- 화면 없는 형태(api/batch/cli/library)는 형태만으로 신호가 되지
  않는다. 건너뛴 사유는 not_applicable 기록으로 남길 수 있다.
- 상태별 화면(빈 상태·로딩·권한 없음 등)은 BDD 판정 신호다.
"""
import importlib.util
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPTS = os.path.join(ROOT, "scripts")
sys.path.insert(0, SCRIPTS)


def load(name):
    spec = importlib.util.spec_from_file_location(
        name, os.path.join(SCRIPTS, name + ".py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def read(rel):
    with open(os.path.join(ROOT, rel), encoding="utf-8") as fh:
        return fh.read()


def dev_req(**over):
    req = {
        "id": "REQ-001", "title": "주문 목록 조회", "priority": "must",
        "requirement_kind": "development",
        "scope_out": ["배송 추적 조회 제외"],
        "exceptions": [{"id": "EXC-001", "text": "없는 주문은 404"}],
        "acceptance": [{"id": "AC-001", "format": "checklist",
                        "checklist": ["본인 주문 조회 시 200 반환"],
                        "verifies": ["EXC-001"],
                        "verification": ["TEST-001"]}],
        "tests": [{"id": "TEST-001", "path": "tests/test_order.py"}],
    }
    req.update(over)
    return req


def seed(reqs=None, **over):
    base = {"problem": "주문 문의가 많다", "users": ["고객"],
            "scope_in": ["주문 조회"], "scope_out": ["배송 추적"],
            "nonfunctional": ["REQ-001: 응답 p95 300ms 이하"],
            "requirements": reqs if reqs is not None else [dev_req()]}
    base.update(over)
    return base


def codes(findings, severity=None):
    return {f["code"] for f in findings
            if severity is None or f["severity"] == severity}


DIRECTION = {"form": "web", "architecture": "modular-monolith",
             "rationale": "단일 팀, 브라우저 접점"}
DECISION = [{"id": "DEC-001", "topic": "제품 방향 결정",
             "options": ["web", "api"], "decision": "web",
             "rationale": "브라우저 접점", "decided_by": "product-owner"}]


class UxSignalTest(unittest.TestCase):
    def setUp(self):
        self.schema = load("_spec_schema")
        self.req_check = load("req_check")

    def test_screen_forms_are_design_signal(self):
        for form in ("web", "mobile-app", "desktop", "웹", "앱"):
            s = seed(product_direction={"form": form,
                                        "architecture": "monolith"})
            signals = self.schema.conditional_perspective_signals(s)
            self.assertIn("design", signals, form)

    def test_no_screen_forms_are_not_signal(self):
        for form in ("api", "batch", "cli", "library"):
            s = seed(product_direction={"form": form,
                                        "architecture": "monolith"})
            signals = self.schema.conditional_perspective_signals(s)
            self.assertNotIn("design", signals, form)

    def test_screen_form_without_ux_record_is_p1(self):
        s = seed(product_direction=DIRECTION, decisions=DECISION)
        findings = self.req_check.check(s, "none")
        self.assertIn("perspective-review-missing", codes(findings, "P1"))
        design = [f for f in findings
                  if f["code"] == "perspective-review-missing"]
        self.assertTrue(any("UX" in f["message"] + f["recommendation"]
                            for f in design))

    def test_ux_reviewed_record_satisfies(self):
        s = seed(product_direction=DIRECTION, decisions=DECISION,
                 perspective_reviews=[{
                     "perspective": "design", "status": "reviewed",
                     "requirements": ["REQ-001"]}])
        findings = self.req_check.check(s, "none")
        self.assertNotIn("perspective-review-missing", codes(findings))

    def test_skip_with_reason_satisfies(self):
        s = seed(product_direction=DIRECTION, decisions=DECISION,
                 perspective_reviews=[{
                     "perspective": "design",
                     "status": "not_applicable",
                     "reason": "기존 디자인 시스템 화면 재사용, 신규 흐름 없음",
                     "requirements": []}])
        findings = self.req_check.check(s, "none")
        self.assertNotIn("perspective-review-missing", codes(findings))

    def test_ux_keywords_are_design_signal(self):
        for text in ("반응형 레이아웃", "로딩 상태 표시",
                     "상태별 화면 규칙", "사용자 흐름 개선"):
            s = seed(scope_in=[text])
            self.assertIn(
                "design",
                self.schema.conditional_perspective_signals(s), text)


    def test_admin_screen_keywords_are_design_signal(self):
        for text in ("관리자 화면 개편", "어드민 콘솔", "백오피스 운영 도구",
                     "admin console"):
            s = seed(scope_in=[text])
            self.assertIn(
                "design",
                self.schema.conditional_perspective_signals(s), text)


class UxFormBranchDocsTest(unittest.TestCase):
    def test_form_branch_questions_documented(self):
        text = read("references/perspective-expansion.md")
        for word in ("형태별 분기", "오프라인", "푸시", "권한 요청 시점",
                     "SEO", "브라우저", "관리자 화면", "데이터 밀도",
                     "일괄 작업", "권한별 화면"):
            self.assertIn(word, text)


class UxBddSignalTest(unittest.TestCase):
    def setUp(self):
        self.schema = load("_spec_schema")

    def test_screen_states_are_bdd_signals(self):
        for title in ("주문 목록 빈 상태 화면", "결제 로딩 상태 표시",
                      "권한 없음 화면 안내", "오류 상태 화면 복구"):
            req = dev_req(title=title)
            self.assertTrue(self.schema.bdd_signals(req), title)


class UxDocsTest(unittest.TestCase):
    def test_perspective_expansion_ux_interview(self):
        text = read("references/perspective-expansion.md")
        for word in ("UX 인터뷰", "디자인 담당", "빈 상태", "로딩",
                     "권한 없음", "접근성", "반응형", "디자인 시스템",
                     "derived_from", "rejected_suggestions"):
            self.assertIn(word, text)

    def test_spec_interview_ux_trigger(self):
        text = read("references/spec-interview.md")
        self.assertIn("UX 인터뷰", text)
        self.assertIn("화면 없는", text)

    def test_requirement_create_ux(self):
        text = read("references/requirement-create.md")
        self.assertIn("UX 인터뷰", text)

    def test_skill_and_readme_mention_ux(self):
        self.assertIn("UX 인터뷰", read("SKILL.md"))
        self.assertIn("UX 인터뷰", read("README.md"))


if __name__ == "__main__":
    unittest.main()


class UxDepthTest(unittest.TestCase):
    def setUp(self):
        self.gate = load("_gate")
        self.schema = load("_spec_schema")
        self.req_check = load("req_check")

    def test_normalize_ux_depth_aliases(self):
        n = self.gate.normalize_ux_depth
        self.assertEqual("unset", n({}))
        self.assertEqual("simple", n({"interview": {"ux_depth": "간단"}}))
        self.assertEqual("detailed", n({"interview": {"ux_depth": "상세"}}))
        self.assertEqual("not_applicable",
                         n({"interview": {"ux_depth": "해당 없음"}}))

    def test_chosen_depth_is_design_signal_without_form(self):
        for depth in ("simple", "detailed"):
            s = seed(interview={"ux_depth": depth})
            self.assertIn("design",
                          self.schema.conditional_perspective_signals(s))
            findings = self.req_check.check(s, "none")
            self.assertIn("perspective-review-missing",
                          codes(findings, "P1"), depth)

    def test_depth_record_satisfies_and_mismatch_p1(self):
        s = seed(product_direction=DIRECTION, decisions=DECISION,
                 interview={"ux_depth": "simple"},
                 perspective_reviews=[{
                     "perspective": "design", "status": "reviewed",
                     "depth": "간단", "requirements": ["REQ-001"]}])
        self.assertNotIn("perspective-review-missing",
                         codes(self.req_check.check(s, "none")))
        s["perspective_reviews"][0]["status"] = "not_applicable"
        s["perspective_reviews"][0]["reason"] = "화면이 없는 내부 도구라서"
        self.assertIn("ux-depth-mismatch",
                      codes(self.req_check.check(s, "none"), "P1"))

    def test_invalid_depth_record_p1(self):
        s = seed(product_direction=DIRECTION, decisions=DECISION,
                 perspective_reviews=[{
                     "perspective": "design", "status": "reviewed",
                     "depth": "bogus", "requirements": ["REQ-001"]}])
        self.assertIn("ux-depth-invalid",
                      codes(self.req_check.check(s, "none"), "P1"))

    def test_docs_simple_detailed(self):
        for rel in ("SKILL.md", "references/perspective-expansion.md",
                    "references/spec-interview.md",
                    "references/requirement-create.md"):
            text = read(rel)
            self.assertIn("간단 UX", text, rel)
            self.assertIn("상세 UX", text, rel)
            self.assertIn("ux_depth", text, rel)


class UxDesignSkillTest(unittest.TestCase):
    """UX 설계 스킬 참고 연결: 동봉/복사 없이 설치된 외부 스킬만 참고."""

    def setUp(self):
        self.gate = load("_gate")
        self.schema = load("_spec_schema")
        self.req_check = load("req_check")

    def test_normalize_ux_design_skill(self):
        n = self.gate.normalize_ux_design_skill
        self.assertEqual({"mode": "unset", "name": ""}, n({}))
        self.assertEqual(
            {"mode": "auto", "name": "ui-ux-pro-max"},
            n({"interview": {"ux_design_skill": "auto",
                             "ux_design_skill_name": "ui-ux-pro-max"}}))
        # auto인데 이름이 비면 스킬 없음 폴백(내장 질문) 상태다
        self.assertEqual({"mode": "auto", "name": ""},
                         n({"interview": {"ux_design_skill": "참고"}}))
        self.assertEqual({"mode": "none", "name": ""},
                         n({"interview": {"ux_design_skill": "내장"}}))
        # spec-seed 쪽 정규화도 같은 결과를 낸다
        self.assertEqual(
            n({"interview": {"ux_design_skill": "auto",
                             "ux_design_skill_name": "ui-ux-pro-max"}}),
            self.schema.normalize_ux_design_skill(
                {"interview": {"ux_design_skill": "auto",
                               "ux_design_skill_name": "ui-ux-pro-max"}}))

    def test_validate_rejects_bad_skill_choice_and_name(self):
        base = {"project": {"name": "x"}, "interview": {}}
        for interview in (
                {"ux_design_skill": "bogus"},
                {"ux_design_skill": "auto",
                 "ux_design_skill_name": "../evil"},
                {"ux_design_skill": "auto",
                 "ux_design_skill_name": "https://example.com/x"},
                {"ux_design_skill": "none",
                 "ux_design_skill_name": "ui-ux-pro-max"},
                {"ux_design_skill_name": 123}):
            errors, _ = self.gate.validate_seed_structure(
                dict(base, interview=interview))
            self.assertTrue(
                any("ux_design_skill" in e for e in errors), interview)
        errors, _ = self.gate.validate_seed_structure(dict(base, interview={
            "ux_design_skill": "auto",
            "ux_design_skill_name": "ui-ux-pro-max"}))
        self.assertFalse(any("ux_design_skill" in e for e in errors))

    def _design_seed(self, interview, record_extra=None):
        record = {"perspective": "design", "status": "reviewed",
                  "depth": "detailed", "requirements": ["REQ-001"]}
        record.update(record_extra or {})
        return seed(product_direction=DIRECTION, decisions=DECISION,
                    interview=interview, perspective_reviews=[record])

    def test_fallback_without_skill_does_not_block(self):
        # auto 선택 + 스킬 없음(이름 빈 값) = 내장 질문 폴백, 차단 없음
        s = self._design_seed({"ux_depth": "detailed",
                               "ux_design_skill": "auto"})
        findings = self.req_check.check(s, "none")
        self.assertNotIn("ux-design-skill-mismatch", codes(findings))
        self.assertNotIn("ux-design-skill-invalid", codes(findings))
        # none(내장 질문만)도 차단 없음
        s = self._design_seed({"ux_depth": "detailed",
                               "ux_design_skill": "none"})
        self.assertNotIn("ux-design-skill-mismatch",
                         codes(self.req_check.check(s, "none")))

    def test_referenced_skill_recorded_and_mismatch_p1(self):
        interview = {"ux_depth": "detailed", "ux_design_skill": "auto",
                     "ux_design_skill_name": "ui-ux-pro-max"}
        s = self._design_seed(interview, {"skill": "ui-ux-pro-max"})
        findings = self.req_check.check(s, "none")
        self.assertNotIn("perspective-review-format", codes(findings))
        self.assertNotIn("ux-design-skill-mismatch", codes(findings))
        # 기록한 스킬이 선택과 다르면 P1
        s = self._design_seed(interview, {"skill": "other-skill"})
        self.assertIn("ux-design-skill-mismatch",
                      codes(self.req_check.check(s, "none"), "P1"))
        # 내장 질문만 골랐는데 스킬 참고 기록이 있으면 P1
        s = self._design_seed(
            {"ux_depth": "detailed", "ux_design_skill": "none"},
            {"skill": "ui-ux-pro-max"})
        self.assertIn("ux-design-skill-mismatch",
                      codes(self.req_check.check(s, "none"), "P1"))
        # 잘못된 스킬 이름 형식은 P1
        s = self._design_seed(interview, {"skill": "../evil"})
        self.assertIn("ux-design-skill-invalid",
                      codes(self.req_check.check(s, "none"), "P1"))

    def test_policy_and_state_record_skill(self):
        render = load("render_harness")
        s = {"interview": {"ux_depth": "detailed",
                           "ux_design_skill": "auto",
                           "ux_design_skill_name": "ui-ux-pro-max"}}
        policy = render.build_policy(s, "sha")
        self.assertEqual("auto", policy["ux_design_skill"])
        self.assertEqual("ui-ux-pro-max", policy["ux_design_skill_name"])
        init = read("scripts/init_seed.py")
        self.assertIn("ux_design_skill", init)
        self.assertIn("ux_design_skill_name", init)

    def test_docs_design_skill_reference(self):
        for rel in ("SKILL.md", "references/perspective-expansion.md",
                    "references/spec-interview.md",
                    "references/requirement-create.md",
                    "references/harness-seed-schema.md"):
            text = read(rel)
            self.assertIn("ux_design_skill", text, rel)
            self.assertIn("UX 설계 스킬", text, rel)
        text = read("references/perspective-expansion.md")
        for word in ("동봉", "폴백", "내장 질문", "스타일", "팔레트",
                     "폰트", "파생 후보"):
            self.assertIn(word, text)


class FrontendDesignSkillTest(unittest.TestCase):
    """화면 구성 스킬 참고 연결: 구현 단계에서 설치된 외부 스킬 참고."""

    def setUp(self):
        self.gate = load("_gate")
        self.schema = load("_spec_schema")

    def test_normalize_frontend_design_skill(self):
        n = self.gate.normalize_frontend_design_skill
        self.assertEqual({"mode": "unset", "name": ""}, n({}))
        self.assertEqual(
            {"mode": "auto", "name": "frontend-design"},
            n({"interview": {
                "frontend_design_skill": "auto",
                "frontend_design_skill_name": "frontend-design"}}))
        self.assertEqual({"mode": "auto", "name": ""},
                         n({"interview": {
                             "frontend_design_skill": "참고"}}))
        self.assertEqual(
            n({"interview": {"frontend_design_skill": "auto",
                             "frontend_design_skill_name":
                                 "frontend-design"}}),
            self.schema.normalize_frontend_design_skill(
                {"interview": {"frontend_design_skill": "auto",
                               "frontend_design_skill_name":
                                   "frontend-design"}}))

    def test_validate_rejects_bad_frontend_skill(self):
        base = {"project": {"name": "x"}}
        for interview in (
                {"frontend_design_skill": "bogus"},
                {"frontend_design_skill": "auto",
                 "frontend_design_skill_name": "../evil"},
                {"frontend_design_skill": "none",
                 "frontend_design_skill_name": "frontend-design"}):
            errors, _ = self.gate.validate_seed_structure(
                dict(base, interview=interview))
            self.assertTrue(any("frontend_design_skill" in e
                                for e in errors), interview)

    def test_policy_state_and_generated_rules_design_skills(self):
        render = load("render_harness")
        s = {"autonomy": {"level": "gated"}, "interview": {
            "ux_depth": "detailed",
            "ux_design_skill": "auto",
            "ux_design_skill_name": "ui-ux-pro-max",
            "frontend_design_skill": "auto",
            "frontend_design_skill_name": "frontend-design"}}
        policy = render.build_policy(s, "sha")
        self.assertEqual("auto", policy["frontend_design_skill"])
        self.assertEqual("frontend-design",
                         policy["frontend_design_skill_name"])
        body = render.render_instruction_body(s, [])
        # 생성 하네스 규칙에 두 스킬 참고와 폴백이 명시된다
        self.assertIn("ui-ux-pro-max", body)
        self.assertIn("frontend-design", body)
        self.assertIn("폴백", body)
        # 스킬이 없어도(이름 빈 값) 규칙은 참고 시도+폴백으로 남고
        # 구현이 막히지 않는다
        s2 = {"autonomy": {"level": "gated"},
              "interview": {"ux_depth": "simple",
                            "ux_design_skill": "auto",
                            "frontend_design_skill": "auto"}}
        body2 = render.render_instruction_body(s2, [])
        self.assertIn("UX 설계 스킬", body2)
        self.assertIn("화면 구성 스킬", body2)
        self.assertIn("폴백", body2)
        init = read("scripts/init_seed.py")
        self.assertIn("frontend_design_skill", init)

    def test_docs_frontend_skill_reference(self):
        for rel in ("SKILL.md", "references/perspective-expansion.md",
                    "references/harness-seed-schema.md"):
            text = read(rel)
            self.assertIn("frontend_design_skill", text, rel)
            self.assertIn("화면 구성 스킬", text, rel)


class ProductKindTest(unittest.TestCase):
    """형태 다음 종류 선택: 단계별로 좁혀 고르고 UX 분기에 연결."""

    def setUp(self):
        self.gate = load("_gate")
        self.schema = load("_spec_schema")

    def test_normalize_product_kind(self):
        n = self.gate.normalize_product_kind
        self.assertEqual({"kind": "unset", "detail": ""}, n({}))
        for raw, kind in (("game", "game"), ("게임", "game"),
                          ("정보 관리", "data-management"),
                          ("쇼핑/결제", "commerce"),
                          ("콘텐츠/미디어", "content"),
                          ("업무 도구", "work-tool"),
                          ("커뮤니티", "community"),
                          ("교육", "education"),
                          ("직접 입력", "custom")):
            self.assertEqual(
                kind,
                n({"interview": {"product_kind": raw}})["kind"], raw)
        self.assertEqual(
            {"kind": "game", "detail": "퍼즐"},
            n({"interview": {"product_kind": "게임",
                             "product_kind_detail": "퍼즐"}}))
        self.assertEqual(
            n({"interview": {"product_kind": "game",
                             "product_kind_detail": "퍼즐"}}),
            self.schema.normalize_product_kind(
                {"interview": {"product_kind": "game",
                               "product_kind_detail": "퍼즐"}}))

    def test_validate_product_kind(self):
        base = {"project": {"name": "x"}}
        for interview in (
                {"product_kind": "bogus-kind"},
                {"product_kind": "custom"},  # 직접 입력인데 세부 없음
                {"product_kind": "game",
                 "product_kind_detail": "x" * 200}):
            errors, _ = self.gate.validate_seed_structure(
                dict(base, interview=interview))
            self.assertTrue(any("product_kind" in e for e in errors),
                            interview)
        errors, _ = self.gate.validate_seed_structure(dict(
            base, interview={"product_kind": "custom",
                             "product_kind_detail": "반려동물 돌봄 예약"}))
        self.assertFalse(any("product_kind" in e for e in errors))

    def test_policy_state_and_generated_rules(self):
        render = load("render_harness")
        s = {"autonomy": {"level": "gated"},
             "interview": {"ux_depth": "simple",
                           "product_kind": "game",
                           "product_kind_detail": "퍼즐"}}
        policy = render.build_policy(s, "sha")
        self.assertEqual("game", policy["product_kind"])
        self.assertEqual("퍼즐", policy["product_kind_detail"])
        body = render.render_instruction_body(s, [])
        self.assertIn("게임", body)
        self.assertIn("퍼즐", body)
        init = read("scripts/init_seed.py")
        self.assertIn("product_kind", init)

    def test_docs_staged_kind_selection(self):
        for rel in ("SKILL.md", "references/perspective-expansion.md",
                    "references/spec-interview.md",
                    "references/requirement-create.md",
                    "references/harness-seed-schema.md"):
            text = read(rel)
            self.assertIn("product_kind", text, rel)
            self.assertIn("종류", text, rel)
        text = read("references/perspective-expansion.md")
        for word in ("1단계", "2단계", "3단계", "게임", "정보 관리",
                     "쇼핑", "콘텐츠", "업무 도구", "직접 입력",
                     "모르겠으면", "종류별"):
            self.assertIn(word, text)

    def test_docs_choice_folding(self):
        # 디자인 스킬 참고 2종·종류 세부는 상세 UX/전문가 모드에서만
        # 묻고, 간단 UX·쉬운 모드에서는 auto/세부 생략으로 기록한다.
        for rel in ("SKILL.md", "references/perspective-expansion.md"):
            text = read(rel)
            for word in ("선택지 접기", "상세 UX이거나 전문가 모드일",
                         "간단 UX이면서 쉬운 모드이면 묻지 않고",
                         "종류 세부는 생략", "코드 거부가 아니다"):
                self.assertIn(word, text, f"{rel}: {word}")
