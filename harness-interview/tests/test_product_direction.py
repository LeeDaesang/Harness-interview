"""v0.10.0 안에서 제품 방향 결정 단계.

기획 인터뷰 앞단에서 형태(웹/앱/API/배치 등)와 구조(모놀리식/
모듈러 모놀리식/MSA)를 신호 기반으로 선권고해 묻고, 결정을
product_direction(seed)과 decisions 로그에 기록한다. 이미 정해진
프로젝트는 다시 묻지 않고, 방향이 비어 있으면 경고(P2) 수준이다.
기존 Round 0 토폴로지 확정과 연결한다.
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


def seed(**over):
    base = {
        "problem": "주문 문의가 많다", "users": ["고객"],
        "scope_in": ["주문 조회"], "scope_out": ["배송 추적"],
        "nonfunctional": ["개인정보 암호화 저장"],
        "requirements": [{
            "id": "REQ-001", "title": "주문 조회 API",
            "requirement_kind": "development", "priority": "must",
            "status": "in-progress", "scope_out": ["배송 추적 제외"],
            "exceptions": [{"id": "EXC-001", "text": "없는 주문은 404"}],
            "acceptance": [{"id": "AC-001", "format": "checklist",
                            "checklist": ["본인 주문 조회 시 200 반환"],
                            "verifies": ["EXC-001"],
                            "verification": ["TEST-001"]}],
            "tests": [{"id": "TEST-001", "path": "tests/test_order.py"}],
        }],
    }
    base.update(over)
    return base


DIRECTION = {"form": "web", "architecture": "modular-monolith",
             "deployment": {"environment": "cloud",
                            "runtime": "container",
                            "managed_services": ["관리형 DB"],
                            "existing_integration": "기존 회원 시스템 SSO 연동"},
             "rationale": "단일 팀, 화면 중심이라 모듈러 모놀리식으로 시작"}
DECISION = [{"id": "DEC-001", "topic": "제품 방향: 형태와 구조",
             "options": ["웹 + 모듈러 모놀리식", "웹 + MSA"],
             "decision": "웹 + 모듈러 모놀리식",
             "rationale": "단일 팀이라 MSA 운영 비용이 과하다",
             "decided_by": "product-owner"}]


def codes(findings, severity=None):
    return {f["code"] for f in findings
            if severity is None or f["severity"] == severity}


class ProductDirectionCheckTest(unittest.TestCase):
    def setUp(self):
        self.req_check = load("req_check")
        self.schema = load("_spec_schema")

    def test_missing_direction_p2_warning_only(self):
        findings = self.req_check.check(seed(), "none")
        self.assertIn("product-direction-missing", codes(findings, "P2"))
        self.assertNotIn("product-direction-missing", codes(findings, "P1"))

    def test_direction_with_decision_log_clean(self):
        findings = self.req_check.check(
            seed(product_direction=DIRECTION, decisions=DECISION), "none")
        self.assertNotIn("product-direction-missing", codes(findings))
        self.assertNotIn("product-direction-decision-missing",
                         codes(findings))
        self.assertNotIn("product-direction-invalid", codes(findings))

    def test_direction_without_decision_log_p2(self):
        findings = self.req_check.check(
            seed(product_direction=DIRECTION), "none")
        self.assertIn("product-direction-decision-missing",
                      codes(findings, "P2"))

    def test_korean_aliases_normalized(self):
        direction = self.schema.normalize_product_direction(
            {"form": "웹", "architecture": "모듈러 모놀리식",
             "rationale": "단일 팀"})
        self.assertEqual(direction["form"], "web")
        self.assertEqual(direction["architecture"], "modular-monolith")
        findings = self.req_check.check(
            seed(product_direction={"form": "앱", "architecture": "MSA"},
                 decisions=DECISION), "none")
        self.assertNotIn("product-direction-invalid", codes(findings))

    def test_invalid_values_p2(self):
        findings = self.req_check.check(
            seed(product_direction={"form": "우주선",
                                    "architecture": "알수없음"},
                 decisions=DECISION), "none")
        self.assertIn("product-direction-invalid", codes(findings, "P2"))

    def test_deployment_missing_p2(self):
        direction = {"form": "web", "architecture": "monolith"}
        findings = self.req_check.check(
            seed(product_direction=direction, decisions=DECISION), "none")
        self.assertIn("product-direction-deployment-missing",
                      codes(findings, "P2"))

    def test_deployment_korean_aliases_and_onprem(self):
        direction = {"form": "api", "architecture": "모놀리식",
                     "deployment": {"environment": "온프레미스",
                                    "runtime": "VM",
                                    "existing_integration": "없음"}}
        normalized = self.schema.normalize_product_direction(direction)
        self.assertEqual(normalized["deployment"]["environment"],
                         "on-premise")
        self.assertEqual(normalized["deployment"]["runtime"], "vm")
        findings = self.req_check.check(
            seed(product_direction=direction, decisions=DECISION), "none")
        self.assertNotIn("product-direction-deployment-missing",
                         codes(findings))
        self.assertNotIn("product-direction-invalid", codes(findings))

    def test_deployment_invalid_runtime_p2(self):
        direction = dict(DIRECTION, deployment={
            "environment": "cloud", "runtime": "양자컴퓨터"})
        findings = self.req_check.check(
            seed(product_direction=direction, decisions=DECISION), "none")
        self.assertIn("product-direction-invalid", codes(findings, "P2"))

    def test_partial_direction_p2(self):
        findings = self.req_check.check(
            seed(product_direction={"form": "api"}, decisions=DECISION),
            "none")
        self.assertIn("product-direction-missing", codes(findings, "P2"))


class ProductDirectionRenderDocsTest(unittest.TestCase):
    def test_requirements_and_architecture_show_direction(self):
        render = load("render_specs")
        s = seed(product_direction=DIRECTION, decisions=DECISION,
                 architecture={"boundary": "주문 서비스 경계"})
        req_doc = render.render_requirements(s)
        self.assertIn("제품 방향", req_doc)
        self.assertIn("web", req_doc)
        arch = render.render_architecture(s)
        self.assertIn("modular-monolith", arch)
        self.assertIn("cloud", arch)
        self.assertIn("container", arch)
        self.assertIn("기존 회원 시스템", arch)

    def test_docs_describe_step(self):
        skill = read("SKILL.md")
        spec = read("references/spec-interview.md")
        create = read("references/requirement-create.md")
        for text in (skill, spec, create):
            self.assertIn("제품 방향", text)
            self.assertIn("product_direction", text)
        # Round 0 연결과 이미 정해진 프로젝트는 다시 묻지 않음.
        self.assertIn("Round 0", skill)
        self.assertIn("다시 묻지", spec)
        # 배포 환경: 온프레미스/클라우드, VM/컨테이너/서버리스/관리형,
        # 기존 시스템 연동을 대표 질문으로 묶어 묻는다.
        for text in (skill, spec):
            self.assertIn("온프레미스", text)
            self.assertIn("서버리스", text)
            self.assertIn("기존 시스템 연동", text)
            self.assertIn("대표 질문", text)


if __name__ == "__main__":
    unittest.main()
