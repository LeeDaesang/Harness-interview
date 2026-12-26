"""전수감사 P1-3: 약한 기획 키워드 채우기 차단.

clarity 자기 채점 1.0 + rationale 채우기, purpose 한 글자, 무의미한
수치 지표(성공률 1% 이상), BDD·관점 not_applicable 채우기 문구,
requirement_kind 누락으로 기획 검사가 빠지는 우회를 req_check가
막는지 확인한다. 정상 스펙(예제 seed·데모 seed 형태)은 허용 케이스
쌍으로 함께 확인한다.
"""
import copy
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


def codes(findings, severity=None):
    return {f["code"] for f in findings
            if severity is None or f["severity"] == severity}


NEW_CODES = {
    "requirement-kind-missing", "planning-purpose-weak",
    "bdd-rationale-weak", "bdd-not-applicable-reason-weak",
    "perspective-review-reason-weak", "decision-rationale-weak",
    "planning-success-metrics-trivial",
    "clarity-self-score-unsubstantiated",
}

# 데모 seed(02-brownfield) 형태의 정상 기획+개발 쌍.
PLANNING = {
    "id": "REQ-000", "title": "주문 상태 안내 정책", "priority": "must",
    "requirement_kind": "planning",
    "purpose": "주문 상태 문의로 인한 운영 비용을 줄인다",
    "success_metrics": [{
        "id": "MET-101", "text": "주문 상태 문의율 월 10% 이하",
        "baseline": "현재 월 18%",
        "measure": {"owner": "기획", "when": "출시 후 4주",
                    "source": "문의 로그 집계"}}],
    "scope_out": ["배송 실시간 추적은 제외"],
    "journey": "주문 완료 → 상태 변경 알림 → 실패 시 재시도 → 취소 시 중단",
    "policy_rules": [{"id": "POL-101",
                      "text": "본인 주문만 조회, 운영자는 전체 조회"}],
    "approver": "운영팀장",
    "acceptance": [{"id": "AC-101", "format": "checklist",
                    "checklist": ["주문 상태 문의율 월 10% 이하"],
                    "verifies": ["MET-101"], "verification": ["TEST-101"]}],
    "tests": [{"id": "TEST-101", "path": "tests/test_orders.py"}],
}
DEV = {
    "id": "REQ-001", "title": "주문 생성 API", "priority": "must",
    "requirement_kind": "development",
    "scope_out": ["쿠폰 적용 제외"],
    "exceptions": [{"id": "EXC-001", "text": "재고 부족 시 409"}],
    "source_requirements": ["REQ-000"],
    "success_goal": "중복 없는 주문 생성을 보장한다",
    "success_criteria": [{"id": "SC-001", "text": "중복 주문 0건",
                          "verification": ["TEST-001"],
                          "origin": "user"}],
    "bdd": {"decision": "not_applicable",
            "rationale": "단일 규칙이라 체크리스트 AC로 충분하다"},
    "acceptance": [{"id": "AC-001", "format": "checklist",
                    "checklist": ["유효한 요청 시 201과 주문 ID 반환"],
                    "verifies": ["EXC-001"], "verification": ["TEST-001"]}],
    "tests": [{"id": "TEST-001", "path": "tests/test_order_create.py"}],
}


def seed(reqs=None, **over):
    base = {
        "problem": "주문 처리가 수작업이라 누락과 지연이 잦다",
        "users": ["고객: 주문 생성/조회", "운영자: 주문 상태 관리"],
        "scope_in": ["주문 생성/조회/취소", "결제 연동"],
        "scope_out": ["배송 추적 (2차)"],
        "success_metrics": [
            {"id": "MET-001", "text": "주문 누락률 월 0.1% 이하",
             "baseline": "현재 월 1.2%"},
            {"id": "MET-002", "text": "주문 생성 성공률 99.9% 이상",
             "baseline": "현재 99.5%"}],
        "nonfunctional": ["개인정보 암호화 저장, 응답 p95 300ms 이하, "
                          "백업 일 1회, 계약 버전 관리"],
        "requirements": copy.deepcopy(reqs if reqs is not None
                                      else [PLANNING, DEV]),
        "open_questions": [],
    }
    base.update(over)
    return base


