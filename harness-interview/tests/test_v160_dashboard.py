"""v1.6.0: 대시보드 탭 구조(개요/개발/PM/품질/변경 이력, 1.6.1 그래프 추가) + 권고 5건.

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

    def dashboard(self):
        self.write_sample()
        r = self.pm("--html")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        with open(os.path.join(self.proj, "docs", "pm-dashboard.html"),
                  encoding="utf-8") as f:
            return f.read()

    def test_tabs_structure_keyboard_default_overview(self):
        body = self.dashboard()
        self.assertIn('role="tablist"', body)
        for label in ("개요", "개발", "PM", "품질", "변경 이력", "실행", "그래프"):
            self.assertIn(f">{label}<", body, label)
        self.assertEqual(body.count('class="tab" role="tab"'), 7)
        self.assertEqual(body.count('role="tabpanel" aria-labelledby'), 7)
        # 기본 개요만 보이고 나머지는 hidden
        self.assertIn('id="panel-overview" role="tabpanel" aria-labelledby="tab-overview">', body)
        for panel in ("dev", "pm", "quality", "changes", "execution", "graph"):
            self.assertIn(f'id="panel-{panel}" role="tabpanel" aria-labelledby="tab-{panel}" hidden', body)
        # 키보드 접근: 화살표/Home/End 이동 + aria 연결
        for marker in ("ArrowRight", "ArrowLeft", "aria-selected",
                       "aria-controls", "tabindex"):
            self.assertIn(marker, body, marker)

    def test_dev_tab_owner_filter_today_links(self):
        body = self.dashboard()
        # 담당자 필터와 행의 data-owner
        self.assertIn('id="owner-filter"', body)
        self.assertIn('<option value="alice">alice</option>', body)
        self.assertIn('<option value="bob">bob</option>', body)
        self.assertIn('data-owner="alice"', body)
        # 오늘 할 일: 기한 초과(REQ-004)·임박(REQ-002)·차단(REQ-003) 강조
        self.assertIn("오늘 할 일", body)
        dev = body.split('id="panel-dev"', 1)[1].split('id="panel-pm"', 1)[0]
        for rid in ("REQ-002", "REQ-003", "REQ-004"):
            self.assertIn(rid, dev)
        self.assertIn("기한 임박", dev)
        self.assertIn("차단됨", dev)
        # REQ 행 링크: 데이터에 있을 때만, 위험한 스킴은 버린다
        self.assertIn('href="docs/adr/0001-order.md"', body)
        self.assertIn('href="https://github.com/example-org/example-repo/pull/12"',
                      body)
        self.assertNotIn("javascript:", body)

    def test_pm_tab_milestone_weight_days_blocked_duration(self):
        body = self.dashboard()
        pm = body.split('id="panel-pm"', 1)[1].split('id="panel-quality"', 1)[0]
        # M1: 가중 전체 5(must3+should2), 완료 3, 남은 가중치 2, 잔여 2일(12-18)
        self.assertIn("남은 가중치", pm)
        self.assertIn("잔여", pm)
        self.assertRegex(pm, r"M1.*?2일", )
        # 차단 기간: 2026-12-11부터 기준일 12-16까지 5일째
        self.assertIn("5일째", pm)
        self.assertIn("2026-12-11", pm)

    def test_quality_tab_verification_state(self):
        body = self.dashboard()
        q = body.split('id="panel-quality"', 1)[1].split(
            'id="panel-changes"', 1)[0]
        for label in ("수용 기준", "테스트 연결", "TDD 증거"):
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
        for marker in ("src=", "<link", "@import", "url("):
            self.assertNotIn(marker, body, marker)

    def test_empty_dashboard_states(self):
        r = self.pm("--html")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        with open(os.path.join(self.proj, "docs", "pm-dashboard.html"),
                  encoding="utf-8") as f:
            body = f.read()
        self.assertIn("전체 0건", body)
        self.assertGreaterEqual(body.count("empty-state"), 4)
        self.assertIn('role="tablist"', body)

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

    def test_version_160_docs(self):
        self.assertIn("0.10.0", read("README.md"))
        self.assertIn("버전: 0.10.0", read("SKILL.md"))
        self.assertIn('SKILL_VERSION = "0.10.0"',
                      read("scripts/render_harness.py"))
        self.assertIn("## 1.7.0", read("CHANGELOG.md"))


if __name__ == "__main__":
    unittest.main()
