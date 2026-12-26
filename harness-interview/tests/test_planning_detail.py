"""v0.9.8 추가: 기획의도→개발 상세화 검토 필수 6건·권고 6건 반영.

약한 스펙(목적 "알림을 보낸다", 지표 "만족도 향상", 제외 "없음",
예외 없음, open_questions 잔존)이 req_check 게이트에서 P1로 막히는지,
새 필드(journey/policy_rules/approver/exceptions/planning_trace 등)가
렌더·대시보드까지 전파되는지, 문서 규칙이 명시됐는지 확인한다.
"""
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

PLANNING_OK = (
    '  - id: REQ-001\n    title: "주문 상태 안내 정책"\n'
    '    requirement_kind: planning\n    priority: must\n'
    '    priority_rationale: "문의 비용이 가장 크다"\n'
    '    purpose: "주문 상태 문의로 인한 운영 비용을 줄인다"\n'
    '    success_metrics: ["주문 상태 문의율 월 10% 이하"]\n'
    '    scope_out: ["배송 실시간 추적은 제외"]\n'
    '    journey: "주문 완료 → 상태 변경 알림 → 실패 시 재시도 → 취소 시 중단"\n'
    '    policy_rules: ["본인 주문만 조회, 운영자는 전체 조회"]\n'
    '    approver: "운영팀장"\n'
    '    acceptance: "주문 상태 문의율 월 10% 이하"\n'
)
DEV_OK = (
    '  - id: REQ-002\n    title: "주문 상태 알림 발송 API"\n'
    '    requirement_kind: development\n    priority: must\n'
    '    acceptance: "상태 변경 후 1분 이내 알림 발송, 실패 시 재시도 3회"\n'
    '    scope_out: ["배송 추적 알림 제외"]\n'
    '    exceptions: ["발송 실패 시 재시도 3회 후 운영자 알림", '
    '"중복 발송 방지 키 사용"]\n'
    '    planning_trace: "지표 문의율 10% 이하 → 수용 기준 1분 이내 알림"\n'
    '    source_requirements: ["REQ-001"]\n'
    '    success_goal: "상태 변경 알림을 빠짐없이 보낸다"\n'
    '    success_criteria: [{id: SC-001, text: "알림 누락 0건", verification: ["발송 로그 집계"], origin: user}]\n'
    '    derived_from: "REQ-001"\n'
)


def req_check(text):
    with tempfile.TemporaryDirectory() as tmp:
        path = os.path.join(tmp, "spec-seed.yaml")
        with open(path, "w", encoding="utf-8", newline="\n") as f:
            f.write(text)
        r = run("req_check.py", path, "--json")
        return r, json.loads(r.stdout)["findings"]


def codes(findings, severity=None):
    return {f["code"] for f in findings
            if severity is None or f["severity"] == severity}


class WeakSpecGateTest(unittest.TestCase):
    """검토 보고서 실측 사례: 약한 스펙이 게이트를 통과하면 안 된다."""

    WEAK = BASE + (
        'requirements:\n'
        '  - id: REQ-001\n    title: "알림 정책"\n'
        '    requirement_kind: planning\n    priority: must\n'
        '    purpose: "알림을 보낸다"\n'
        '    success_metrics: ["만족도 향상"]\n'
        '    scope_out: ["없음"]\n'
        '    acceptance: "알림이 간다"\n'
        '  - id: REQ-002\n    title: "알림 발송"\n'
        '    requirement_kind: development\n    priority: must\n'
        '    acceptance: "발송 후 1분 이내 도착"\n'
        '    scope_out: ["없음"]\n'
        '    source_requirements: ["REQ-001"]\n'
        'open_questions: ["정책 미정", "승인자 미정"]\n'
    )

    def test_weak_spec_blocked_with_p1(self):
        r, findings = req_check(self.WEAK)
        self.assertEqual(r.returncode, 1)
        p1 = codes(findings, "P1")
        # 필수 3: 측정 불가 성공 지표
        self.assertIn("planning-success-metrics-unmeasurable", p1)
        # 필수 2: 예외/오류 조건 없음
        self.assertIn("development-exceptions-missing", p1)
        # 필수 5: open_questions 잔존
        self.assertIn("open-questions-remaining", p1)

    def test_weak_spec_scope_out_none_and_approver_warned(self):
        _, findings = req_check(self.WEAK)
        p2 = codes(findings, "P2")
        # 필수 3: 제외 범위 "없음" 단독은 이유 요구
        self.assertIn("scope-out-none-without-reason", p2)
        # 필수 6: 승인자 없음
        self.assertIn("planning-approver-missing", p2)

    def test_strong_spec_has_no_new_findings(self):
        _, findings = req_check(
            BASE + "requirements:\n" + PLANNING_OK + DEV_OK +
            "open_questions: []\n")
        new_codes = {
            "planning-success-metrics-unmeasurable",
            "development-exceptions-missing", "open-questions-remaining",
            "scope-out-none-without-reason", "planning-approver-missing",
            "priority-missing", "depends-on-invalid", "depends-on-cycle",
            "planning-policy-rules-missing",
            "exceptions-none-without-reason"}
        self.assertEqual(codes(findings) & new_codes, set(), findings)


