"""v0.10.0: AC 구조화 스키마 세대 교체 + REQ별 BDD 판정.

- acceptance는 구조화 목록(id/format/scenario_type/given-when-then 또는
  checklist/verifies/verification)이 기본형이고, 구형 문자열은 읽을 때
  정규화해 호환을 유지하되 마이그레이션 안내(P2)를 낸다.
- 정책(POL)·지표(MET)·예외(EXC)·테스트(TEST) ID 연결을 req_check가 검사한다.
- BDD 신호(권한·상태 전이·업무 규칙·사용자 흐름 등)가 있는 개발 REQ만
  판정+근거를 기록하고, required면 범주(정상·예외·권한·경계·상태)마다
  시나리오 또는 해당 없음+이유가 있어야 한다(누락 P1).
"""
import importlib.util
import os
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


def scenario(ac_id, stype, verifies=None, verification=None):
    return {"id": ac_id, "format": "scenario", "scenario_type": stype,
            "given": "본인 주문이 존재한다", "when": "조회를 요청한다",
            "then": "200과 주문 상세를 반환한다",
            "verifies": ["POL-001"] if verifies is None else verifies,
            "verification": ["TEST-001"] if verification is None else verification}


def dev_req(**over):
    req = {
        "id": "REQ-001", "title": "주문 조회 API", "priority": "must",
        "requirement_kind": "development",
        "scope_out": ["배송 추적 조회 제외"],
        "policy_rules": [{"id": "POL-001", "text": "본인 주문만 조회 가능"}],
        "exceptions": [{"id": "EXC-001", "text": "타인 주문은 404"}],
        "tests": [{"id": "TEST-001", "path": "tests/test_order.py"}],
        "bdd": {"decision": "required",
                "rationale": "권한 경계가 틀리면 개인정보가 새므로 시나리오로 고정한다"},
        "acceptance": [
            scenario("AC-001", "normal"),
            scenario("AC-002", "exception", ["EXC-001"]),
            scenario("AC-003", "permission"),
            scenario("AC-004", "boundary"),
            scenario("AC-005", "state"),
        ],
    }
    req.update(over)
    return req


def seed(reqs, **over):
    base = {"problem": "주문 문의가 많다", "users": ["고객"],
            "scope_in": ["주문 조회"], "scope_out": ["배송 추적"],
            "nonfunctional": ["REQ-001: 응답 p95 300ms 이하, 개인정보 암호화"],
            "requirements": reqs}
    base.update(over)
    return base


def codes(findings, severity=None):
    return {f["code"] for f in findings
            if severity is None or f["severity"] == severity}


class SchemaNormalizeTest(unittest.TestCase):
    def test_legacy_string_acceptance_normalized(self):
        schema = load("_spec_schema")
        acs = schema.normalize_acceptance("201과 주문 ID 반환", "REQ-001")
        self.assertEqual(len(acs), 1)
        self.assertEqual(acs[0]["format"], "checklist")
        self.assertEqual(acs[0]["checklist"], ["201과 주문 ID 반환"])
        self.assertTrue(acs[0]["legacy"])
        self.assertTrue(acs[0]["id"].startswith("AC-"))

    def test_structured_acceptance_kept_and_defaults_filled(self):
        schema = load("_spec_schema")
        acs = schema.normalize_acceptance(
            [{"id": "AC-001", "given": "g", "when": "w", "then": "t",
              "scenario_type": "정상", "verifies": "POL-001",
              "verification": "TEST-001"}], "REQ-001")
        self.assertEqual(acs[0]["format"], "scenario")
        self.assertEqual(acs[0]["scenario_type"], "normal")
        self.assertEqual(acs[0]["verifies"], ["POL-001"])
        self.assertEqual(acs[0]["verification"], ["TEST-001"])
        self.assertFalse(acs[0]["legacy"])

    def test_policy_metric_exception_id_items_normalized(self):
        schema = load("_spec_schema")
        pol = schema.normalize_id_items(["본인만 조회"], "POL", "REQ-001")
        self.assertEqual(pol[0]["text"], "본인만 조회")
        self.assertTrue(pol[0]["id"].startswith("POL-"))
        met = schema.normalize_id_items(
            [{"id": "MET-001", "text": "문의율 월 10% 이하"}], "MET", "REQ-000")
        self.assertEqual(met[0]["id"], "MET-001")
        self.assertFalse(met[0]["legacy"])

    def test_acceptance_text_joins_scenario_parts(self):
        schema = load("_spec_schema")
        text = schema.acceptance_text(dev_req())
        self.assertIn("본인 주문이 존재한다", text)
        self.assertIn("200과 주문 상세", text)
        self.assertIn("AC-001", text)


