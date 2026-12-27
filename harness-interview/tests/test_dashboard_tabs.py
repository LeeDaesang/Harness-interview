"""대시보드 탭 구조(개요/요구사항/데이터베이스/검증/변경이력/에이전트) + 권고 5건.

기록이 없는 탭은 버튼·패널을 만들지 않는다: 데이터베이스(DB 없음),
에이전트(실행 이벤트 없음), 검증(verify/게이트/리워드 해킹 기록과
요구사항 전부 없음), 변경이력(스냅샷 대비 추가/삭제/변경 없음).
개요(진척율 통합)/요구사항은 항상 표시하고, 기록이 생겨 다시 생성하면
(서버 모드는 새로고침하면) 해당 탭이 다시 나타난다.

디자인 규칙(무채색 90% + 강조색 1개, 그라데이션/이모지/과한 둥근 모서리/
두꺼운 그림자 금지, tabular-nums, 요약 숫자 3~4개, Empty/Skeleton/truncate)과
기존 보장(이스케이프, 외부 참조 0, 경로 탈출 거부, CLI/JSON 호환)을 고정한다.
생성 대시보드는 외부 참조 없는 단일 HTML이므로 React/Tailwind CDN 없이
같은 시각 언어를 인라인 CSS/JS로 구현한다.
"""
import json
import os
import re
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPTS = os.path.join(ROOT, "scripts")


def read(rel):
    with open(os.path.join(ROOT, rel), encoding="utf-8") as f:
        return f.read()


SPEC = """project: 샘플 프로젝트
pm:
  mode: basic
requirements:
  - id: REQ-001
    title: "주문 생성 API"
    priority: must
    owner: alice
    due: "2026-12-10"
    milestone: M1
    status: done
    acceptance: "유효한 요청 시 201 반환"
    links: {doc: "docs/adr/0001-order.md", pr: "https://github.com/example-org/example-repo/pull/12"}
    tdd_evidence: "red 실패 로그 후 green 통과"
    verify: "verify.sh"
  - id: REQ-002
    title: "주문 조회 API — 아주 긴 제목이라 말줄임이 필요한 요구사항 이름입니다"
    priority: should
    owner: alice
    due: "2026-12-18"
    milestone: M1
    status: in-progress
    acceptance: "본인 주문만 조회 가능"
    links: {pr: "https://github.com/example-org/example-repo/pull/13"}
  - id: REQ-003
    title: "결제 연동"
    priority: must
    owner: bob
    due: "2026-12-20"
    milestone: M2
    status: blocked
    blocked_since: "2026-12-11"
  - id: REQ-004
    title: "취소 처리"
    priority: could
    due: "2026-12-01"
    milestone: M2
    status: todo
    links: {doc: "javascript:alert(1)"}
"""

TASKS = """tasks:
  - id: REQ-001
    status: done
  - id: REQ-002
    status: in-progress
  - id: REQ-003
    status: blocked
  - id: REQ-004
    status: todo
"""

TRACE = """requirements:
  - id: REQ-001
    design: docs/adr/0001-order.md
    code: [src/order.py]
    tests: [tests/test_order.py]
  - id: REQ-002
    code: [src/query.py]
    tests: []
"""

HARNESS_SEED = """project:
  name: 샘플 프로젝트
verification:
  tdd: required
"""

SNAPSHOT = """requirements:
  - id: REQ-001
    title: "주문 생성 (구 제목)"
    priority: must
    owner: alice
    due: "2026-12-10"
    milestone: M1
    status: in-progress
  - id: REQ-009
    title: "삭제된 요구사항"
    priority: could
    status: todo
"""


