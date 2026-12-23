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
