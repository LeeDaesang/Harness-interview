"""SRS마다 성공 목표·기준.

RFP는 purpose+success_metrics(MET), SRS 서브 태스크는 success_goal+
success_criteria(SC, 측정 가능 문장+verification 검증 방법)를 각자 가진다.
없으면 인터뷰에서 묻거나 제안하고, 제안은 origin: proposed로 표기한다.
covers로 RFP에 연결된 SRS는 누락이 P1, 연결 없는 구형 seed는 P2 안내다.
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


def rfp(**over):
    req = {"id": "REQ-000", "title": "주문 상태 안내 정책",
           "requirement_kind": "planning", "priority": "must",
           "purpose": "주문 상태 문의로 인한 운영 비용을 줄인다",
           "success_metrics": [{"id": "MET-101",
                                "text": "주문 상태 문의율 월 10% 이하",
                                "baseline": "현재 월 18%",
                                "measure": {"owner": "기획",
                                            "when": "출시 후 4주",
                                            "source": "문의 로그 집계"}}],
           "scope_out": ["배송 실시간 추적 제외"], "approver": "운영팀장",
           "acceptance": [{"id": "AC-101", "format": "checklist",
                           "checklist": ["문의율 월 10% 이하"],
                           "verifies": ["MET-101"],
                           "verification": ["TEST-101"]}],
           "tests": [{"id": "TEST-101", "path": "tests/test_rfp.py"}]}
    req.update(over)
    return req


def srs(rid="REQ-001", **over):
    req = {"id": rid, "title": "주문 생성 SRS", "priority": "must",
           "requirement_kind": "development", "owner": "alice",
           "status": "done", "estimate": 3, "covers": ["REQ-000"],
           "modules": ["order"], "scope_out": ["결제 승인 제외"],
           "success_goal": "중복 없는 주문 생성을 보장해 문의율을 낮춘다",
           "success_criteria": [
               {"id": "SC-001",
                "text": "동일 멱등 키 재요청 100건 중 중복 주문 0건",
                "verification": ["TEST-001"], "origin": "user"},
               {"id": "SC-002", "text": "주문 생성 성공률 99.9% 이상",
                "verification": ["주문 로그 집계"],
                "origin": "proposed"}],
           "policy_rules": [{"id": "POL-001",
                             "text": "중복 요청은 1건만 생성"}],
           "exceptions": [{"id": "EXC-001", "text": "재고 부족 시 409"}],
           "tests": [{"id": "TEST-001", "path": "tests/test_order.py"}],
           "acceptance": [{"id": "AC-001", "format": "scenario",
                           "scenario_type": "normal",
                           "given": "재고가 있다", "when": "주문을 요청한다",
                           "then": "201과 주문 ID를 반환한다",
                           "verifies": ["POL-001", "SC-001"],
                           "verification": ["TEST-001"]}]}
    req.update(over)
    return req


def seed(**over):
    base = {"project": "example", "problem": "주문 문의가 많다",
            "users": ["고객"], "scope_in": ["주문 생성"],
            "scope_out": ["배송 추적"],
            "nonfunctional": ["개인정보 암호화 저장"],
            "requirements": [rfp(), srs()]}
    base.update(over)
    return base


def codes(findings, severity=None):
    return {f["code"] for f in findings
            if severity is None or f["severity"] == severity}


class SchemaTest(unittest.TestCase):
    def test_normalize_goal_criteria_and_proposed_mark(self):
        schema = load("_spec_schema")
        self.assertEqual(schema.success_goal_of(srs()),
                         "중복 없는 주문 생성을 보장해 문의율을 낮춘다")
        items = schema.normalize_success_criteria(srs())
        self.assertEqual([i["id"] for i in items], ["SC-001", "SC-002"])
        self.assertEqual(items[0]["verification"], ["TEST-001"])
        self.assertFalse(items[0]["proposed"])
        self.assertTrue(items[1]["proposed"])
        texts = schema.success_criteria_texts(srs())
        self.assertIn("SC-001", texts[0])
        self.assertIn("TEST-001", texts[0])
        self.assertIn("[제안]", texts[1])
        self.assertTrue(schema.valid_id("SC", "SC-001"))

    def test_rfp_metric_proposed_mark_preserved(self):
        schema = load("_spec_schema")
        items = schema.normalize_id_items(
            [{"id": "MET-101", "text": "문의율 월 10% 이하",
              "origin": "proposed"}], "MET", "REQ-000")
        self.assertTrue(items[0]["proposed"])
        self.assertIn("[제안]", schema.id_item_texts(
            [{"id": "MET-101", "text": "문의율 월 10% 이하",
              "origin": "proposed"}], "MET", "REQ-000")[0])


class ReqCheckTest(unittest.TestCase):
    def setUp(self):
        self.req_check = load("req_check")

    def test_valid_srs_goal_criteria_pass_p1(self):
        # 제안 기준은 todo에서만 P2다. 구현 중이면 P1
        # (test_spec_quality_gates).
        findings = self.req_check.check(
            seed(requirements=[rfp(), srs(status="todo")]), "none")
        self.assertEqual(codes(findings, "P0") | codes(findings, "P1"),
                         set(), findings)
        # 제안 기준은 확정 아님을 P2로 알린다 (차단 아님).
        self.assertIn("srs-success-criteria-proposed",
                      codes(findings, "P2"))

    def test_connected_srs_missing_goal_criteria_p1(self):
        req = srs()
        del req["success_goal"], req["success_criteria"]
        req["acceptance"][0]["verifies"] = ["POL-001"]
        findings = self.req_check.check(
            seed(requirements=[rfp(), req]), "none")
        self.assertIn("srs-success-goal-missing", codes(findings, "P1"))
        self.assertIn("srs-success-criteria-missing",
                      codes(findings, "P1"))

    def test_legacy_unconnected_srs_missing_is_p2_only(self):
        req = srs()
        del req["success_goal"], req["success_criteria"], req["covers"]
        req["acceptance"][0]["verifies"] = ["POL-001"]
        findings = self.req_check.check(
            seed(requirements=[req]), "none")
        self.assertIn("srs-success-goal-missing", codes(findings, "P2"))
        self.assertIn("srs-success-criteria-missing",
                      codes(findings, "P2"))
        self.assertNotIn("srs-success-goal-missing",
                         codes(findings, "P1"))

    def test_unmeasurable_or_unverified_criterion_p1(self):
        req = srs(success_criteria=[
            {"id": "SC-001", "text": "잘 동작한다", "origin": "user"}])
        findings = self.req_check.check(
            seed(requirements=[rfp(), req]), "none")
        self.assertIn("srs-success-criteria-unmeasurable",
                      codes(findings, "P1"))
        self.assertIn("srs-success-criteria-verification-missing",
                      codes(findings, "P1"))

    def test_dangling_verification_and_duplicate_sc_p1(self):
        req = srs(success_criteria=[
            {"id": "SC-001", "text": "중복 주문 0건",
             "verification": ["TEST-999"], "origin": "user"},
            {"id": "SC-001", "text": "성공률 99% 이상",
             "verification": ["TEST-001"], "origin": "user"}])
        findings = self.req_check.check(
            seed(requirements=[rfp(), req]), "none")
        self.assertIn("srs-success-criteria-verification-dangling",
                      codes(findings, "P1"))
        self.assertIn("success-criterion-id-duplicate",
                      codes(findings, "P1"))

    def test_each_srs_checked_separately(self):
        other = srs("REQ-002", title="결제 연동 SRS")
        del other["success_goal"], other["success_criteria"]
        other["acceptance"] = [dict(other["acceptance"][0],
                                    id="AC-002", verifies=["POL-001"])]
        other["policy_rules"] = [{"id": "POL-002", "text": "금액 일치"}]
        other["exceptions"] = [{"id": "EXC-002", "text": "승인 실패 취소"}]
        other["tests"] = [{"id": "TEST-002", "path": "tests/test_pay.py"}]
        findings = self.req_check.check(
            seed(requirements=[rfp(), srs(), other]), "none")
        missing = {f["req_id"] for f in findings
                   if f["code"] == "srs-success-criteria-missing"}
        self.assertEqual(missing, {"REQ-002"})


class RenderDashboardDocsTest(unittest.TestCase):
    def test_render_tasks_snapshot_carry_goal_criteria(self):
        render = load("render_specs")
        srs_doc = render.render_srs(seed())
        for token in ("성공 목표", "중복 없는 주문 생성", "성공 기준",
                      "SC-001", "중복 주문 0건", "[제안]"):
            self.assertIn(token, srs_doc, token)
        for text in (render.render_tasks(seed()),
                     render.render_snapshot(seed(), {"mode": "none"})):
            self.assertIn("success_goal", text)
            self.assertIn("success_criteria", text)
            self.assertIn("SC-002", text)

    def test_dashboard_shows_goal_criteria_in_structure_and_detail(self):
        pm = load("pm_report_template")
        items = [dict(rfp(), status="todo"), srs()]
        # brief()가 원장 필드를 상세·구조 패널까지 전파해야 한다.
        briefed = [pm.brief(i) for i in items]
        self.assertIn("중복 없는 주문 생성",
                      briefed[1]["success_goal"][0])
        self.assertTrue(any("[제안]" in t
                            for t in briefed[1]["success_criteria"]))
        report = {"items": briefed,
                  "structure": pm.build_structure(items, [])}
        panel = pm._structure_panel(report)
        self.assertIn("성공 목표", panel)
        self.assertIn("SC-001", panel)
        detail = pm._req_detail_article(briefed[1], {"REQ-000"}, {})
        self.assertIn("성공 목표", detail)
        self.assertIn("성공 기준", detail)
        self.assertIn("[제안]", detail)

    def test_docs_and_example_state_rule_briefly(self):
        for rel in ("SKILL.md", "references/requirement-create.md",
                    "references/spec-interview.md", "README.md"):
            text = read(rel)
            self.assertIn("success_goal", text, rel)
            self.assertIn("success_criteria", text, rel)
            self.assertIn("origin: proposed", text, rel)
        example = read("examples/spec-seed.example.yaml")
        self.assertIn("success_goal:", example)
        self.assertIn("success_criteria:", example)
        self.assertIn("origin: proposed", example)


if __name__ == "__main__":
    unittest.main()