class DashboardV160Test(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.proj = self.tmp.name
        # 템플릿에 pm 결정을 내장해 생성 스크립트와 같은 형태로 만든다
        template = read("scripts/pm_report_template.py")
        script = template.replace("__PM_MODE__", "basic").replace(
            "__PM_CONFIG_JSON__",
            json.dumps({"mode": "basic", "report_path": "docs/pm-report.md",
                        "overdue_warn_days": 3}))
        self.script = os.path.join(self.proj, "pm_report.py")
        with open(self.script, "w", encoding="utf-8", newline="\n") as f:
            f.write(script)

    def tearDown(self):
        self.tmp.cleanup()

    def write(self, rel, text):
        path = os.path.join(self.proj, rel)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8", newline="\n") as f:
            f.write(text)

    def write_sample(self):
        self.write("spec-seed.yaml", SPEC)
        self.write("tasks.yaml", TASKS)
        self.write("traceability.yaml", TRACE)
        self.write("harness-seed.yaml", HARNESS_SEED)
        self.write(".harness/spec-snapshot.yaml", SNAPSHOT)

    def pm(self, *extra):
        return subprocess.run(
            [sys.executable, self.script, "--project-dir", self.proj,
             "--today", "2026-12-16", *extra],
            capture_output=True, text=True, encoding="utf-8", cwd=self.proj)

    def generate(self):
        r = self.pm("--html")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        with open(os.path.join(self.proj, "docs", "pm-dashboard.html"),
                  encoding="utf-8") as f:
            return f.read()

    def dashboard(self):
        # 샘플: 요구사항+스냅샷 변경 있음, 실행/verify 기록 없음
        # → 개요/요구사항/검증(관계 그래프)/변경이력만 표시된다.
        self.write_sample()
        return self.generate()

    def dashboard_with_all_records(self):
        self.write_sample()
        self.write(".harness/last-verify.json", json.dumps({
            "finished_at": "2026-12-15T10:00:00+09:00",
            "result": "passed", "commit": "abcdef1234567890"}))
        self.write("reports/execution-events.jsonl", json.dumps({
            "ts": "2026-12-15T10:00:00+09:00", "run_id": "r1",
            "agent_role": "implementer", "agent_label": "구현 에이전트",
            "task_id": "REQ-001", "req_id": "REQ-001",
            "event": "task_started", "status": "running",
            "message": "작업 시작"}, ensure_ascii=False) + "\n")
        return self.generate()

    def tab_keys(self, body):
        return re.findall(r'id="tab-([a-z]+)"', body)

    def test_tabs_structure_keyboard_default_overview(self):
        # DB 기록이 없으면 데이터베이스 탭만 숨겨진다
        body = self.dashboard_with_all_records()
        self.assertEqual(self.tab_keys(body),
                         ["overview", "requirements", "verification",
                          "changes", "agents"])
        self.assertIn('role="tablist"', body)
        for label in ("개요", "요구사항", "검증", "변경이력", "에이전트"):
            self.assertIn(f">{label}<", body, label)
        for old in ("개발", "PM", "품질", "변경 이력", "실행", "진척율", "그래프"):
            self.assertNotIn(f">{old}<", body, old)
        self.assertEqual(body.count('class="tab" role="tab"'), 5)
        self.assertEqual(body.count('role="tabpanel" aria-labelledby'), 5)
        # 기본 개요만 보이고 나머지는 hidden
        self.assertIn('id="panel-overview" role="tabpanel" aria-labelledby="tab-overview">', body)
        for panel in ("requirements", "verification", "changes", "agents"):
            self.assertIn(f'id="panel-{panel}" role="tabpanel" aria-labelledby="tab-{panel}" hidden', body)
        # 키보드 접근: 화살표/Home/End 이동 + aria 연결
        for marker in ("ArrowRight", "ArrowLeft", "aria-selected",
                       "aria-controls", "tabindex"):
            self.assertIn(marker, body, marker)

    def test_overview_today_and_requirements_filter_links(self):
        body = self.dashboard()
        # 담당자 필터와 행의 data-owner
        self.assertIn('id="owner-filter"', body)
        self.assertIn('<option value="alice">alice</option>', body)
        self.assertIn('<option value="bob">bob</option>', body)
        self.assertIn('data-owner="alice"', body)
        # 오늘 할 일: 기한 초과(REQ-004)·임박(REQ-002)·차단(REQ-003) 강조
        self.assertIn("오늘 할 일", body)
        overview = body.split('id="panel-overview"', 1)[1].split(
            'id="panel-requirements"', 1)[0]
        for label in ("현재 진행 단계", "요구사항 구현 진척율",
                      "에이전트 상태"):
            self.assertIn(label, overview, label)
        for rid in ("REQ-002", "REQ-003", "REQ-004"):
            self.assertIn(rid, overview)
        self.assertIn("기한 임박", overview)
        self.assertIn("차단됨", overview)
        reqs = body.split('id="panel-requirements"', 1)[1].split(
            'id="panel-verification"', 1)[0]
        for rid in ("REQ-001", "REQ-002", "REQ-003", "REQ-004"):
            self.assertIn(rid, reqs)
        # REQ 행 링크: 데이터에 있을 때만, 위험한 스킴은 버린다
        self.assertIn('href="docs/adr/0001-order.md"', body)
        self.assertIn('href="https://github.com/example-org/example-repo/pull/12"',
                      body)
        self.assertNotIn("javascript:", body)

    def test_overview_merged_progress_status_owner_milestone_blocked(self):
        body = self.dashboard()
        pm = body.split('id="panel-overview"', 1)[1].split(
            'id="panel-requirements"', 1)[0]
        self.assertEqual(pm.count("요구사항 구현 진척율"), 1)
        self.assertNotIn("<h2>완료율</h2>", pm)
        for label in ("상태별 건수", "담당자별", "마일스톤", "차단 현황"):
            self.assertIn(label, pm, label)
        # M1: 가중 전체 5(must3+should2), 완료 3, 남은 가중치 2, 잔여 2일(12-18)
        self.assertIn("남은 가중치", pm)
        self.assertIn("잔여", pm)
        self.assertRegex(pm, r"M1.*?2일", )
        # 차단 기간: 2026-12-11부터 기준일 12-16까지 5일째
        self.assertIn("5일째", pm)
        self.assertIn("2026-12-11", pm)

    def test_verification_tab_verification_state(self):
        # verify 기록(last-verify)이 있어야 검증 탭이 나타난다
        self.write_sample()
        self.write(".harness/last-verify.json", json.dumps({
            "finished_at": "2026-12-15T10:00:00+09:00",
            "result": "passed", "commit": "abcdef1234567890"}))
        body = self.generate()
        q = body.split('id="panel-verification"', 1)[1].split(
            'id="panel-changes"', 1)[0]
        for label in ("verify 결과", "게이트", "리워드 해킹 검사",
                      "수용 기준", "테스트 연결", "TDD 증거"):
            self.assertIn(label, q)
        self.assertIn("required", q)  # harness-seed verification.tdd 반영
        # REQ-001은 전부 있음, REQ-003은 전부 없음으로 구분 표시
        row1 = q.split("REQ-001", 1)[1].split("</tr>", 1)[0]
        self.assertIn("있음", row1)
        self.assertNotIn("없음", row1)
        row3 = q.split("REQ-003", 1)[1].split("</tr>", 1)[0]
        self.assertIn("없음", row3)

    def test_changes_tab_recent_summary(self):
        body = self.dashboard()
        ch = body.split('id="panel-changes"', 1)[1]
        self.assertIn("최근 변경", ch)
        self.assertIn("추가 3건", ch)   # REQ-002/003/004
        self.assertIn("삭제 1건", ch)   # REQ-009
        self.assertIn("변경 1건", ch)   # REQ-001 제목·상태
        self.assertIn("REQ-009", ch)


    def test_verification_records_from_events_and_last_verify(self):
        self.write_sample()
        self.write(".harness/last-verify.json", json.dumps({
            "finished_at": "2026-12-15T10:00:00+09:00",
            "result": "passed", "commit": "abcdef1234567890"}))
        events = [
            {"ts": "2026-12-15T10:00:00+09:00", "run_id": "r1",
             "agent_role": "verify", "agent_label": "verify",
             "task_id": "REQ-001", "req_id": "REQ-001",
             "event": "verify_finished", "status": "passed",
             "message": "verify 통과"},
            {"ts": "2026-12-15T10:01:00+09:00", "run_id": "r1",
             "agent_role": "gate", "agent_label": "게이트 검사",
             "task_id": "REQ-002", "req_id": "REQ-002",
             "event": "gate_failed", "status": "failed",
             "message": "리워드 해킹 P1 감지 — 사람 승인 필요"},
            {"ts": "2026-12-15T10:02:00+09:00", "run_id": "r1",
             "agent_role": "implementer",
             "agent_label": "구현 에이전트",
             "task_id": "REQ-002", "req_id": "REQ-002",
             "event": "task_started", "status": "running",
             "message": "작업 시작"},
        ]
        self.write("reports/execution-events.jsonl",
                   "\n".join(json.dumps(e, ensure_ascii=False)
                             for e in events) + "\n")
        r = self.pm("--html")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        with open(os.path.join(self.proj, "docs", "pm-dashboard.html"),
                  encoding="utf-8") as f:
            body = f.read()
        q = body.split('id="panel-verification"', 1)[1].split(
            'id="panel-changes"', 1)[0]
        self.assertIn("verify 통과", q)
        self.assertIn("2026-12-15", q)
        self.assertIn("게이트", q)
        self.assertIn("리워드 해킹 P1 감지", q)
        agents = body.split('id="panel-agents"', 1)[1]
        for label in ("에이전트별 상태", "맡은 요구사항", "마지막 이벤트",
                      "구현 에이전트", "작업 중", "REQ-002"):
            self.assertIn(label, agents, label)

    def test_no_record_tabs_are_hidden_not_empty(self):
        # 샘플은 요구사항·스냅샷 변경만 있고 실행/verify 기록이 없다
        body = self.dashboard()
        self.assertEqual(self.tab_keys(body),
                         ["overview", "requirements", "verification",
                          "changes"])
        for key in ("database", "agents"):
            self.assertNotIn(f'id="tab-{key}"', body, key)
            self.assertNotIn(f'id="panel-{key}"', body, key)
        # 개요의 에이전트 상태 요약은 그대로 '기록 없음'으로 남는다
        overview = body.split('id="panel-overview"', 1)[1].split(
            'id="panel-requirements"', 1)[0]
        self.assertIn("기록 없음", overview)

    def test_each_record_tab_appears_with_its_record(self):
        minimal = ("project: 샘플\nrequirements:\n"
                   "  - id: REQ-001\n    title: 주문 생성\n"
                   "    status: todo\n")
        # 실행 이벤트만 있으면 에이전트만 나타나고 검증·변경이력은 숨김
        self.write("spec-seed.yaml", minimal)
        self.write("reports/execution-events.jsonl", json.dumps({
            "ts": "2026-12-15T10:00:00+09:00", "run_id": "r1",
            "agent_role": "implementer", "agent_label": "구현 에이전트",
            "task_id": "REQ-001", "req_id": "REQ-001",
            "event": "task_started", "status": "running",
            "message": "작업 시작"}, ensure_ascii=False) + "\n")
        body = self.generate()
        self.assertEqual(self.tab_keys(body),
                         ["overview", "requirements", "verification",
                          "agents"])

    def test_verification_tab_appears_with_any_record_kind(self):
        minimal = ("project: 샘플\nrequirements:\n"
                   "  - id: REQ-001\n    title: 주문 생성\n"
                   "    status: todo\n")
        cases = {
            "last-verify": None,  # 아래에서 파일로 기록
            "verify-event": {"agent_role": "verify",
                             "event": "verify_finished",
                             "status": "passed", "message": "verify 통과"},
            "gate-event": {"agent_role": "gate", "event": "gate_failed",
                           "status": "failed", "message": "게이트 실패"},
            "reward-event": {"agent_role": "implementer",
                             "event": "task_finished", "status": "failed",
                             "message": "리워드 해킹 P1 감지"},
        }
        for name, event in cases.items():
            with self.subTest(name=name):
                self.write("spec-seed.yaml", minimal)
                for rel in (".harness/last-verify.json",
                            "reports/execution-events.jsonl",
                            ".harness/spec-snapshot.yaml"):
                    path = os.path.join(self.proj, rel)
                    if os.path.exists(path):
                        os.remove(path)
                if event is None:
                    self.write(".harness/last-verify.json", json.dumps({
                        "finished_at": "2026-12-15T10:00:00+09:00",
                        "result": "passed"}))
                else:
                    self.write("reports/execution-events.jsonl",
                               json.dumps({
                                   "ts": "2026-12-15T10:00:00+09:00",
                                   "run_id": "r1", "agent_label": "기록",
                                   "task_id": "REQ-001",
                                   "req_id": "REQ-001", **event},
                                   ensure_ascii=False) + "\n")
                body = self.generate()
                self.assertIn('id="tab-verification"', body, name)
                self.assertIn('id="panel-verification"', body, name)
                # last-verify만으로는 에이전트 탭이 나타나지 않는다
                if event is None:
                    self.assertNotIn('id="tab-agents"', body)

    def test_changes_tab_hidden_without_snapshot_diff(self):
        minimal = ("project: 샘플\nrequirements:\n"
                   "  - id: REQ-001\n    title: 주문 생성\n"
                   "    status: todo\n")
        self.write("spec-seed.yaml", minimal)
        # 스냅샷이 없으면 변경이력 탭 없음
        body = self.generate()
        self.assertNotIn('id="tab-changes"', body)
        self.assertNotIn('id="panel-changes"', body)
        # 스냅샷과 현재가 같아도(변경 없음) 탭 없음
        self.write(".harness/spec-snapshot.yaml",
                   "requirements:\n  - id: REQ-001\n"
                   "    title: 주문 생성\n    status: todo\n")
        body = self.generate()
        self.assertNotIn('id="tab-changes"', body)
        self.assertNotIn('id="panel-changes"', body)
        # 실제 변경이 생기면 다시 나타난다
        self.write("spec-seed.yaml",
                   minimal.replace("주문 생성", "주문 생성 API"))
        body = self.generate()
        self.assertIn('id="tab-changes"', body)
        self.assertIn('id="panel-changes"', body)

    def test_verification_graph_section_hidden_without_requirements(self):
        # 요구사항이 없어도 다른 기록이 있으면 그 탭들은 남는다
        self.write(".harness/spec-snapshot.yaml",
                   "requirements:\n  - id: REQ-009\n"
                   "    title: 삭제된 요구사항\n    status: todo\n")
        self.write(".harness/last-verify.json", json.dumps({
            "finished_at": "2026-12-15T10:00:00+09:00",
            "result": "passed"}))
        self.write("reports/execution-events.jsonl", json.dumps({
            "ts": "2026-12-15T10:00:00+09:00", "run_id": "r1",
            "agent_role": "implementer", "agent_label": "구현 에이전트",
            "event": "task_started", "status": "running",
            "message": "작업 시작"}, ensure_ascii=False) + "\n")
        body = self.generate()
        self.assertEqual(self.tab_keys(body),
                         ["overview", "requirements", "verification",
                          "changes", "agents"])
        self.assertNotIn('id="panel-graph"', body)
        self.assertNotIn("관계 그래프", body)

    def test_design_rules_static(self):
        body = self.dashboard()
        self.assertIn("tabular-nums", body)
        self.assertIn("--accent:", body)          # 강조색 1개 변수
        self.assertNotIn("gradient", body)        # 그라데이션 금지
        self.assertNotIn("box-shadow", body)      # 두꺼운 그림자 금지
        self.assertNotIn("999px", body)           # 과한 둥근 모서리 금지
        for radius in re.findall(r"border-radius:(\d+)px", body):
            self.assertLessEqual(int(radius), 8)
        # 이모지 없음 (제목·라벨 앞 포함)
        self.assertIsNone(re.search(
            r"[\U0001F300-\U0001FAFF☀-➿]", body))
        # 상단 요약 숫자 최대 4개
        self.assertLessEqual(body.count('class="kpi"'), 4)
        self.assertGreaterEqual(body.count('class="kpi"'), 3)
        # Empty / Skeleton / truncate
        self.assertIn("empty-state", body)
        self.assertIn("skeleton", body)
        self.assertIn("text-overflow:ellipsis", body)
        self.assertIn('class="truncate"', body)
        # 아이콘은 인라인 SVG 선 굵기 1.5 통일
        if "<svg" in body:
            self.assertIn('stroke-width="1.5"', body)
        # 외부 참조 0 (사용자 데이터의 PR 링크 href는 예외)
        for marker in ("src=", "<link", "@import", "url(http", "url(//"):
            self.assertNotIn(marker, body, marker)

    def test_empty_dashboard_states(self):
        r = self.pm("--html")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        with open(os.path.join(self.proj, "docs", "pm-dashboard.html"),
                  encoding="utf-8") as f:
            body = f.read()
        self.assertIn("구현 0건", body)
        self.assertGreaterEqual(body.count("empty-state"), 4)
        self.assertIn('role="tablist"', body)
        # 기록이 전혀 없으면 항상 표시하는 2탭만 남는다
        self.assertEqual(self.tab_keys(body),
                         ["overview", "requirements"])
        for key in ("database", "verification", "changes", "agents"):
            self.assertNotIn(f'id="panel-{key}"', body, key)

    def test_live_polling_anchor_without_agents_tab(self):
        # 서버 모드에서 에이전트 탭이 숨겨져도 개요 요약 polling은
        # 유지되고, 정적 파일에는 polling 앵커가 없다.
        import datetime
        import importlib.util
        spec = importlib.util.spec_from_file_location(
            "pm_report_template",
            os.path.join(SCRIPTS, "pm_report_template.py"))
        pm = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(pm)
        report = pm.build_report([], datetime.date(2026, 12, 16), 3,
                                 [], [])
        report.update({"project": "샘플", "generated_at": "2026-12-16",
                       "items": [], "today": "2026-12-16",
                       "pm_mode": "basic", "overdue_warn_days": 3,
                       "sources": [], "warnings": [], "changes": None})
        live = pm.render_html(report, live=True)
        self.assertNotIn('id="tab-agents"', live)
        self.assertEqual(live.count('id="execution-root"'), 1)
        self.assertIn('id="execution-root" data-live="1"', live)
        self.assertIn('id="agent-status-list"', live)
        static = pm.render_html(report)
        self.assertNotIn('id="execution-root"', static)
        # 숨긴 탭을 가리키는 해시는 무시하고 개요에 머문다
        self.assertIn("if(initial){activate(initial,false);}", live)

    def test_json_backward_compat_and_new_fields(self):
        self.write_sample()
        r = self.pm("--json")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        report = json.loads(r.stdout)
        # 기존 키 유지
        for key in ("total", "by_status", "by_owner", "by_milestone",
                    "completion", "overdue", "due_soon", "blocked",
                    "owner_missing", "due_missing", "traceability",
                    "items", "today", "pm_mode"):
            self.assertIn(key, report, key)
        self.assertEqual(report["total"], 4)
        # 신규: 마일스톤 남은 가중치·잔여 일수, 차단 기간, 품질 집계
        m1 = report["by_milestone"]["M1"]
        self.assertEqual(m1["remaining_weight"], 2)
        self.assertEqual(m1["days_left"], 2)
        blocked = report["blocked"][0]
        self.assertEqual(blocked["blocked_since"], "2026-12-11")
        self.assertEqual(blocked["blocked_days"], 5)
        quality = {q["id"]: q for q in report["quality"]["items"]}
        self.assertTrue(quality["REQ-001"]["acceptance"])
        self.assertTrue(quality["REQ-001"]["tests_linked"])
        self.assertTrue(quality["REQ-001"]["tdd_evidence"])
        self.assertFalse(quality["REQ-003"]["acceptance"])
        self.assertEqual(report["quality"]["tdd_mode"], "required")

    def test_overview_ux_progress_panel(self):
        # UX 기록이 있으면 개요에 진행 현황 패널이 보인다.
        self.write_sample()
        with open(os.path.join(self.proj, "spec-seed.yaml"),
                  encoding="utf-8") as f:
            spec = f.read()
        spec += (
            "interview:\n  ux_depth: detailed\n"
            "  ux_design_skill_name: ui-ux-pro-max\n"
            "perspective_reviews:\n"
            "  - perspective: design\n    status: reviewed\n"
            "    depth: detailed\n    skill: ui-ux-pro-max\n"
            "    requirements: [\"REQ-001\", \"REQ-002\"]\n"
            "    ux_answers: {flow: \"목록에서 상세로 이동\", "
            "states: \"빈 화면·오류·로딩·권한 없음\", "
            "device: \"모바일·데스크톱 반응형\"}\n")
        self.write("spec-seed.yaml", spec)
        body = self.generate()
        overview = body.split('id="panel-overview"', 1)[1].split(
            'id="panel-requirements"', 1)[0]
        for label in ("UX 진행 현황", "상세 UX", "화면 흐름",
                      "상태 화면", "기기 대응", "접근성",
                      "연결 요구사항 2건", "ui-ux-pro-max"):
            self.assertIn(label, overview, label)
        # 접근성 답변이 없으면 미답변으로 표시한다 (추정하지 않음).
        self.assertIn("접근성</td><td>", overview)
        self.assertIn("미답변", overview)
        # UX 기록이 없으면 패널 대신 기록 없음 한 줄만 보인다.
        body = self.dashboard()
        overview = body.split('id="panel-overview"', 1)[1].split(
            'id="panel-requirements"', 1)[0]
        self.assertIn("UX 진행 현황", overview)
        self.assertIn("UX 기록 없음", overview)
        self.assertNotIn("연결 요구사항", overview)

    def test_escape_and_path_escape_still_hold(self):
        self.write("tasks.yaml",
                   "tasks:\n  - id: REQ-001\n"
                   "    title: \"<script>alert(1)</script>\"\n"
                   "    status: todo\n    owner: \"<b>eve</b>\"\n")
        r = self.pm("--html")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        with open(os.path.join(self.proj, "docs", "pm-dashboard.html"),
                  encoding="utf-8") as f:
            body = f.read()
        self.assertIn("&lt;script&gt;alert(1)&lt;/script&gt;", body)
        self.assertNotIn("<script>alert", body)
        r = self.pm("--html", "../evil.html")
        self.assertNotEqual(r.returncode, 0)
        self.assertFalse(os.path.exists(
            os.path.join(os.path.dirname(self.proj), "evil.html")))



if __name__ == "__main__":
    unittest.main()
