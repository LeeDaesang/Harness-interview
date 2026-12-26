#!/usr/bin/env python3
"""RFP/SRS 번호 체계와 구형 REQ 하위호환."""
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
import _spec_schema as schema  # noqa: E402
import req_check  # noqa: E402
from _yaml_lite import safe_load as load_yaml  # noqa: E402


def seed(reqs, **extra):
    base = {"problem": "p", "users": ["u"], "scope_in": ["s"],
            "requirements": reqs}
    base.update(extra)
    return base


def rfp(rid="RFP-001", **kw):
    item = {"id": rid, "title": "주문 정책", "requirement_kind": "planning",
            "priority": "must", "purpose": "문의 비용을 줄인다",
            "success_metrics": [{"id": "MET-001",
                                 "text": "문의율 월 10% 이하",
                                 "baseline": "월 18%",
                                 "measure": {"owner": "기획",
                                             "when": "출시 후 4주",
                                             "source": "문의 로그"}}],
            "approver": "운영팀장", "scope_out": ["배송 추적 제외"],
            "acceptance": [{"id": "AC-101", "format": "checklist",
                            "checklist": ["문의율 월 10% 이하"],
                            "verifies": ["MET-001"],
                            "verification": ["TEST-101"]}],
            "tests": [{"id": "TEST-101", "path": "tests/test_policy.py"}]}
    item.update(kw)
    return item


def srs(rid="SRS-001", **kw):
    item = {"id": rid, "title": "주문 생성 API",
            "requirement_kind": "development", "priority": "must",
            "covers": ["RFP-001"], "modules": ["order"],
            "success_goal": "중복 없는 주문 생성을 보장한다",
            "success_criteria": [{"id": "SC-001",
                                  "text": "중복 주문 0건",
                                  "verification": ["TEST-001"],
                                  "origin": "user"}],
            "owner": "team-a", "due": "2027-01-15", "milestone": "M1",
            "status": "todo", "scope_out": ["결제 승인 제외"],
            "exceptions": [{"id": "EXC-001", "text": "재고 부족 시 409"}],
            "acceptance": [{"id": "AC-001", "format": "scenario",
                            "scenario_type": "normal",
                            "given": "재고가 있다", "when": "주문한다",
                            "then": "201을 반환한다",
                            "verifies": ["SC-001"],
                            "verification": ["TEST-001"],
                            "interfaces": ["IF-001"]}],
            "tests": [{"id": "TEST-001", "path": "tests/test_order.py"}]}
    item.update(kw)
    return item


IFACE = [{"id": "IF-001", "title": "주문 계약",
          "provider_module": "order", "consumer_modules": ["order-read"],
          "provider_srs": ["SRS-001"], "consumer_srs": ["SRS-002"],
          "operations": [{"name": "createOrder", "kind": "operation",
                          "request": "{items}", "response": "201",
                          "errors": ["409"]}]}]


class SrsNumberingTest(unittest.TestCase):
    def codes(self, findings):
        return [(f["severity"], f["code"]) for f in findings]

    def test_kind_inferred_from_id_prefix(self):
        self.assertEqual(schema.requirement_kind_of({"id": "RFP-001"}),
                         "planning")
        self.assertEqual(schema.requirement_kind_of({"id": "SRS-001"}),
                         "development")
        self.assertEqual(schema.requirement_kind_of({"id": "REQ-001"}),
                         "development")

    def test_rfp_srs_seed_has_no_id_findings(self):
        other = srs("SRS-002", title="주문 조회 API",
                    success_criteria=[{"id": "SC-002", "text": "노출 0건",
                                       "verification": ["TEST-002"],
                                       "origin": "user"}],
                    acceptance=[{"id": "AC-002", "format": "checklist",
                                 "checklist": ["노출 0건"],
                                 "verifies": ["SC-002"],
                                 "verification": ["TEST-002"],
                                 "interfaces": ["IF-001"]}],
                    tests=[{"id": "TEST-002",
                            "path": "tests/test_read.py"}],
                    exceptions=[{"id": "EXC-002", "text": "없으면 404"}])
        findings = req_check.check(
            seed([rfp(), srs(), other], interfaces=IFACE), "basic")
        bad = [f for f in findings if "id" in f["code"]]
        self.assertEqual(bad, [], findings)

    def test_prefix_kind_mismatch_is_p1(self):
        findings = req_check.check(
            seed([rfp("SRS-009"), srs("RFP-009", covers=["SRS-009"])]),
            "basic")
        self.assertIn(("P1", "id-prefix-kind-mismatch"),
                      self.codes(findings))

    def test_legacy_req_readable_with_migration_p2(self):
        legacy_rfp = rfp("REQ-000")
        legacy_srs = srs("REQ-001", covers=["REQ-000"],
                         acceptance=[{"id": "AC-001", "format": "checklist",
                                      "checklist": ["중복 0건"],
                                      "verifies": ["SC-001"],
                                      "verification": ["TEST-001"]}])
        findings = req_check.check(seed([legacy_rfp, legacy_srs]), "basic")
        self.assertFalse([f for f in findings
                          if f["severity"] in ("P0", "P1")], findings)
        migration = [f for f in findings
                     if f["code"] == "legacy-req-id"]
        self.assertEqual(len(migration), 2, findings)
        self.assertTrue(all(f["severity"] == "P2" for f in migration))
        text = " ".join(f["message"] + f["recommendation"] for f in migration)
        self.assertIn("RFP-000", text)
        self.assertIn("SRS-001", text)

    def test_example_seed_uses_rfp_srs_ids(self):
        with open(os.path.join(ROOT, "examples",
                               "spec-seed.example.yaml"),
                  encoding="utf-8") as fh:
            example = load_yaml(fh.read())
        ids = [r["id"] for r in example["requirements"]]
        self.assertEqual(ids, ["RFP-001", "SRS-001", "SRS-002"])
        iface = example["interfaces"][0]
        self.assertEqual(iface["provider_srs"], ["SRS-001"])
        self.assertEqual(iface["consumer_srs"], ["SRS-002"])
        findings = req_check.check(example, "basic")
        self.assertFalse([f for f in findings
                          if f["code"] in ("legacy-req-id",
                                           "id-prefix-kind-mismatch")],
                         findings)

    def test_contract_impact_uses_srs_ids(self):
        data = seed([rfp(), srs()], interfaces=IFACE)
        impact = schema.contract_impact(data, ["IF-001"])
        self.assertEqual(impact["srs"], ["SRS-001"])
        self.assertEqual(impact["rfp"], ["RFP-001"])
        self.assertEqual(impact["bdd_scenarios"][0]["req_id"], "SRS-001")

    def test_dashboard_kind_inferred_from_prefix(self):
        import pm_report_template as pm
        self.assertEqual(pm.requirement_kind({"id": "RFP-001"}), "planning")
        self.assertEqual(pm.requirement_kind({"id": "SRS-001"}),
                         "development")
        self.assertEqual(pm.requirement_kind({"id": "REQ-001"}),
                         "development")


if __name__ == "__main__":
    unittest.main()
