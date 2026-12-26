"""RFP-SRS-인터페이스 계약-BDD 구조.

기획 REQ=RFP, 개발 REQ=SRS 서브 태스크(covers N:M, modules, 담당·공정율),
최상위 interfaces=계약(제공 모듈→계약→사용 모듈, 연산·이벤트,
요청·응답·오류), BDD 시나리오(AC scenario)가 interfaces로 계약을 검증한다.
BDD 자체가 인터페이스 정의는 아니다. 기존 seed는 그대로 동작한다.
"""
import importlib.util
import json
import os
import subprocess
import sys
import tempfile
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
           "scope_out": ["배송 실시간 추적 제외"],
           "approver": "운영팀장",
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
           "status": "done", "estimate": 3,
           "covers": ["REQ-000"], "modules": ["order"],
           "success_goal": "중복 없는 주문 생성을 보장한다",
           "success_criteria": [{"id": "SC-" + rid.split("-")[-1],
                                 "text": "중복 주문 0건",
                                 "verification": ["TEST-001"],
                                 "origin": "user"}],
           "scope_out": ["결제 승인 제외"],
           "policy_rules": [{"id": "POL-001", "text": "중복 요청은 1건만 생성"}],
           "exceptions": [{"id": "EXC-001", "text": "재고 부족 시 409"}],
           "tests": [{"id": "TEST-001", "path": "tests/test_order.py"}],
           "bdd": {"decision": "recommended",
                   "rationale": "계약 흐름이 틀리면 중복 주문이 생긴다"},
           "acceptance": [{"id": "AC-001", "format": "scenario",
                           "scenario_type": "normal",
                           "given": "재고가 있다", "when": "주문을 요청한다",
                           "then": "201과 주문 ID를 반환한다",
                           "verifies": ["POL-001"],
                           "verification": ["TEST-001"],
                           "interfaces": ["IF-001"]}]}
    req.update(over)
    return req


def consumer():
    return srs("REQ-002", title="결제 연동 SRS", owner="bob",
               status="todo", estimate=1, modules=["payment"],
               policy_rules=[{"id": "POL-002", "text": "승인 금액은 주문 금액과 같다"}],
               exceptions=[{"id": "EXC-002", "text": "승인 실패 시 주문 취소"}],
               tests=[{"id": "TEST-002", "path": "tests/test_pay.py"}],
               success_criteria=[{"id": "SC-002",
                                  "text": "승인 금액 불일치 0건",
                                  "verification": ["TEST-002"],
                                  "origin": "user"}],
               acceptance=[{"id": "AC-002", "format": "scenario",
                            "scenario_type": "exception",
                            "given": "결제 승인이 실패한다",
                            "when": "주문 생성을 요청한다",
                            "then": "주문을 만들지 않고 오류를 반환한다",
                            "verifies": ["EXC-002"],
                            "verification": ["TEST-002"],
                            "interfaces": ["IF-001"]}])


def interface(**over):
    item = {"id": "IF-001", "title": "주문 생성 계약",
            "provider_module": "order", "consumer_modules": ["payment"],
            "provider_srs": ["REQ-001"], "consumer_srs": ["REQ-002"],
            "code_paths": ["contracts/order.yaml"],
            "operations": [
                {"name": "createOrder", "kind": "operation",
                 "request": "{items, idempotency_key}",
                 "response": "201 {order_id}",
                 "errors": ["409 재고 부족", "422 잘못된 요청"]},
                {"name": "order.created", "kind": "event",
                 "request": "{order_id, amount}",
                 "response": "ack",
                 "errors": ["중복 이벤트는 멱등 처리"]}]}
    item.update(over)
    return item


def seed(**over):
    base = {"project": "example", "problem": "주문 문의가 많다",
            "users": ["고객"], "scope_in": ["주문 생성"],
            "scope_out": ["배송 추적"],
            "nonfunctional": ["응답 p95 300ms 이하"],
            "requirements": [rfp(), srs(), consumer()],
            "interfaces": [interface()]}
    base.update(over)
    return base


def codes(findings, severity=None):
    return {f["code"] for f in findings
            if severity is None or f["severity"] == severity}