class ReqCheckBddTest(unittest.TestCase):
    def setUp(self):
        self.req_check = load("req_check")

    def test_required_full_categories_pass(self):
        findings = self.req_check.check(seed([dev_req()]), "none")
        bad = codes(findings, "P1") | codes(findings, "P0")
        self.assertEqual(bad, set(), findings)

    def test_signal_req_without_decision_is_p1(self):
        req = dev_req()
        del req["bdd"]
        findings = self.req_check.check(seed([req]), "none")
        self.assertIn("bdd-decision-missing", codes(findings, "P1"))

    def test_no_signal_req_without_decision_ok(self):
        req = {"id": "REQ-009", "title": "헬스체크 엔드포인트",
               "priority": "should", "requirement_kind": "development",
               "scope_out": ["메트릭 수집 제외"],
               "exceptions": [{"id": "EXC-009", "text": "DB 다운 시 503"}],
               "acceptance": [{"id": "AC-009", "format": "checklist",
                               "checklist": ["정상 시 200 반환"],
                               "verifies": ["EXC-009"],
                               "verification": ["TEST-009"]}],
               "tests": [{"id": "TEST-009", "path": "tests/test_health.py"}]}
        findings = self.req_check.check(seed([req]), "none")
        self.assertNotIn("bdd-decision-missing", codes(findings))

    def test_decision_without_rationale_is_p1(self):
        req = dev_req(bdd={"decision": "recommended"})
        findings = self.req_check.check(seed([req]), "none")
        self.assertIn("bdd-rationale-missing", codes(findings, "P1"))

    def test_required_missing_category_is_p1(self):
        req = dev_req()
        req["acceptance"] = req["acceptance"][:2]  # 정상·예외만
        findings = self.req_check.check(seed([req]), "none")
        self.assertIn("bdd-category-missing", codes(findings, "P1"))
        msg = [f["message"] for f in findings
               if f["code"] == "bdd-category-missing"][0]
        for label in ("권한", "경계", "상태"):
            self.assertIn(label, msg)

    def test_category_not_applicable_with_reason_covers(self):
        req = dev_req()
        req["acceptance"] = req["acceptance"][:3]
        req["bdd"] = {"decision": "required", "rationale": "권한이 핵심이다",
                      "not_applicable_categories": [
                          {"category": "boundary", "reason": "수치 경계가 없는 조회다"},
                          {"category": "state", "reason": "상태 전이가 없는 읽기 전용이다"}]}
        findings = self.req_check.check(seed([req]), "none")
        self.assertNotIn("bdd-category-missing", codes(findings))

    def test_category_not_applicable_without_reason_still_missing(self):
        req = dev_req()
        req["acceptance"] = req["acceptance"][:3]
        req["bdd"] = {"decision": "required", "rationale": "권한이 핵심이다",
                      "not_applicable_categories": [
                          {"category": "boundary"},
                          {"category": "state", "reason": "읽기 전용"}]}
        findings = self.req_check.check(seed([req]), "none")
        self.assertIn("bdd-category-missing", codes(findings, "P1"))

    def test_simple_planning_path_defaults_decision(self):
        req = dev_req()
        del req["bdd"]
        findings = self.req_check.check(
            seed([req], interview={"planning_path": "simple"}), "none")
        self.assertNotIn("bdd-decision-missing", codes(findings))

    def test_dangling_verifies_and_verification_are_p1(self):
        req = dev_req()
        req["acceptance"][0] = scenario("AC-001", "normal",
                                        ["POL-999"], ["TEST-999"])
        findings = self.req_check.check(seed([req]), "none")
        self.assertIn("acceptance-verifies-dangling", codes(findings, "P1"))
        self.assertIn("acceptance-verification-dangling",
                      codes(findings, "P1"))

    def test_required_scenario_without_verification_is_p1(self):
        req = dev_req()
        req["acceptance"][0] = scenario("AC-001", "normal", ["POL-001"], [])
        findings = self.req_check.check(seed([req]), "none")
        self.assertIn("acceptance-verification-missing",
                      codes(findings, "P1"))

    def test_duplicate_ac_and_policy_ids_are_p1(self):
        req = dev_req()
        req["acceptance"][1] = scenario("AC-001", "exception", ["EXC-001"])
        req["policy_rules"] = [{"id": "POL-001", "text": "a"},
                               {"id": "POL-001", "text": "b"}]
        findings = self.req_check.check(seed([req]), "none")
        self.assertIn("acceptance-id-duplicate", codes(findings, "P1"))
        self.assertIn("policy-id-duplicate", codes(findings, "P1"))

    def test_malformed_scenario_is_p1(self):
        req = dev_req(bdd={"decision": "recommended",
                           "rationale": "흐름이 단순하다"},
                      acceptance=[{"id": "AC-001", "format": "scenario",
                                   "scenario_type": "normal",
                                   "given": "g", "when": "w"}])
        findings = self.req_check.check(seed([req]), "none")
        self.assertIn("acceptance-format", codes(findings, "P1"))

    def test_legacy_string_seed_compatible_with_migration_hint(self):
        req = {"id": "REQ-001", "title": "주문 생성 API", "priority": "must",
               "requirement_kind": "development",
               "scope_out": ["쿠폰 제외"],
               "exceptions": ["재고 부족 시 409"],
               "acceptance": "유효한 요청 시 201과 주문 ID 반환"}
        findings = self.req_check.check(seed([req]), "none")
        self.assertNotIn("acceptance-missing", codes(findings))
        self.assertIn("acceptance-legacy-format", codes(findings, "P2"))
        hint = [f for f in findings
                if f["code"] == "acceptance-legacy-format"][0]
        self.assertIn("마이그레이션", hint["recommendation"])


