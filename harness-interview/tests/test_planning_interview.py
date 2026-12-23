"""v0.9.6: 기획/개발 요구사항 구분과 기획자 인터뷰→개발 REQ 도출."""
import json
import os
os.environ.setdefault("PYTHONIOENCODING", "utf-8")
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPTS = os.path.join(ROOT, "scripts")
sys.path.insert(0, SCRIPTS)


def read(rel):
    with open(os.path.join(ROOT, rel), encoding="utf-8") as f:
        return f.read()


def run(script, *args):
    return subprocess.run(
        [sys.executable, os.path.join(SCRIPTS, script), *args],
        capture_output=True, text=True, encoding="utf-8")


BASE = (
    'project: demo\nproblem: "사용자가 주문 상태를 몰라 문의가 많다"\n'
    'users: ["고객", "운영자"]\nscope_in: ["주문 상태 안내"]\n'
    'scope_out: ["배송 추적"]\nsuccess_metrics: ["문의율 10% 이하"]\n'
    'nonfunctional: ["개인정보 암호화, 응답 p95 300ms 이하, 백업 일 1회, '
    '계약 버전 관리, 테스트 커버리지 80%"]\n'
    'infrastructure: {environment: "VM", observability: "로그", '
    'backup: "일 백업", cicd: "롤백 가능"}\n'
)


class PlanningInterviewDocsTest(unittest.TestCase):
    def test_create_starts_with_kind_selection_and_planning_interview(self):
        create = read("references/requirement-create.md")
        for needle in (
                "요구사항 종류부터 정한다", "기획 요구사항", "개발 요구사항",
                "기능·사용자 경험·정책 결정", "기술 구현·제약",
                "requirement_kind: planning",
                "requirement_kind: development",
                "문제 정의", "대상 사용자", "사용자 여정·시나리오",
                "핵심 가치와 성공 지표", "정책·예외 규칙", "화면·흐름",
                "우선순위와 범위 제외", "이해관계자 승인",
                "대표 질문", "선권고"):
            self.assertIn(needle, create, needle)


    def test_development_start_with_weak_planning_intent_asks_first(self):
        create = read("references/requirement-create.md")
        for needle in (
                "개발 요구사항으로 시작했더라도", "기획 의도",
                "왜 만드는지", "누구를 위한 것인지", "성공 기준",
                "바로 개발 인터뷰로 가지 말고",
                "전체 기획 인터뷰", "간이 기획 인터뷰",
                "대표 질문 2~3개", "아무것도 안 하고 가정으로 넘어가는 경로는 두지 않는다",
                "가정으로 기록하고 넘어가지 않는다",
                "둘 중 하나를 고르게"):
            self.assertIn(needle, create, needle)
        self.assertNotIn("사용자가 거절하면 기획 의도 부재를", create)
        grill = read("references/requirement-grill.md")
        for needle in ("기획 의도 부재", "왜 만드는지", "성공 기준",
                       "간이 기획 인터뷰", "가정으로 넘어간 공백"):
            self.assertIn(needle, grill, needle)
        skill = read("SKILL.md")
        self.assertIn("기획 의도가 없거나 약하면", skill)
        self.assertIn("간이 기획 인터뷰", skill)
        self.assertIn("가정으로 넘어가는 경로는 두지 않는다", skill)


    def test_spec_existence_branch_for_planning_interview(self):
        create = read("references/requirement-create.md")
        for needle in (
                "기존 스펙이 없는 경우", "기존 스펙이 있는 경우",
                "기획 의도는 스펙에서 읽고",
                "부족한 부분만 대표 질문으로 보완",
                "스펙을 기준으로 인터뷰해서 확장",
                "개발 요구사항으로 이어간다"):
            self.assertIn(needle, create, needle)
        spec = read("references/spec-interview.md")
        self.assertIn("기존 스펙이 있으면", spec)
        self.assertIn("부족한 부분만 대표 질문으로 보완", spec)
        for needle in (
                "기존 스펙이 있어도 기획 의도가 명확하지 않으면",
                "간이 인터뷰와 심층(전체 기획) 인터뷰 중 선택",
                "스펙에서 읽힌 부분은 다시 묻지 말고",
                "불명확한 부분만 질문",
                "선택지와 선권고"):
            self.assertIn(needle, create, needle)
        skill = read("SKILL.md")
        self.assertIn("기존 스펙이 있으면 기획 의도는 스펙에서 읽고", skill)
        self.assertIn("기존 스펙이 없으면", skill)
        self.assertIn("간이 인터뷰와 심층(전체 기획) 인터뷰 중 선택", skill)

    def test_planning_result_derives_approved_development_requirements(self):
        create = read("references/requirement-create.md")
        for needle in (
                "기획 항목마다", "개발 REQ 후보", "승인받아 등록",
                "source_requirements", "derived_from",
                "대응 개발 REQ가 없는 기획 항목",
                "근거 없는 개발 REQ"):
            self.assertIn(needle, create, needle)
        skill = read("SKILL.md")
        self.assertIn("기획 요구사항인지 개발 요구사항인지", skill)
        self.assertIn("source_requirements", skill)
        spec = read("references/spec-interview.md")
        self.assertIn("기획 요구사항", spec)
        self.assertIn("개발 요구사항", spec)

    def test_grill_checks_planning_development_links(self):
        grill = read("references/requirement-grill.md")
        for needle in (
                "기획-개발 연결", "대응 개발 REQ가 없는 기획 REQ",
                "근거 없는 개발 REQ", "source_requirements",
                "planning-without-development",
                "development-without-planning-basis"):
            self.assertIn(needle, grill, needle)