class SchemaTest(unittest.TestCase):
    def test_covers_modules_interfaces_normalized(self):
        schema = load("_spec_schema")
        self.assertEqual(schema.covers_of(srs()), ["REQ-000"])
        self.assertEqual(
            schema.covers_of({"source_requirements": "REQ-000",
                              "covers": ["REQ-009", "REQ-000"]}),
            ["REQ-000", "REQ-009"])
        self.assertEqual(schema.modules_of({"module": "order"}), ["order"])
        items = schema.normalize_interfaces(seed())
        self.assertEqual(items[0]["provider_module"], "order")
        self.assertEqual(items[0]["consumer_modules"], ["payment"])
        self.assertEqual(items[0]["operations"][1]["kind"], "event")
        ac = schema.normalize_acceptance(srs()["acceptance"], "REQ-001")[0]
        self.assertEqual(ac["interfaces"], ["IF-001"])
        self.assertIn("IF-001", schema.ac_text(ac))

    def test_rfp_progress_weighted_by_srs_estimate(self):
        schema = load("_spec_schema")
        progress = schema.rfp_progress(seed())
        self.assertEqual(len(progress), 1)
        self.assertEqual(progress[0]["id"], "REQ-000")
        self.assertEqual(progress[0]["subtasks"], ["REQ-001", "REQ-002"])
        self.assertEqual(progress[0]["done"], 1)
        self.assertEqual(progress[0]["total"], 2)
        self.assertAlmostEqual(progress[0]["rate"], 0.75)

    def test_contract_impact_traces_srs_and_bdd(self):
        schema = load("_spec_schema")
        impact = schema.contract_impact(seed(), ["IF-001"])
        self.assertEqual(impact["interfaces"], ["IF-001"])
        self.assertEqual(impact["srs"], ["REQ-001", "REQ-002"])
        self.assertEqual(impact["rfp"], ["REQ-000"])
        self.assertEqual([s["id"] for s in impact["bdd_scenarios"]],
                         ["AC-001", "AC-002"])


class ReqCheckTest(unittest.TestCase):
    def setUp(self):
        self.req_check = load("req_check")

    def test_valid_structure_passes(self):
        findings = self.req_check.check(seed(), "none")
        bad = codes(findings, "P0") | codes(findings, "P1")
        self.assertEqual(bad, set(), findings)

    def test_legacy_seed_without_interfaces_still_passes(self):
        legacy = seed()
        del legacy["interfaces"]
        for req in legacy["requirements"][1:]:
            req.pop("covers", None)
            req.pop("modules", None)
            req["source_requirements"] = ["REQ-000"]
            for ac in req["acceptance"]:
                ac.pop("interfaces", None)
        findings = self.req_check.check(legacy, "none")
        self.assertNotIn("interface-format", codes(findings))
        self.assertEqual(codes(findings, "P0") | codes(findings, "P1"),
                         set(), findings)

    def test_interface_defects_are_p1(self):
        bad = seed(interfaces=[interface(
            id="IF-001", provider_module="", operations=[
                {"name": "createOrder", "kind": "operation",
                 "request": "x"}]),
            interface(title="중복 계약")])
        findings = self.req_check.check(bad, "none")
        self.assertIn("interface-id-duplicate", codes(findings, "P1"))
        self.assertIn("interface-format", codes(findings, "P1"))

    def test_dangling_refs_are_p1(self):
        req = srs(covers=["REQ-999"])
        req["acceptance"][0]["interfaces"] = ["IF-999"]
        bad = seed(requirements=[rfp(), req, consumer()],
                   interfaces=[interface(provider_srs=["REQ-404"])])
        findings = self.req_check.check(bad, "none")
        self.assertIn("source-requirements-invalid", codes(findings, "P1"))
        self.assertIn("acceptance-interface-dangling",
                      codes(findings, "P1"))
        self.assertIn("interface-srs-dangling", codes(findings, "P1"))

    def test_contract_without_bdd_scenario_warns(self):
        reqs = [rfp(), srs(), consumer()]
        for req in reqs[1:]:
            req["acceptance"][0].pop("interfaces", None)
        findings = self.req_check.check(seed(requirements=reqs), "none")
        self.assertIn("interface-bdd-missing", codes(findings, "P2"))


