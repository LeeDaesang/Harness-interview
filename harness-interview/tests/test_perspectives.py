"""v0.10.0 안에서 다관점 검토 반영: 조건부 관점·기록·결정 로그.

- 디자인·감리·데이터·운영은 신호가 있을 때만 대표 질문을 돌린다.
  핵심 여섯 관점은 기존 건너뛰기+이유 기록 방식을 유지하고 강제하지 않는다.
- perspective_reviews 최소형 {perspective, status, reason, requirements}.
  reviewer 필드는 두지 않는다 (AI 역할극을 승인으로 오인 방지).
- decisions 결정 로그 {id, topic, options, decision, rationale,
  decided_by, dissent}. 충돌·되돌리기 비싼 결정만 남긴다.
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
        "id": "REQ-001", "title": "주문 조회 API", "priority": "must",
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


class ConditionalSignalTest(unittest.TestCase):
    def setUp(self):
        self.schema = load("_spec_schema")
        self.req_check = load("req_check")

    def test_conditional_signals_detected(self):
        s = seed(scope_in=["주문 조회 화면의 접근성과 오류 문구"])
        signals = self.schema.conditional_perspective_signals(s)
        self.assertIn("design", signals)

    def test_scope_out_does_not_trigger_signal(self):
        s = seed(scope_out=["통계 화면 접근성 개선 제외"])
        self.assertNotIn(
            "design", self.schema.conditional_perspective_signals(s))

    def test_signal_without_record_is_p1(self):
        s = seed(scope_in=["주문 조회 화면의 접근성과 오류 문구"])
        findings = self.req_check.check(s, "none")
        self.assertIn("perspective-review-missing", codes(findings, "P1"))

    def test_not_applicable_with_reason_satisfies(self):
        s = seed(scope_in=["주문 조회 화면의 접근성과 오류 문구"],
                 perspective_reviews=[{
                     "perspective": "design", "status": "not_applicable",
                     "reason": "기존 디자인 시스템 화면 재사용, 신규 흐름 없음",
                     "requirements": []}])
        findings = self.req_check.check(s, "none")
        self.assertNotIn("perspective-review-missing", codes(findings))

    def test_korean_perspective_alias_accepted(self):
        s = seed(scope_in=["규제 대응을 위한 감사 증적 보존"],
                 perspective_reviews=[{
                     "perspective": "감리", "status": "reviewed",
                     "requirements": ["REQ-001"]}])
        findings = self.req_check.check(s, "none")
        self.assertNotIn("perspective-review-missing", codes(findings))
        self.assertNotIn("perspective-review-format", codes(findings))

    def test_core_perspective_not_forced(self):
        # 보안 신호가 있어도 핵심 관점 기록을 강제하지 않는다 (건너뛰기 유지)
        s = seed(nonfunctional=["개인정보 암호화, 권한 매트릭스"])
        findings = self.req_check.check(s, "none")
        self.assertNotIn("perspective-review-missing", codes(findings))


class PerspectiveReviewFormatTest(unittest.TestCase):
    def setUp(self):
        self.req_check = load("req_check")

    def check(self, reviews):
        return self.req_check.check(
            seed(perspective_reviews=reviews), "none")

    def test_not_applicable_without_reason_p1(self):
        findings = self.check([{"perspective": "data",
                                "status": "not_applicable"}])
        self.assertIn("perspective-review-reason-missing",
                      codes(findings, "P1"))

    def test_not_applicable_none_only_reason_p1(self):
        findings = self.check([{"perspective": "data",
                                "status": "not_applicable",
                                "reason": "해당 없음"}])
        self.assertIn("perspective-review-reason-missing",
                      codes(findings, "P1"))

    def test_reviewer_field_rejected(self):
        findings = self.check([{"perspective": "security",
                                "status": "reviewed",
                                "reviewer": "security-owner",
                                "requirements": ["REQ-001"]}])
        self.assertIn("perspective-review-format", codes(findings, "P1"))

    def test_invalid_perspective_and_status_p1(self):
        findings = self.check([{"perspective": "marketing",
                                "status": "done"}])
        self.assertIn("perspective-review-format", codes(findings, "P1"))

    def test_duplicate_perspective_p1(self):
        findings = self.check([
            {"perspective": "design", "status": "reviewed"},
            {"perspective": "디자인", "status": "reviewed"}])
        self.assertIn("perspective-review-duplicate",
                      codes(findings, "P1"))

    def test_dangling_requirement_ref_p1(self):
        findings = self.check([{"perspective": "operations",
                                "status": "reviewed",
                                "requirements": ["REQ-999"]}])
        self.assertIn("perspective-review-requirements-dangling",
                      codes(findings, "P1"))


class DecisionLogTest(unittest.TestCase):
    def setUp(self):
        self.req_check = load("req_check")

    def check(self, decisions):
        return self.req_check.check(seed(decisions=decisions), "none")

    def valid(self, **over):
        entry = {"id": "DEC-001", "topic": "알림 발송 증적 보존 기간",
                 "options": ["1년 보존", "90일 보존 후 익명화"],
                 "decision": "90일 보존 후 익명화",
                 "rationale": "감사 요구와 개인정보 최소화를 함께 만족한다",
                 "decided_by": "product-owner",
                 "dissent": [{"perspective": "audit",
                              "note": "분쟁 대응 기간이 짧아질 수 있다"}]}
        entry.update(over)
        return entry

    def test_valid_decision_passes(self):
        findings = self.check([self.valid()])
        self.assertNotIn("decision-log-format", codes(findings))

    def test_missing_rationale_or_decider_p1(self):
        for field in ("rationale", "decided_by", "decision", "topic"):
            entry = self.valid()
            del entry[field]
            findings = self.check([entry])
            self.assertIn("decision-log-format", codes(findings, "P1"),
                          field)

    def test_duplicate_decision_id_p1(self):
        findings = self.check([self.valid(), self.valid()])
        self.assertIn("decision-log-duplicate", codes(findings, "P1"))

    def test_invalid_dissent_perspective_p1(self):
        findings = self.check([self.valid(
            dissent=[{"perspective": "marketing", "note": "반대"}])])
        self.assertIn("decision-log-format", codes(findings, "P1"))


class RenderPropagationTest(unittest.TestCase):
    def test_render_includes_reviews_and_decisions(self):
        render = load("render_specs")
        s = seed(
            perspective_reviews=[{"perspective": "design",
                                  "status": "reviewed",
                                  "requirements": ["REQ-001"]}],
            decisions=[{"id": "DEC-001", "topic": "보존 기간",
                        "options": ["1년", "90일"], "decision": "90일",
                        "rationale": "개인정보 최소화",
                        "decided_by": "product-owner",
                        "dissent": [{"perspective": "audit",
                                     "note": "분쟁 대응 기간 우려"}]}])
        text = render.render_requirements(s)
        self.assertIn("perspective_reviews", text)
        self.assertIn("DEC-001", text)
        self.assertIn("product-owner", text)

    def test_gate_validators(self):
        gate = load("_gate")
        self.assertTrue(gate.validate_perspective_reviews(
            [{"perspective": "design", "status": "reviewed",
              "reviewer": "x"}]))
        self.assertFalse(gate.validate_perspective_reviews(
            [{"perspective": "design", "status": "reviewed"}]))
        self.assertTrue(gate.validate_decisions([{"id": "DEC-001"}]))
        self.assertFalse(gate.validate_decisions(None))


class DocsTest(unittest.TestCase):
    def test_perspective_expansion_conditional(self):
        text = read("references/perspective-expansion.md")
        for word in ("디자인", "감리", "데이터", "운영",
                     "perspective_reviews", "decisions", "reviewer"):
            self.assertIn(word, text)

    def test_grill_conditional_rebuttal(self):
        text = read("references/requirement-grill.md")
        for word in ("디자인", "감리", "perspective_reviews", "결정 로그"):
            self.assertIn(word, text)

    def test_example_seed_clean_for_new_checks(self):
        req_check = load("req_check")
        from _yaml_guard import load_yaml_file
        example = load_yaml_file(
            os.path.join(ROOT, "examples", "spec-seed.example.yaml"))
        findings = req_check.check(example, "basic")
        new_codes = {c for c in codes(findings)
                     if c.startswith("perspective-review")
                     or c.startswith("decision-log")}
        self.assertEqual(new_codes, set())


if __name__ == "__main__":
    unittest.main()
