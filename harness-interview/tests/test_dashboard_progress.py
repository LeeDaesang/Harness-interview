"""대시보드 개요 탭 진행 단계·구현 진척율·에이전트 상태 표시.

단계는 .harness/interview-state.yaml의 stage 기록만 읽고, 없거나
알 수 없는 값이면 원장 상태로 추정하지 않고 '기록 없음'으로 둔다.
에이전트 상태는 실행 이벤트 원장 요약만 읽고, 이벤트가 없으면
'기록 없음'으로 둔다.
"""
import json
import os
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def read(rel):
    with open(os.path.join(ROOT, rel), encoding="utf-8") as f:
        return f.read()


SPEC = """project: 샘플
requirements:
  - id: REQ-001
    title: 완료 항목
    status: done
  - id: REQ-002
    title: 진행 항목
    status: in-progress
  - id: REQ-003
    title: 차단 항목
    status: blocked
  - id: REQ-004
    title: 대기 항목
    status: todo
"""

EVENTS = "\n".join(json.dumps(e, ensure_ascii=False) for e in [
    {"ts": "2026-12-25T10:00:00+09:00", "run_id": "r1",
     "agent_role": "implementer", "agent_label": "구현 에이전트",
     "task_id": "REQ-002", "req_id": "REQ-002",
     "event": "task_started", "status": "running"},
    {"ts": "2026-12-25T10:05:00+09:00", "run_id": "r1",
     "agent_role": "reviewer", "agent_label": "리뷰 에이전트",
     "task_id": "REQ-003", "req_id": "REQ-003",
     "event": "blocked", "status": "blocked"},
]) + "\n"


class DashboardProgressTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.proj = self.tmp.name
        script = read("scripts/pm_report_template.py").replace(
            "__PM_MODE__", "basic").replace(
            "__PM_CONFIG_JSON__",
            json.dumps({"mode": "basic",
                        "report_path": "docs/pm-report.md",
                        "overdue_warn_days": 3}))
        self.script = os.path.join(self.proj, "pm_report.py")
        with open(self.script, "w", encoding="utf-8", newline="\n") as f:
            f.write(script)
        self.write("spec-seed.yaml", SPEC)

    def tearDown(self):
        self.tmp.cleanup()

    def write(self, rel, text):
        path = os.path.join(self.proj, rel)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8", newline="\n") as f:
            f.write(text)

    def pm(self, *extra):
        return subprocess.run(
            [sys.executable, self.script, "--project-dir", self.proj,
             "--today", "2026-12-25", *extra],
            capture_output=True, text=True, encoding="utf-8",
            cwd=self.proj)

    def dashboard(self):
        r = self.pm("--html")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        with open(os.path.join(self.proj, "docs", "pm-dashboard.html"),
                  encoding="utf-8") as f:
            return f.read()

    def test_top_shows_stage_progress_and_agents(self):
        self.write(".harness/interview-state.yaml",
                   "mode: easy\nstage: implementation\n")
        self.write("reports/execution-events.jsonl", EVENTS)
        body = self.dashboard()
        top = body.split('id="panel-overview"', 1)[1].split('id="panel-requirements"', 1)[0]
        self.assertIn("현재 진행 단계", top)
        self.assertIn("구현", top)
        self.assertIn("요구사항 구현 진척율", top)
        self.assertIn("25.0%", top)
        self.assertIn("완료 1/전체 4건", top)
        for label in ("할 일 1건", "진행 중 1건", "검토 중 0건",
                      "완료 1건", "차단됨 1건"):
            self.assertIn(label, top, label)
        self.assertIn("에이전트 상태", top)
        self.assertIn("구현 에이전트", top)
        self.assertIn("작업 중", top)
        self.assertIn("맡은 요구사항 REQ-002", top)
        self.assertIn("마지막 이벤트 2026-12-25 10:00:00", top)
        self.assertIn("리뷰 에이전트", top)
        self.assertIn("차단", top)
        self.assertIn("맡은 요구사항 REQ-003", top)
        self.assertIn("마지막 이벤트 2026-12-25 10:05:00", top)

    def test_missing_stage_and_events_show_no_record_not_estimate(self):
        body = self.dashboard()
        top = body.split('id="panel-overview"', 1)[1].split('id="panel-requirements"', 1)[0]
        self.assertIn("현재 진행 단계", top)
        # 원장에 in-progress가 있어도 단계로 추정하지 않는다
        stage_line = top.split("현재 진행 단계", 1)[1].split(
            "요구사항 구현 진척율", 1)[0]
        self.assertIn("기록 없음", stage_line)
        self.assertNotIn("구현 단계", stage_line)
        agent_line = top.split("에이전트 상태", 1)[1]
        self.assertIn("기록 없음", agent_line)

    def test_unknown_stage_and_agent_text_are_safe(self):
        self.write(".harness/interview-state.yaml",
                   "stage: <script>alert(1)</script>\n")
        self.write("reports/execution-events.jsonl", json.dumps({
            "ts": "2026-12-25T11:00:00+09:00", "run_id": "r2",
            "agent_role": "implementer",
            "agent_label": "<script>alert(2)</script>",
            "req_id": "REQ-002", "event": "task_started",
            "status": "waiting"}, ensure_ascii=False) + "\n")
        body = self.dashboard()
        top = body.split('id="panel-overview"', 1)[1].split('id="panel-requirements"', 1)[0]
        stage_line = top.split("현재 진행 단계", 1)[1].split(
            "요구사항 구현 진척율", 1)[0]
        self.assertIn("기록 없음", stage_line)
        self.assertNotIn("<script>alert(1)</script>", body)
        self.assertNotIn("<script>alert(2)</script>", top)
        self.assertIn("&lt;script&gt;alert(2)&lt;/script&gt;", top)
        self.assertIn("대기", top)

    def test_markdown_and_json_carry_stage_and_agents(self):
        self.write(".harness/interview-state.yaml",
                   "stage: verification\n")
        self.write("reports/execution-events.jsonl", EVENTS)
        r = self.pm()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("현재 진행 단계: 검증", r.stdout)
        self.assertIn("요구사항 구현 진척율: 25.0% (완료 1/전체 4건)",
                      r.stdout)
        self.assertIn("구현 에이전트: 작업 중", r.stdout)
        self.assertIn("맡은 요구사항 REQ-002", r.stdout)
        self.assertIn("마지막 이벤트 2026-12-25T10:00:00+09:00",
                      r.stdout)
        r = self.pm("--json")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        report = json.loads(r.stdout)
        self.assertEqual(report["stage"]["stage"], "verification")
        self.assertEqual(report["stage"]["label"], "검증")
        self.assertTrue(report["stage"]["available"])

    def test_markdown_missing_records(self):
        r = self.pm()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("현재 진행 단계: 기록 없음", r.stdout)
        self.assertIn("에이전트 상태: 기록 없음", r.stdout)

    def test_stage_recorded_in_init_and_render_state(self):
        init = read("scripts/init_seed.py")
        self.assertIn("stage: interview", init)
        render = read("scripts/render_harness.py")
        self.assertIn("normalize_stage", render)
        skill = read("SKILL.md")
        self.assertIn("interview.stage", skill)
        self.assertIn("기록 없음", skill)


if __name__ == "__main__":
    unittest.main()
