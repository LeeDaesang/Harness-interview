"""대시보드 개선: 숨긴 탭 힌트·'기록 없음' 라벨 분리·서버 유휴 종료/신원 버전.

- 개요에 기록 없어 숨겨진 탭(데이터베이스·검증·변경이력·에이전트) 힌트 한 줄,
  숨긴 탭이 있을 때만, 숨긴 탭 이름만 나열한다.
- '기록 없음'은 뜻별 접두어로 분리한다: 단계 기록 없음 /
  실행 이벤트 기록 없음 / verify 실행 기록 없음 /
  게이트 이벤트 기록 없음 / 리워드 해킹 검사 기록 없음.
- 서버는 요청 없이 일정 시간(기본 30분) 지나면 스스로 종료하고,
  health 응답·상태 파일에 버전+스크립트 지문을 실어 재렌더 후
  옛 서버를 구분한다 (--ensure-server는 옛 서버를 새 서버로 교체,
  --server-status는 옛 서버임을 알리고, --stop-server는 그대로 동작).
"""
import datetime
import hashlib
import http.client
import importlib.util
import inspect
import json
import os
os.environ.setdefault("PYTHONIOENCODING", "utf-8")
import re
import socket
import subprocess
import sys
import tempfile
import threading
import time
import unittest
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPTS = os.path.join(ROOT, "scripts")


def load_pm():
    spec = importlib.util.spec_from_file_location(
        "pm_report_template_improvement",
        os.path.join(SCRIPTS, "pm_report_template.py"))
    pm = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(pm)
    return pm


pm = load_pm()
TODAY = datetime.date(2026, 12, 26)


def make_report(items=None, events=None, last_verify=None, changes=None,
                database_tables=None):
    items = items or []
    execution = {"available": bool(events),
                 "path": "reports/execution-events.jsonl",
                 "events": events or [],
                 "agents": pm.summarize_execution(events or [])}
    report = pm.build_report(items, TODAY, 3, [], [],
                             last_verify=last_verify,
                             execution=execution,
                             database_tables=database_tables)
    report.update({"project": "샘플", "generated_at": "2026-12-26",
                   "items": [pm.brief(i, TODAY) for i in items],
                   "today": "2026-12-26", "pm_mode": "basic",
                   "overdue_warn_days": 3, "sources": [],
                   "warnings": [], "changes": changes})
    return report


def one_item():
    return [{"id": "REQ-001", "title": "주문 생성", "status": "todo"}]


def gate_event():
    return {"ts": "2026-12-26T10:00:00+09:00", "run_id": "r1",
            "agent_role": "gate", "agent_label": "게이트 검사",
            "task_id": "REQ-001", "req_id": "REQ-001",
            "event": "gate_failed", "status": "failed",
            "message": "게이트 실패"}


def changes_with_added():
    return {"available": True, "basis": ".harness/spec-snapshot.yaml",
            "added": [{"id": "REQ-001", "title": "주문 생성"}],
            "removed": [], "changed": []}


def overview_of(body):
    return body.split('id="panel-overview"', 1)[1].split(
        'id="panel-requirements"', 1)[0]


def hint_of(body):
    m = re.search(r'id="hidden-tabs-hint"[^>]*>(.*?)</p>',
                  overview_of(body), re.S)
    return m.group(1) if m else None


class HiddenTabsHintTest(unittest.TestCase):
    def test_hint_lists_all_hidden_tabs_when_no_records(self):
        body = pm.render_html(make_report())
        hint = hint_of(body)
        self.assertIsNotNone(hint, "숨긴 탭 힌트가 개요에 없음")
        for label in ("데이터베이스", "검증", "변경이력", "에이전트"):
            self.assertIn(label, hint, label)
        self.assertIn("기록이 생기면", hint)
        self.assertIn("다시 생성", hint)  # 정적 파일 안내

    def test_hint_lists_only_hidden_tabs(self):
        # 요구사항(검증 탭 관계 그래프)+변경이력 기록은 있고
        # 데이터베이스·에이전트만 숨김
        body = pm.render_html(make_report(
            items=one_item(), changes=changes_with_added()))
        hint = hint_of(body)
        self.assertIsNotNone(hint)
        self.assertIn("데이터베이스", hint)
        self.assertIn("에이전트", hint)
        self.assertNotIn("검증", hint)
        self.assertNotIn("변경이력", hint)

    def test_no_hint_when_all_tabs_visible(self):
        body = pm.render_html(make_report(
            items=one_item(), events=[gate_event()],
            changes=changes_with_added(),
            database_tables=[{"id": "DB-001", "name": "orders",
                              "columns": []}]))
        self.assertIsNone(hint_of(body))

    def test_live_hint_says_refresh(self):
        body = pm.render_html(make_report(), live=True)
        hint = hint_of(body)
        self.assertIsNotNone(hint)
        self.assertIn("새로고침", hint)