class PlanningRequirementCheckTest(unittest.TestCase):
    def findings(self, requirements):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "spec-seed.yaml")
            with open(path, "w", encoding="utf-8", newline="\n") as f:
                f.write(BASE + "requirements:\n" + requirements)
            result = run("req_check.py", path, "--json")
            self.assertTrue(result.stdout.strip(),
                            result.stdout + result.stderr)
            return json.loads(result.stdout)["findings"]

    def test_planning_without_development_and_ungrounded_development(self):
        findings = self.findings(
            '  - id: REQ-001\n    title: "주문 상태 안내 정책"\n'
            '    requirement_kind: planning\n    priority: must\n'
            '    acceptance: "고객 문의율 10% 이하"\n'
            '  - id: REQ-002\n    title: "주문 상태 조회 API"\n'
            '    requirement_kind: development\n    priority: must\n'
            '    acceptance: "상태 조회 응답 200"\n')
        by_code = {f["code"]: f for f in findings}
        self.assertIn("planning-without-development", by_code, findings)
        self.assertEqual(
            by_code["planning-without-development"]["req_id"], "REQ-001")
        self.assertIn("development-without-planning-basis", by_code,
                      findings)
        self.assertEqual(
            by_code["development-without-planning-basis"]["req_id"],
            "REQ-002")

    def test_linked_planning_and_development_pass_link_checks(self):
        findings = self.findings(
            '  - id: REQ-001\n    title: "주문 상태 안내 정책"\n'
            '    requirement_kind: 기획\n    priority: must\n'
            '    acceptance: "고객 문의율 10% 이하"\n'
            '  - id: REQ-002\n    title: "주문 상태 조회 API"\n'
            '    requirement_kind: 개발\n    priority: must\n'
            '    source_requirements: ["REQ-001"]\n'
            '    derived_from: "REQ-001"\n'
            '    acceptance: "상태 조회 응답 200"\n')
        codes = {f["code"] for f in findings}
        self.assertNotIn("planning-without-development", codes, findings)
        self.assertNotIn("development-without-planning-basis", codes,
                         findings)
        self.assertNotIn("requirement-kind-invalid", codes, findings)
        self.assertNotIn("source-requirements-invalid", codes, findings)

    def test_invalid_kind_and_source_are_reported(self):
        findings = self.findings(
            '  - id: REQ-001\n    title: "주문 상태 안내 정책"\n'
            '    requirement_kind: marketing\n    priority: must\n'
            '    acceptance: "고객 문의율 10% 이하"\n'
            '  - id: REQ-002\n    title: "주문 상태 조회 API"\n'
            '    requirement_kind: development\n    priority: must\n'
            '    source_requirements: ["REQ-999"]\n'
            '    acceptance: "상태 조회 응답 200"\n')
        codes = {f["code"] for f in findings}
        self.assertIn("requirement-kind-invalid", codes, findings)
        self.assertIn("source-requirements-invalid", codes, findings)

    def test_legacy_requirements_default_to_development_without_link_noise(self):
        findings = self.findings(
            '  - id: REQ-001\n    title: "주문 상태 조회 API"\n'
            '    priority: must\n    acceptance: "상태 조회 응답 200"\n')
        codes = {f["code"] for f in findings}
        self.assertNotIn("planning-without-development", codes, findings)
        self.assertNotIn("development-without-planning-basis", codes,
                         findings)
        self.assertNotIn("requirement-kind-invalid", codes, findings)


class PlanningRenderPropagationTest(unittest.TestCase):
    def test_kind_and_source_propagate_to_docs_tasks_snapshot_and_graph(self):
        import pm_report_template
        import render_specs

        seed = {
            "project": "demo", "problem": "p", "users": ["고객"],
            "scope_in": ["주문 상태"], "scope_out": [],
            "requirements": [
                {"id": "REQ-001", "title": "주문 상태 안내 정책",
                 "requirement_kind": "planning", "priority": "must",
                 "acceptance": "문의율 10% 이하"},
                {"id": "REQ-002", "title": "주문 상태 조회 API",
                 "requirement_kind": "development", "priority": "must",
                 "source_requirements": ["REQ-001"],
                 "derived_from": "REQ-001",
                 "acceptance": "상태 조회 응답 200"},
            ],
        }
        requirements = render_specs.render_requirements(seed)
        srs = render_specs.render_srs(seed)
        tasks = render_specs.render_tasks(seed)
        snapshot = render_specs.render_snapshot(seed, {"mode": "basic"})
        for text in (requirements, srs, tasks, snapshot):
            self.assertIn("planning", text)
            self.assertIn("development", text)
            self.assertIn("source_requirements", text)
            self.assertIn("REQ-001", text)

        items = [
            {"id": "REQ-001", "title": "정책", "status": "todo",
             "requirement_kind": "planning"},
            {"id": "REQ-002", "title": "API", "status": "todo",
             "requirement_kind": "development",
             "source_requirements": ["REQ-001"]},
        ]
        graph = pm_report_template.build_graph(items, {}, {})
        self.assertIn(
            {"source": "req:REQ-002", "target": "req:REQ-001",
             "kind": "derived"}, graph["edges"])
        nodes = {n["req_id"]: n for n in graph["nodes"]
                 if n["type"] == "req"}
        self.assertEqual(nodes["REQ-001"]["requirement_kind"], "planning")
        self.assertEqual(nodes["REQ-002"]["source_requirements"],
                         ["REQ-001"])


class Version096Test(unittest.TestCase):
    def test_version_synchronized(self):
        self.assertIn("0.11.0", read("README.md"))
        self.assertIn("버전: 0.11.0", read("SKILL.md"))
        self.assertIn('SKILL_VERSION = "0.11.0"',
                      read(os.path.join("scripts", "render_harness.py")))
        self.assertIn("## 0.9.6", read("CHANGELOG.md"))


if __name__ == "__main__":
    unittest.main()