class NewFieldChecksTest(unittest.TestCase):
    def test_exceptions_none_with_reason_accepted_bare_none_warned(self):
        dev = DEV_OK.replace(
            '    exceptions: ["발송 실패 시 재시도 3회 후 운영자 알림", '
            '"중복 발송 방지 키 사용"]\n',
            '    exceptions: ["해당 없음 — 읽기 전용 조회라 실패 상태가 없다"]\n')
        _, findings = req_check(BASE + "requirements:\n" + PLANNING_OK + dev)
        self.assertNotIn("development-exceptions-missing", codes(findings))
        self.assertNotIn("exceptions-none-without-reason", codes(findings))
        bare = dev.replace(
            '["해당 없음 — 읽기 전용 조회라 실패 상태가 없다"]', '["없음"]')
        _, findings = req_check(BASE + "requirements:\n" + PLANNING_OK + bare)
        self.assertIn("exceptions-none-without-reason", codes(findings, "P2"))

    def test_per_req_open_questions_block(self):
        dev = DEV_OK + '    open_questions: ["재시도 간격 미정"]\n'
        _, findings = req_check(BASE + "requirements:\n" + PLANNING_OK + dev)
        self.assertIn("open-questions-remaining", codes(findings, "P1"))

    def test_priority_missing_p2(self):
        dev = DEV_OK.replace("    priority: must\n", "")
        _, findings = req_check(BASE + "requirements:\n" + PLANNING_OK + dev)
        self.assertIn("priority-missing", codes(findings, "P2"))

    def test_depends_on_integrity_and_cycle(self):
        dev = DEV_OK + '    depends_on: ["REQ-999"]\n'
        _, findings = req_check(BASE + "requirements:\n" + PLANNING_OK + dev)
        self.assertIn("depends-on-invalid", codes(findings, "P1"))
        cyclic = (BASE + "requirements:\n" + PLANNING_OK +
                  DEV_OK + '    depends_on: ["REQ-003"]\n'
                  '  - id: REQ-003\n    title: "알림 이력 조회"\n'
                  '    requirement_kind: development\n    priority: should\n'
                  '    acceptance: "이력 30일 보관, 조회 응답 1초 이내"\n'
                  '    scope_out: ["통계 화면 제외"]\n'
                  '    exceptions: ["권한 없음은 404"]\n'
                  '    source_requirements: ["REQ-001"]\n'
                  '    depends_on: ["REQ-002"]\n')
        _, findings = req_check(cyclic)
        self.assertIn("depends-on-cycle", codes(findings, "P1"))

    def test_policy_signal_without_policy_rules_warned(self):
        planning = PLANNING_OK.replace(
            '    policy_rules: ["본인 주문만 조회, 운영자는 전체 조회"]\n', "")
        planning = planning.replace(
            'purpose: "주문 상태 문의로 인한 운영 비용을 줄인다"',
            'purpose: "권한 정책에 따라 주문 상태를 안내한다"')
        _, findings = req_check(
            BASE + "requirements:\n" + planning + DEV_OK)
        self.assertIn("planning-policy-rules-missing", codes(findings, "P2"))


