"""v0.10.0 안에서 목표·회귀범위 보강 권고.

1. 성공 지표 baseline(기준선)·measure(담당·시점·관찰 방법) 선택 필드,
   기획 REQ에서 비어 있으면 req_check P2.
2. 비기능 회귀 상한 구조 {metric, budget, tolerance} 허용,
   성능 신호가 있는데 수치 상한이 없으면 P2. 초과 통제 절차 문서화.
3. 기존 문자열 지표·비기능 호환 유지 (차단 아님).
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


def planning_req(metrics):
    return {
        "id": "REQ-000", "title": "주문 상태 안내 정책",
        "requirement_kind": "planning", "priority": "must",
        "purpose": "주문 상태 문의로 인한 운영 비용을 줄인다",
        "success_metrics": metrics,
        "scope_out": ["배송 실시간 추적 제외"],
        "approver": "운영팀장",
        "acceptance": [{"id": "AC-101", "format": "checklist",
                        "checklist": ["주문 상태 문의율 월 10% 이하"],
                        "verifies": ["MET-101"],
                        "verification": ["TEST-101"]}],
        "tests": [{"id": "TEST-101", "path": "tests/test_notice.py"}],
    }


def dev_req():
    return {
        "id": "REQ-001", "title": "주문 상태 알림 API",
        "requirement_kind": "development", "priority": "must",
        "status": "in-progress", "source_requirements": ["REQ-000"],
        "scope_out": ["배송 추적 제외"],
        "exceptions": [{"id": "EXC-001", "text": "취소 주문은 알림 없음"}],
        "acceptance": [{"id": "AC-001", "format": "checklist",
                        "checklist": ["상태 변경 시 알림 발송"],
                        "verifies": ["MET-101", "EXC-001"],
                        "verification": ["TEST-001"]}],
        "tests": [{"id": "TEST-001", "path": "tests/test_notice_api.py"}],
    }


def seed(metrics=None, nonfunctional=None):
    return {
        "problem": "주문 문의가 많다", "users": ["고객"],
        "scope_in": ["주문 상태 안내"], "scope_out": ["배송 추적"],
        "nonfunctional": nonfunctional if nonfunctional is not None
        else ["개인정보 암호화 저장"],
        "requirements": [
            planning_req(metrics if metrics is not None else
                         [{"id": "MET-101",
                           "text": "주문 상태 문의율 월 10% 이하"}]),
            dev_req()],
    }


FULL_METRIC = [{"id": "MET-101", "text": "주문 상태 문의율 월 10% 이하",
                "baseline": "현재 월 18%",
                "measure": {"owner": "기획", "when": "출시 후 4주",
                            "source": "문의 로그 집계"}}]


def codes(findings, severity=None):
    return {f["code"] for f in findings
            if severity is None or f["severity"] == severity}


class MetricBaselineMeasureTest(unittest.TestCase):
    def setUp(self):
        self.req_check = load("req_check")
        self.schema = load("_spec_schema")

    def test_schema_preserves_baseline_and_measure(self):
        items = self.schema.normalize_id_items(FULL_METRIC, "MET", "REQ-000")
        self.assertEqual(items[0]["baseline"], "현재 월 18%")
        self.assertEqual(items[0]["measure"]["owner"], "기획")
        self.assertEqual(items[0]["measure"]["when"], "출시 후 4주")
        self.assertEqual(items[0]["measure"]["source"], "문의 로그 집계")
        text = self.schema.id_item_texts(FULL_METRIC, "MET", "REQ-000")[0]
        self.assertIn("기준선", text)
        self.assertIn("현재 월 18%", text)
        self.assertIn("측정", text)

    def test_missing_baseline_and_measure_p2(self):
        findings = self.req_check.check(seed(), "none")
        self.assertIn("planning-metric-baseline-missing",
                      codes(findings, "P2"))
        self.assertIn("planning-metric-measure-missing",
                      codes(findings, "P2"))

    def test_full_baseline_measure_clean(self):
        findings = self.req_check.check(seed(metrics=FULL_METRIC), "none")
        self.assertNotIn("planning-metric-baseline-missing", codes(findings))
        self.assertNotIn("planning-metric-measure-missing", codes(findings))

    def test_partial_measure_p2(self):
        metrics = [dict(FULL_METRIC[0],
                        measure={"when": "출시 후 4주"})]
        findings = self.req_check.check(seed(metrics=metrics), "none")
        self.assertIn("planning-metric-measure-missing",
                      codes(findings, "P2"))
        self.assertNotIn("planning-metric-baseline-missing",
                         codes(findings))

    def test_legacy_string_metric_warns_not_blocks(self):
        findings = self.req_check.check(
            seed(metrics=["주문 상태 문의율 월 10% 이하"]), "none")
        self.assertIn("planning-metric-baseline-missing",
                      codes(findings, "P2"))
        self.assertNotIn("planning-metric-baseline-missing",
                         codes(findings, "P1"))


class RegressionBudgetTest(unittest.TestCase):
    def setUp(self):
        self.req_check = load("req_check")
        self.schema = load("_spec_schema")

    def test_performance_signal_without_budget_p2(self):
        findings = self.req_check.check(
            seed(metrics=FULL_METRIC,
                 nonfunctional=["응답이 빠르게 유지되어야 한다"]), "none")
        self.assertIn("nonfunctional-regression-budget-missing",
                      codes(findings, "P2"))

    def test_structured_budget_tolerance_clean(self):
        findings = self.req_check.check(
            seed(metrics=FULL_METRIC, nonfunctional=[
                {"metric": "응답 시간 p95", "budget": "300ms 이하",
                 "tolerance": "이전 측정 대비 +10%까지 허용"}]), "none")
        self.assertNotIn("nonfunctional-regression-budget-missing",
                         codes(findings))

    def test_legacy_numeric_string_counts_as_budget(self):
        findings = self.req_check.check(
            seed(metrics=FULL_METRIC,
                 nonfunctional=["REQ-001: 응답 시간 p95 300ms 이하"]),
            "none")
        self.assertNotIn("nonfunctional-regression-budget-missing",
                         codes(findings))

    def test_no_performance_signal_no_warning(self):
        findings = self.req_check.check(
            seed(metrics=FULL_METRIC,
                 nonfunctional=["개인정보 암호화 저장"]), "none")
        self.assertNotIn("nonfunctional-regression-budget-missing",
                         codes(findings))

    def test_schema_normalizes_nonfunctional(self):
        items = self.schema.normalize_nonfunctional([
            "개인정보 암호화 저장",
            {"metric": "응답 시간 p95", "budget": "300ms 이하",
             "tolerance": "+10%까지"}])
        self.assertEqual(items[0]["text"], "개인정보 암호화 저장")
        self.assertTrue(items[0]["legacy"])
        self.assertEqual(items[1]["metric"], "응답 시간 p95")
        self.assertEqual(items[1]["budget"], "300ms 이하")
        self.assertEqual(items[1]["tolerance"], "+10%까지")
        texts = self.schema.nonfunctional_texts([
            {"metric": "응답 시간 p95", "budget": "300ms 이하",
             "tolerance": "+10%까지"}])
        self.assertIn("300ms", texts[0])
        self.assertIn("허용 회귀", texts[0])


class RenderAndDocsTest(unittest.TestCase):
    def test_srs_shows_baseline_measure_and_budget(self):
        render = load("render_specs")
        srs = render.render_srs(seed(
            metrics=FULL_METRIC, nonfunctional=[
                {"metric": "응답 시간 p95", "budget": "300ms 이하",
                 "tolerance": "이전 측정 대비 +10%까지 허용"}]))
        self.assertIn("기준선", srs)
        self.assertIn("현재 월 18%", srs)
        self.assertIn("300ms", srs)
        self.assertIn("허용 회귀", srs)

    def test_docs_document_fields_and_control(self):
        skill = read("SKILL.md")
        create = read("references/requirement-create.md")
        for text in (skill, create):
            self.assertIn("baseline", text)
            self.assertIn("허용 회귀", text)
        # 초과 통제: verify·reviewer 판정 연결이 문서화돼야 한다.
        self.assertIn("초과", create)
        self.assertIn("reviewer", create)


if __name__ == "__main__":
    unittest.main()