class RenderAndDashboardTest(unittest.TestCase):
    def test_srs_tasks_snapshot_carry_structured_ac_and_bdd(self):
        render = load("render_specs")
        s = seed([dev_req()])
        srs = render.render_srs(s)
        self.assertIn("AC-001", srs)
        self.assertIn("Given", srs)
        self.assertIn("POL-001", srs)
        self.assertIn("required", srs)
        tasks = render.render_tasks(s)
        self.assertIn("AC-001", tasks)
        self.assertIn("bdd", tasks)
        snap = render.render_snapshot(s, {"mode": "none"})
        self.assertIn("AC-001", snap)
        # 렌더된 tasks/snapshot YAML을 다시 읽을 수 있어야 한다
        guard = load("_yaml_guard")
        for text in (tasks, snap):
            with tempfile.NamedTemporaryFile(
                    "w", suffix=".yaml", delete=False,
                    encoding="utf-8") as fh:
                fh.write(text)
                path = fh.name
            try:
                data = guard.load_yaml_file(path)
            finally:
                os.unlink(path)
            key = "tasks" if "tasks:" in text else "requirements"
            self.assertEqual(data[key][0]["acceptance"][0]["id"], "AC-001")
            self.assertEqual(data[key][0]["bdd"]["decision"], "required")

    def test_legacy_string_renders_without_crash(self):
        render = load("render_specs")
        req = dev_req(acceptance="본인 주문만 조회 가능, 타인 주문은 404")
        srs = render.render_srs(seed([req]))
        self.assertIn("본인 주문만 조회 가능", srs)
        tasks = render.render_tasks(seed([req]))
        self.assertIn("본인 주문만 조회 가능", tasks)

    def test_dashboard_detail_shows_bdd_and_ac(self):
        pm = load("pm_report_template")
        item = dict(dev_req(), status="todo")
        brief = pm.brief(item)
        self.assertIn("required", str(brief.get("bdd")))
        self.assertIn("AC-001", str(brief.get("acceptance")))
        html = pm._req_detail_article(brief, {"REQ-001"}, {})
        self.assertIn("BDD", html)
        self.assertIn("권한 경계가 틀리면", html)
        self.assertIn("AC-001", html)
        self.assertIn("POL-001", html)

    def test_dashboard_legacy_string_still_shows(self):
        pm = load("pm_report_template")
        item = {"id": "REQ-001", "title": "주문 조회", "status": "todo",
                "acceptance": "본인 주문만 조회 가능",
                "policy_rules": ["본인만 조회"], "exceptions": ["타인 404"]}
        brief = pm.brief(item)
        self.assertIn("본인 주문만 조회 가능", str(brief["acceptance"]))
        html = pm._req_detail_article(brief, {"REQ-001"}, {})
        self.assertIn("본인 주문만 조회 가능", html)

    def test_reward_hack_reads_structured_acceptance_texts(self):
        reward = load("reward_hack_check")
        with tempfile.TemporaryDirectory() as tmp:
            with open(os.path.join(tmp, "spec-seed.yaml"), "w",
                      encoding="utf-8") as fh:
                fh.write(
                    "requirements:\n  - id: REQ-001\n    acceptance:\n"
                    "      - id: AC-001\n        format: scenario\n"
                    "        then: '인사말은 \"안녕하세요\"를 반환'\n")
            texts = reward.load_acceptance_texts(tmp)
        self.assertTrue(any("안녕하세요" in t for t in texts), texts)

    def test_example_seed_is_structured_and_clean(self):
        guard = load("_yaml_guard")
        req_check = load("req_check")
        data = guard.load_yaml_file(
            os.path.join(ROOT, "examples", "spec-seed.example.yaml"))
        for req in data["requirements"]:
            self.assertIsInstance(req["acceptance"], list, req["id"])
            self.assertTrue(req["acceptance"][0]["id"].startswith("AC-"))
        findings = req_check.check(data, "basic")
        bad = [f for f in findings if f["severity"] in ("P0", "P1")]
        self.assertEqual(bad, [], findings)