class NoRecordLabelsTest(unittest.TestCase):
    def test_overview_stage_and_agent_labels_are_distinct(self):
        overview = overview_of(pm.render_html(make_report(
            items=one_item())))
        self.assertIn("단계 기록 없음", overview)
        self.assertIn("실행 이벤트 기록 없음", overview)
        # 뜻 없는 맨 '기록 없음'이 값으로 나란히 뜨지 않는다
        self.assertNotIn("<strong>기록 없음</strong>", overview)
        self.assertNotIn("기록 없음 — 실행 이벤트", overview)

    def test_verification_section_labels_are_distinct(self):
        # last-verify만 있어 검증 탭은 뜨고 세 기록 절은 비어 있다
        report = make_report(
            items=one_item(),
            last_verify={"available": True,
                         "finished_at": "2026-12-26T09:00:00+09:00",
                         "result": "passed", "stale": False,
                         "stale_days": 7})
        body = pm.render_html(report)
        panel = body.split('id="panel-verification"', 1)[1].split(
            'id="panel-', 1)[0]
        self.assertIn("verify 실행 기록 없음", panel)
        self.assertIn("게이트 이벤트 기록 없음", panel)
        self.assertIn("리워드 해킹 검사 기록 없음", panel)
        # 뜻 없는 맨 '기록 없음 —'로 시작하는 빈 상태가 없다
        self.assertNotIn(">기록 없음 —", panel)

    def test_verify_freshness_label_when_last_verify_missing(self):
        # 게이트 이벤트만 있어 검증 탭이 뜨지만 last-verify는 없다
        body = pm.render_html(make_report(items=one_item(),
                                          events=[gate_event()]))
        panel = body.split('id="panel-verification"', 1)[1].split(
            'id="panel-', 1)[0]
        self.assertIn("verify 실행 기록 없음", panel)
        self.assertIn("게이트 실패", panel)  # 게이트 기록 자체는 표시
        self.assertNotIn("게이트 이벤트 기록 없음", panel)

    def test_agents_panel_and_js_labels(self):
        panel = pm._agents_panel(make_report(items=one_item()))
        self.assertIn("실행 이벤트 기록 없음", panel)
        self.assertNotIn("기록 없음 — 실행 이벤트", panel)
        # polling 재렌더(JS)도 같은 라벨을 쓴다
        body = pm.render_html(make_report(items=one_item()), live=True)
        self.assertIn("실행 이벤트 기록 없음", body)
        self.assertNotIn("기록 없음 — 실행 이벤트", body)

    def test_markdown_labels_distinguish_meaning(self):
        report = make_report(items=one_item())
        report.update({"sources": [], "overdue_warn_days": 3})
        text = pm.render_markdown(report)
        self.assertIn("실행 이벤트 기록 없음", text)
        self.assertIn("마지막 verify 실행 기록 없음", text)