class WeakPlanningGateTest(unittest.TestCase):
    def setUp(self):
        self.req_check = load("req_check")

    def check(self, s):
        return self.req_check.check(s, "none")

    def planning_with(self, **over):
        req = copy.deepcopy(PLANNING)
        req.update(over)
        return seed([req, DEV])

    def test_normal_planning_dev_pair_has_no_new_findings(self):
        findings = self.check(seed())
        self.assertEqual(codes(findings) & NEW_CODES, set(), findings)
        self.assertEqual(codes(findings, "P1"), set(), findings)

    def test_example_seed_has_no_new_findings(self):
        path = os.path.join(ROOT, "examples", "spec-seed.example.yaml")
        example = self.req_check._load_yaml(path)
        findings = self.req_check.check(example, "basic")
        self.assertEqual(codes(findings) & NEW_CODES, set(), findings)

    # --- requirement_kind 누락 -------------------------------------
    def test_kind_missing_with_planning_signal_is_p1_and_checked(self):
        req = copy.deepcopy(PLANNING)
        del req["requirement_kind"]
        req["purpose"] = "x"  # 기획 검사가 적용돼야 함께 걸린다
        findings = self.check(seed([req, DEV]))
        self.assertIn("requirement-kind-missing", codes(findings, "P1"))
        self.assertIn("planning-purpose-weak", codes(findings, "P1"))

    def test_kind_missing_dev_without_planning_signal_ok(self):
        req = copy.deepcopy(DEV)
        del req["requirement_kind"]
        del req["source_requirements"]
        findings = self.check(seed([req]))
        self.assertNotIn("requirement-kind-missing", codes(findings))

    def test_explicit_development_kind_resolves_signal(self):
        req = copy.deepcopy(DEV)
        req["purpose"] = "주문 생성 흐름의 실패를 줄인다"
        findings = self.check(seed([PLANNING, req]))
        self.assertNotIn("requirement-kind-missing", codes(findings))

    # --- purpose 실질 길이·채우기 -----------------------------------
    def test_purpose_one_char_and_filler_are_p1(self):
        for purpose in ("x", "가나다라마바사아자차", "목적목적목적목적",
                        "해당 없음 해당 없음", "추후 작성 예정입니다"):
            findings = self.check(self.planning_with(purpose=purpose))
            self.assertIn("planning-purpose-weak", codes(findings, "P1"),
                          purpose)

    def test_purpose_short_but_meaningful_not_p1(self):
        findings = self.check(self.planning_with(purpose="문의 비용 절감"))
        self.assertNotIn("planning-purpose-weak", codes(findings, "P1"))

    # --- rationale 채우기 -------------------------------------------
    def test_bdd_rationale_filler_is_p1(self):
        dev = copy.deepcopy(DEV)
        dev["bdd"] = {"decision": "not_applicable",
                      "rationale": "aaaaaaaaaaaa"}
        findings = self.check(seed([PLANNING, dev]))
        self.assertIn("bdd-rationale-weak", codes(findings, "P1"))

    def test_bdd_rationale_short_but_meaningful_not_p1(self):
        dev = copy.deepcopy(DEV)
        dev["bdd"] = {"decision": "recommended",
                      "rationale": "흐름이 단순하다"}
        findings = self.check(seed([PLANNING, dev]))
        self.assertNotIn("bdd-rationale-weak", codes(findings, "P1"))

    def test_decision_rationale_filler_is_p1(self):
        s = seed(decisions=[{
            "id": "DEC-001", "topic": "제품 방향: 형태와 구조",
            "options": ["웹", "앱"], "decision": "웹",
            "rationale": "1234567890", "decided_by": "product-owner"}])
        self.assertIn("decision-rationale-weak",
                      codes(self.check(s), "P1"))

    def test_priority_and_direction_rationale_filler_flagged(self):
        req = copy.deepcopy(PLANNING)
        req["priority_rationale"] = "asdfasdfasdf"
        findings = self.check(seed([req, DEV]))
        self.assertIn("priority-rationale-weak", codes(findings, "P1"))
        s = seed(product_direction={
            "form": "web", "architecture": "modular-monolith",
            "rationale": "가나다라마바사아자차"})
        self.assertIn("product-direction-rationale-weak",
                      codes(self.check(s), "P2"))

    # --- clarity 자기 채점 ------------------------------------------
    def test_perfect_clarity_with_filler_rationale_is_p1(self):
        s = seed(
            interview={"ambiguity": 0.0, "clarity": {
                "problem": 1.0, "users": 1.0, "scope": 1.0,
                "functional": 1.0, "nonfunctional": 1.0,
                "architecture": 1.0, "infrastructure": 1.0,
                "acceptance": 1.0}},
            decisions=[{"id": "DEC-001", "topic": "제품 방향",
                        "options": ["웹"], "decision": "웹",
                        "rationale": "가나다라마바사아자차",
                        "decided_by": "product-owner"}])
        self.assertIn("clarity-self-score-unsubstantiated",
                      codes(self.check(s), "P1"))

    def test_perfect_clarity_with_substantive_rationale_ok(self):
        s = seed(
            interview={"ambiguity": 0.0, "clarity": {
                "problem": 1.0, "users": 1.0, "scope": 1.0,
                "functional": 1.0, "nonfunctional": 1.0,
                "architecture": 1.0, "infrastructure": 1.0,
                "acceptance": 1.0}},
            decisions=[{"id": "DEC-001", "topic": "제품 방향",
                        "options": ["웹", "앱"], "decision": "웹",
                        "rationale": "단일 팀이라 MSA 운영 비용이 과하고 "
                                     "기존 회원 시스템을 재사용한다",
                        "decided_by": "product-owner"}])
        self.assertNotIn("clarity-self-score-unsubstantiated",
                         codes(self.check(s)))

    def test_high_but_not_perfect_clarity_not_flagged(self):
        s = seed(interview={"ambiguity": 0.1, "clarity": {
            "problem": 0.9, "users": 0.85, "scope": 0.9,
            "functional": 0.85, "nonfunctional": 0.8,
            "architecture": 0.8, "infrastructure": 0.8,
            "acceptance": 0.85}})
        self.assertNotIn("clarity-self-score-unsubstantiated",
                         codes(self.check(s)))

    # --- 무의미한 수치 지표 -----------------------------------------
    def test_trivial_success_rate_is_p1(self):
        findings = self.check(self.planning_with(
            success_metrics=["성공률 1% 이상"]))
        self.assertIn("planning-success-metrics-trivial",
                      codes(findings, "P1"))

    def test_trivial_metric_wording_variants_are_p1(self):
        for metric in ("성공률 최소 1%", "1% 이상의 성공률",
                       "성공률 1퍼센트 이상", "오류율 최대 99%"):
            findings = self.check(self.planning_with(
                success_metrics=[metric]))
            self.assertIn("planning-success-metrics-trivial",
                          codes(findings, "P1"), metric)

    def test_trivial_error_rate_and_top_level_metric_are_p1(self):
        findings = self.check(self.planning_with(
            success_metrics=["오류율 99% 이하"]))
        self.assertIn("planning-success-metrics-trivial",
                      codes(findings, "P1"))
        s = seed(success_metrics=["성공률 1% 이상"])
        self.assertIn("planning-success-metrics-trivial",
                      codes(self.check(s), "P1"))

    def test_meaningful_metrics_ok(self):
        for metric in ("주문 생성 성공률 99.9% 이상",
                       "주문 상태 문의율 월 10% 이하",
                       "가입 전환율 3% 이상",
                       "처리 건수 100건 이상"):
            findings = self.check(self.planning_with(
                success_metrics=[metric]))
            self.assertNotIn("planning-success-metrics-trivial",
                             codes(findings, "P1"), metric)

    def test_metric_far_worse_than_baseline_is_p1(self):
        findings = self.check(self.planning_with(success_metrics=[{
            "id": "MET-101", "text": "주문 생성 성공률 50% 이상",
            "baseline": "현재 99.5%"}]))
        self.assertIn("planning-success-metrics-trivial",
                      codes(findings, "P1"))

    # --- not_applicable 이유 실질 검사 ------------------------------
    def test_perspective_na_filler_reason_is_p1(self):
        s = seed(perspective_reviews=[{
            "perspective": "design", "status": "not_applicable",
            "reason": "해당 없음 해당 없음 해당 없음"}])
        self.assertIn("perspective-review-reason-weak",
                      codes(self.check(s), "P1"))

    def test_perspective_na_real_reason_ok(self):
        s = seed(perspective_reviews=[{
            "perspective": "design", "status": "not_applicable",
            "reason": "API 전용 변경이라 신규 화면 흐름이 없다"}])
        findings = self.check(s)
        self.assertNotIn("perspective-review-reason-weak", codes(findings))
        self.assertNotIn("perspective-review-reason-missing",
                         codes(findings))

    def _bdd_required_dev(self, na_categories):
        dev = copy.deepcopy(DEV)
        dev["bdd"] = {"decision": "required",
                      "rationale": "권한 경계가 틀리면 개인정보가 새므로 "
                                   "범주별 시나리오로 고정한다",
                      "not_applicable_categories": na_categories}
        dev["acceptance"] = [
            {"id": f"AC-00{i}", "format": "scenario",
             "scenario_type": stype, "given": "본인 주문이 존재한다",
             "when": "조회를 요청한다", "then": "200을 반환한다",
             "verifies": ["EXC-001"], "verification": ["TEST-001"]}
            for i, stype in enumerate(
                ("normal", "exception", "permission"), start=1)]
        return dev

    def test_bdd_na_category_filler_reason_does_not_cover(self):
        dev = self._bdd_required_dev([
            {"category": "boundary", "reason": "해당 없음 해당 없음"},
            {"category": "state", "reason": "상태 전이가 없는 읽기 전용이다"}])
        findings = self.check(seed([PLANNING, dev]))
        self.assertIn("bdd-not-applicable-reason-weak",
                      codes(findings, "P1"))
        self.assertIn("bdd-category-missing", codes(findings, "P1"))

    def test_bdd_na_category_real_reasons_cover(self):
        dev = self._bdd_required_dev([
            {"category": "boundary", "reason": "수치 경계가 없는 조회다"},
            {"category": "state", "reason": "상태 전이가 없는 읽기 전용이다"}])
        findings = self.check(seed([PLANNING, dev]))
        self.assertNotIn("bdd-not-applicable-reason-weak", codes(findings))
        self.assertNotIn("bdd-category-missing", codes(findings))


if __name__ == "__main__":
    unittest.main()