class PropagationTest(unittest.TestCase):
    def render(self, text):
        text += ("interview:\n  ambiguity: 0.1\n  clarity: {problem: 0.9, "
                 "users: 0.9, scope: 0.9, functional: 0.9, "
                 "nonfunctional: 0.9, architecture: 0.9, "
                 "infrastructure: 0.9, acceptance: 0.9}\n")
        tmp = tempfile.mkdtemp()
        seed = os.path.join(tmp, "spec-seed.yaml")
        with open(seed, "w", encoding="utf-8", newline="\n") as f:
            f.write(text)
        r = run("render_specs.py", seed, "--project-dir", tmp, "--tasks")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        out = {}
        for rel in ("docs/srs.md", "tasks.yaml",
                    ".harness/spec-snapshot.yaml"):
            with open(os.path.join(tmp, rel), encoding="utf-8") as f:
                out[rel] = f.read()
        return tmp, out

    def test_new_fields_propagate_to_srs_tasks_snapshot(self):
        _, out = self.render(BASE + "requirements:\n" + PLANNING_OK + DEV_OK)
        for needle in ("여정", "정책 규칙", "승인자", "운영팀장",
                       "예외/오류 조건", "기획 대응", "우선순위 근거"):
            self.assertIn(needle, out["docs/srs.md"], needle)
        # 기획 REQ는 구현 원장에 들어가지 않는다 (생애주기 분리).
        # 기획 필드는 SRS·스냅샷에, 개발 REQ 필드만 원장에 남는다.
        self.assertNotIn("journey", out["tasks.yaml"])
        for field in ("exceptions", "planning_trace"):
            self.assertIn(field, out["tasks.yaml"], field)
        for field in ("journey", "policy_rules", "approver", "exceptions",
                      "planning_trace", "priority_rationale"):
            self.assertIn(field, out[".harness/spec-snapshot.yaml"], field)

    def test_dashboard_detail_shows_new_fields(self):
        tmp, _ = self.render(BASE + "requirements:\n" + PLANNING_OK + DEV_OK)
        template = read("scripts/pm_report_template.py")
        script_text = template.replace("__PM_MODE__", "basic").replace(
            "__PM_CONFIG_JSON__",
            json.dumps({"mode": "basic",
                        "report_path": "docs/pm-report.md",
                        "overdue_warn_days": 3}))
        script = os.path.join(tmp, "pm_report.py")
        with open(script, "w", encoding="utf-8", newline="\n") as f:
            f.write(script_text)
        r = subprocess.run(
            [sys.executable, script, "--project-dir", tmp,
             "--today", "2026-12-17", "--html"],
            capture_output=True, text=True, encoding="utf-8", cwd=tmp)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        with open(os.path.join(tmp, "docs", "pm-dashboard.html"),
                  encoding="utf-8") as f:
            html = f.read()
        for needle in ("여정", "정책 규칙", "승인자", "예외/오류 조건",
                       "기획 대응", "운영팀장"):
            self.assertIn(needle, html, needle)


class DocsRuleTest(unittest.TestCase):
    def test_create_doc_rules(self):
        create = read("references/requirement-create.md")
        for needle in (
                # 필수 1·6: 기록 필드
                "`journey`", "`policy_rules`", "`approver`",
                # 필수 2: 예외 필드
                "`exceptions`", "해당 없음 + 이유",
                # 필수 4: 간이 인터뷰 경량 RFP 원칙
                "경량 RFP",
                # 권고 7: 대응 기록
                "`planning_trace`",
                # 권고 8: 우선순위 근거
                "`priority_rationale`",
                # 권고 10: 순서 명시
                "기획 인터뷰 → 개발 후보 번역 → 여섯 관점",
                "기획 외 5개",
                # 권고 11: 판정 체크리스트·인용 기록
                "의도 명확성 판정", "항목: 스펙 위치",
                # 필수 5: 열린 질문 게이트
                "open_questions",
        ):
            self.assertIn(needle, create, needle)

    def test_grill_and_perspective_docs(self):
        grill = read("references/requirement-grill.md")
        for needle in ("이 가정이 틀리면 무엇이 무너지는가",  # 권고 12
                       "예외/오류 조건", "승인자"):
            self.assertIn(needle, grill, needle)
        persp = read("references/perspective-expansion.md")
        for needle in ("검증 시점", "기획 인터뷰로 대체"):  # 권고 12·10
            self.assertIn(needle, persp, needle)

    def test_example_seed_shows_new_fields_and_nonfunctional_practice(self):
        example = read("examples/spec-seed.example.yaml")
        for needle in ("journey", "policy_rules", "approver", "exceptions",
                       "planning_trace", "SRS-001:"):
            self.assertIn(needle, example, needle)

    def test_example_seed_req_check_clean_of_new_p1(self):
        r = run("req_check.py",
                os.path.join(ROOT, "examples", "spec-seed.example.yaml"),
                "--json")
        findings = json.loads(r.stdout)["findings"]
        self.assertEqual(codes(findings, "P1"), set(), findings)
        self.assertEqual(codes(findings, "P0"), set(), findings)


if __name__ == "__main__":
    unittest.main()