class ServerIdentityTest(unittest.TestCase):
    def test_dashboard_version_matches_skill_version(self):
        with open(os.path.join(SCRIPTS, "render_harness.py"),
                  encoding="utf-8") as f:
            m = re.search(r'SKILL_VERSION = "([^"]+)"', f.read())
        self.assertIsNotNone(m)
        self.assertEqual(pm.DASHBOARD_VERSION, m.group(1))

    def test_build_fingerprint_is_stable_hex(self):
        build = pm._dashboard_build()
        self.assertRegex(build, r"^[0-9a-f]{12}$")
        self.assertEqual(build, pm._dashboard_build())

    def test_state_file_carries_version_and_build(self):
        with tempfile.TemporaryDirectory() as tmp:
            pm._write_dashboard_state(tmp, 8765)
            with open(pm._dashboard_state_path(tmp),
                      encoding="utf-8") as f:
                state = json.load(f)
            self.assertEqual(state["version"], pm.DASHBOARD_VERSION)
            self.assertEqual(state["build"], pm._dashboard_build())

    def test_stale_detection(self):
        current = {"version": pm.DASHBOARD_VERSION,
                   "build": pm._dashboard_build()}
        self.assertFalse(pm._is_stale_dashboard(current))
        # 버전·지문이 없는 구버전 서버, 버전이 다른 서버,
        # 같은 버전이라도 재렌더로 지문이 바뀐 서버는 옛 서버다
        self.assertTrue(pm._is_stale_dashboard(
            {"version": None, "build": None}))
        self.assertTrue(pm._is_stale_dashboard(
            {"version": "0.0.0", "build": pm._dashboard_build()}))
        self.assertTrue(pm._is_stale_dashboard(
            {"version": pm.DASHBOARD_VERSION, "build": "0" * 12}))

    def test_running_dashboard_requires_version_consistency(self):
        # 상태 파일과 health의 버전·지문이 어긋나면 신원 불일치로 본다
        with tempfile.TemporaryDirectory() as tmp:
            state = {"service": pm.DASHBOARD_SERVICE,
                     "project_id": pm._dashboard_project_id(tmp),
                     "pid": 12345, "port": 8765,
                     "url": "http://127.0.0.1:8765/",
                     "version": pm.DASHBOARD_VERSION,
                     "build": pm._dashboard_build()}
            health = dict(state)
            orig_state, orig_health = (pm._read_dashboard_state,
                                       pm._dashboard_health)
            try:
                pm._read_dashboard_state = lambda root: dict(state)
                pm._dashboard_health = lambda port, timeout=0.7: dict(
                    health)
                self.assertIsNotNone(pm._running_dashboard(tmp))
                health["build"] = "0" * 12
                self.assertIsNone(pm._running_dashboard(tmp))
                # 구버전 서버(둘 다 없음)는 여전히 신원 확인 대상이다
                state["version"] = state["build"] = None
                health["version"] = health["build"] = None
                self.assertIsNotNone(pm._running_dashboard(tmp))
            finally:
                pm._read_dashboard_state = orig_state
                pm._dashboard_health = orig_health


class ServerIdleShutdownTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.proj = self.tmp.name
        self.thread = None
        self.result = []

    def tearDown(self):
        if self.thread is not None:
            self.thread.join(timeout=5)
        self.tmp.cleanup()

    def start_server(self, idle):
        report = make_report(items=one_item())

        def build():
            return report, None

        def serve():
            self.result.append(pm.serve_dashboard(
                self.proj, 0, build, idle_timeout_seconds=idle))

        self.thread = threading.Thread(target=serve, daemon=True)
        self.thread.start()
        deadline = time.time() + 5
        while time.time() < deadline:
            state = pm._read_dashboard_state(self.proj)
            if state and state.get("port"):
                return state["port"]
            time.sleep(0.05)
        self.fail("서버 상태 파일이 생기지 않음")

    def health(self, port):
        with urllib.request.urlopen(
                f"http://127.0.0.1:{port}/api/health",
                timeout=5) as resp:
            return json.loads(resp.read().decode("utf-8"))

    def test_idle_default_is_thirty_minutes(self):
        self.assertEqual(pm.DASHBOARD_IDLE_TIMEOUT_SECONDS, 30 * 60)
        default = inspect.signature(
            pm.serve_dashboard).parameters["idle_timeout_seconds"].default
        self.assertEqual(default, pm.DASHBOARD_IDLE_TIMEOUT_SECONDS)

    def test_health_carries_version_and_build(self):
        port = self.start_server(idle=1.0)
        health = self.health(port)
        self.assertEqual(health["version"], pm.DASHBOARD_VERSION)
        self.assertEqual(health["build"], pm._dashboard_build())
        self.assertEqual(health["service"], pm.DASHBOARD_SERVICE)
        self.assertEqual(health["port"], port)

    def test_server_exits_after_idle_and_clears_state(self):
        self.start_server(idle=0.6)
        self.thread.join(timeout=5)
        self.assertFalse(self.thread.is_alive(),
                         "유휴 시간이 지나도 서버가 종료되지 않음")
        self.assertEqual(self.result, [0])
        self.assertIsNone(pm._read_dashboard_state(self.proj))

    def test_requests_reset_idle_timer(self):
        port = self.start_server(idle=0.9)
        for _ in range(5):  # 0.3초 간격 health = 계속 활동 중
            time.sleep(0.3)
            self.health(port)
            self.assertTrue(self.thread.is_alive())
        self.thread.join(timeout=5)
        self.assertFalse(self.thread.is_alive())
        self.assertEqual(self.result, [0])

    def test_rejected_host_does_not_reset_idle_timer(self):
        port = self.start_server(idle=0.9)
        deadline = time.time() + 4
        while self.thread.is_alive() and time.time() < deadline:
            conn = http.client.HTTPConnection("127.0.0.1", port,
                                              timeout=5)
            try:
                conn.request("GET", "/api/health",
                             headers={"Host": "evil.example"})
                resp = conn.getresponse()
                self.assertEqual(resp.status, 403)
                resp.read()
            except OSError:
                break  # 유휴 종료로 연결이 끊긴 경우
            finally:
                conn.close()
            time.sleep(0.3)
        # 연결 끊김으로 루프를 빠져나온 시점에는 종료 처리 중일 수
        # 있으므로, 스레드 종료를 기다린 뒤 판정한다.
        self.thread.join(timeout=5)
        self.assertFalse(
            self.thread.is_alive(),
            "Host 거부 요청만으로 서버가 계속 살아 있음")
        self.assertEqual(self.result, [0])


class EnsureReplacesStaleServerTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.proj = self.tmp.name
        with open(os.path.join(SCRIPTS, "pm_report_template.py"),
                  encoding="utf-8") as f:
            template = f.read()
        self.script = os.path.join(self.proj, "pm_report.py")
        self.write_script(template)
        with open(os.path.join(self.proj, "spec-seed.yaml"), "w",
                  encoding="utf-8", newline="\n") as f:
            f.write("project: 샘플\nrequirements:\n"
                    "  - id: REQ-001\n    title: 주문 생성\n"
                    "    status: todo\n")
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            self.port = s.getsockname()[1]

    def tearDown(self):
        subprocess.run([sys.executable, self.script, "--project-dir",
                        self.proj, "--stop-server"],
                       capture_output=True, text=True, encoding="utf-8")
        self.tmp.cleanup()

    def write_script(self, template):
        script = template.replace("__PM_MODE__", "basic").replace(
            "__PM_CONFIG_JSON__",
            json.dumps({"mode": "basic",
                        "report_path": "docs/pm-report.md",
                        "overdue_warn_days": 3,
                        "dashboard_server": "auto"}))
        with open(self.script, "w", encoding="utf-8", newline="\n") as f:
            f.write(script)

    def pm_cli(self, *args):
        return subprocess.run(
            [sys.executable, self.script, "--project-dir", self.proj,
             *args], capture_output=True, text=True, encoding="utf-8",
            cwd=self.proj)

    def health(self):
        with urllib.request.urlopen(
                f"http://127.0.0.1:{self.port}/api/health",
                timeout=5) as resp:
            return json.loads(resp.read().decode("utf-8"))

    def test_ensure_replaces_server_after_rerender(self):
        r = self.pm_cli("--ensure-server", "--port", str(self.port))
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        before = self.health()
        self.assertEqual(before["version"], pm.DASHBOARD_VERSION)
        self.assertTrue(before["build"])

        # 재렌더 흉내: 스크립트 내용이 바뀌면 지문이 달라진다
        with open(self.script, "a", encoding="utf-8", newline="\n") as f:
            f.write("\n# re-rendered\n")
        with open(self.script, "rb") as f:
            new_build = hashlib.sha256(f.read()).hexdigest()[:12]
        self.assertNotEqual(new_build, before["build"])

        status = self.pm_cli("--server-status")
        self.assertEqual(status.returncode, 0,
                         status.stdout + status.stderr)
        self.assertIn("옛 서버", status.stdout)
        self.assertIn(pm.DASHBOARD_VERSION, status.stdout)

        r = self.pm_cli("--ensure-server", "--port", str(self.port))
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        after = self.health()
        self.assertNotEqual(after["pid"], before["pid"])
        self.assertEqual(after["build"], new_build)
        self.assertEqual(after["version"], pm.DASHBOARD_VERSION)

        # 교체된 새 서버는 중복 실행 없이 그대로 재사용된다
        r = self.pm_cli("--ensure-server", "--port", str(self.port))
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(self.health()["pid"], after["pid"])

        stop = self.pm_cli("--stop-server")
        self.assertEqual(stop.returncode, 0, stop.stdout + stop.stderr)
        status = self.pm_cli("--server-status")
        self.assertIn("실행 중이 아닙니다", status.stdout)


if __name__ == "__main__":
    unittest.main()