class RenderImpactTest(unittest.TestCase):
    def test_render_docs_tasks_snapshot_carry_structure(self):
        render = load("render_specs")
        s = seed()
        req_doc = render.render_requirements(s)
        self.assertIn("RFP", req_doc)
        self.assertIn("REQ-000", req_doc)
        self.assertIn("75.0%", req_doc)
        srs_doc = render.render_srs(s)
        for token in ("SRS 서브 태스크", "covers(source_requirements): REQ-000", "modules: order",
                      "인터페이스 계약", "order → IF-001 → payment",
                      "createOrder", "order.created", "요청", "응답",
                      "오류", "BDD 시나리오", "AC-001", "IF-001"):
            self.assertIn(token, srs_doc, token)
        arch = render.render_architecture(s)
        self.assertIn("IF-001", arch)
        self.assertIn("order → IF-001 → payment", arch)
        tasks = render.render_tasks(s)
        for token in ("covers", "modules", "interfaces", "IF-001"):
            self.assertIn(token, tasks, token)
        snap = render.render_snapshot(s, {"mode": "none"})
        self.assertIn("interfaces", snap)
        self.assertIn("IF-001", snap)
        guard = load("_yaml_guard")
        for text in (tasks, snap):
            with tempfile.NamedTemporaryFile(
                    "w", suffix=".yaml", delete=False,
                    encoding="utf-8") as fh:
                fh.write(text)
                path = fh.name
            try:
                data = guard.load_yaml_file(path)
                self.assertEqual(data["interfaces"][0]["id"], "IF-001")
            finally:
                os.unlink(path)

    def test_impact_by_contract_and_contract_file(self):
        impact = load("impact_check")
        by_contract = impact.analyze([], seed(), contracts=["IF-001"])
        ids = {i["id"] for i in by_contract["impacted"]}
        self.assertTrue({"REQ-000", "REQ-001", "REQ-002"} <= ids)
        self.assertEqual(by_contract["contracts"][0]["id"], "IF-001")
        self.assertEqual(
            [s["id"] for s in by_contract["contracts"][0]["bdd_scenarios"]],
            ["AC-001", "AC-002"])
        by_file = impact.analyze(["contracts/order.yaml"], seed())
        self.assertEqual(by_file["contracts"][0]["id"], "IF-001")
        self.assertIn("contract", {v for i in by_file["impacted"]
                                   for v in i["via"]})
        note = impact.format_note(by_contract)
        self.assertIn("IF-001", note)
        self.assertIn("AC-001", note)


SPEC_YAML = """project: 샘플
pm: {mode: basic}
requirements:
  - id: REQ-000
    title: "주문 상태 안내 정책"
    requirement_kind: planning
    priority: must
    status: todo
    purpose: "문의 비용을 줄인다"
  - id: REQ-001
    title: "주문 생성 SRS"
    requirement_kind: development
    priority: must
    owner: alice
    status: done
    estimate: 3
    covers: ["REQ-000"]
    modules: ["order"]
    acceptance:
      - id: AC-001
        format: scenario
        scenario_type: normal
        given: "재고가 있다"
        when: "주문을 요청한다"
        then: "201을 반환한다"
        interfaces: ["IF-001"]
    bdd: {decision: recommended, rationale: "계약 흐름이 핵심이다"}
  - id: REQ-002
    title: "결제 연동 SRS"
    requirement_kind: development
    priority: must
    owner: bob
    status: todo
    estimate: 1
    covers: ["REQ-000"]
    modules: ["payment"]
    acceptance:
      - id: AC-002
        format: scenario
        scenario_type: exception
        given: "승인이 실패한다"
        when: "주문을 요청한다"
        then: "오류를 반환한다"
        interfaces: ["IF-001"]
interfaces:
  - id: IF-001
    title: "주문 생성 계약 <script>alert(1)</script>"
    provider_module: order
    consumer_modules: ["payment"]
    provider_srs: ["REQ-001"]
    consumer_srs: ["REQ-002"]
    operations:
      - name: createOrder
        kind: operation
        request: "{items}"
        response: "201 {order_id}"
        errors: ["409 재고 부족"]
      - name: order.created
        kind: event
        request: "{order_id}"
        response: "ack"
        errors: ["중복 이벤트 멱등 처리"]
"""


class DashboardTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.proj = self.tmp.name
        template = read("scripts/pm_report_template.py")
        script = template.replace("__PM_MODE__", "basic").replace(
            "__PM_CONFIG_JSON__",
            json.dumps({"mode": "basic",
                        "report_path": "docs/pm-report.md",
                        "overdue_warn_days": 3}))
        self.script = os.path.join(self.proj, "pm_report.py")
        with open(self.script, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(script)
        with open(os.path.join(self.proj, "spec-seed.yaml"), "w",
                  encoding="utf-8", newline="\n") as fh:
            fh.write(SPEC_YAML)

    def tearDown(self):
        self.tmp.cleanup()

    def run_pm(self, *extra):
        return subprocess.run(
            [sys.executable, self.script, "--project-dir", self.proj,
             "--today", "2026-12-26", *extra],
            capture_output=True, text=True, encoding="utf-8",
            cwd=self.proj)

    def test_dashboard_rfp_srs_contract_bdd_and_popup(self):
        result = self.run_pm("--html", "--json")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        report = json.loads(result.stdout)
        structure = report["structure"]
        self.assertEqual(structure["rfp"][0]["id"], "REQ-000")
        self.assertEqual(structure["rfp"][0]["subtasks"],
                         ["REQ-001", "REQ-002"])
        self.assertAlmostEqual(structure["rfp"][0]["rate"], 0.75)
        self.assertEqual(structure["interfaces"][0]["id"], "IF-001")
        self.assertEqual(
            [s["id"] for s in structure["interfaces"][0]["bdd_scenarios"]],
            ["AC-001", "AC-002"])
        with open(os.path.join(self.proj, "docs", "pm-dashboard.html"),
                  encoding="utf-8") as fh:
            body = fh.read()
        for token in ("RFP-SRS 구조", "REQ-000", "SRS 서브 태스크",
                      "REQ-001", "REQ-002", "order → IF-001 → payment",
                      'data-interface-id="IF-001"',
                      'id="interface-detail"', "createOrder",
                      "order.created", "요청", "응답", "오류",
                      "BDD 시나리오", "AC-001", "75.0%"):
            self.assertIn(token, body, token)
        self.assertNotIn("<script>alert(1)</script>", body)
        self.assertIn("&lt;script&gt;alert(1)", body)
        # 계약 팝업 JS: 클릭·Esc·포커스 복귀
        for token in ("data-interface-id", "interface-detail-close",
                      "Escape"):
            self.assertIn(token, body, token)


class DocsTest(unittest.TestCase):
    def test_skill_and_references_describe_structure(self):
        for rel in ("SKILL.md", "README.md",
                    "references/spec-interview.md",
                    "references/requirement-create.md",
                    "examples/spec-seed.example.yaml"):
            text = read(rel)
            for token in ("RFP", "SRS", "인터페이스 계약", "BDD"):
                self.assertIn(token, text, f"{rel}: {token}")
        skill = read("SKILL.md")
        self.assertIn("BDD 자체가 인터페이스 정의는 아니다", skill)
        self.assertIn("covers", skill)
        self.assertIn("interfaces", skill)
        # 개발 철학 흐름과 접기 규칙: 작은 프로젝트 계약 생략,
        # 쉬운 모드는 용어만 풀어서 묻고 기록은 내부 매핑.
        for token in ("SDD로 스펙을 정의", "주고받는 지점만",
                      "작은 프로젝트는 계약을 생략",
                      "쉬운 모드에서는 RFP·SRS·인터페이스 계약·BDD라는 말을 묻지 않는다"):
            self.assertIn(token, skill, token)
        easy = read("references/easy-mode.md")
        for token in ("왜 만들고 누가 쓰나요", "서로 주고받는 것",
                      "상황 예시", "기록은 RFP·SRS·인터페이스 계약·BDD로 매핑"):
            self.assertIn(token, easy, token)


if __name__ == "__main__":
    unittest.main()