class DocsAndVersionTest(unittest.TestCase):
    def test_version_0100_everywhere(self):
        self.assertIn("버전 **0.11.0", read("README.md"))
        self.assertIn("버전: 0.11.0", read("SKILL.md"))
        self.assertIn('SKILL_VERSION = "0.11.0"',
                      read("scripts/render_harness.py"))
        changelog = read("CHANGELOG.md")
        self.assertIn("## 0.11.0", changelog)
        self.assertIn("AC 구조화 스키마 세대 교체", changelog)

    def test_create_doc_covers_bdd_decision_and_gwt(self):
        text = read("references/requirement-create.md")
        for token in ("bdd", "required", "recommended", "not_applicable",
                      "Given", "scenario_type", "verifies", "verification",
                      "POL-", "MET-", "EXC-", "간이", "마이그레이션"):
            self.assertIn(token, text, token)
        # 신호 점수 임계값·methodology.sdd 중복 기록은 넣지 않는다
        self.assertNotIn("methodology.sdd", text)
        self.assertNotIn("신호 2개 이상", text)

    def test_grill_doc_has_bdd_rebuttals(self):
        text = read("references/requirement-grill.md")
        self.assertIn("BDD", text)
        self.assertIn("not_applicable", text)
        self.assertIn("과한 BDD", text)


if __name__ == "__main__":
    unittest.main()
