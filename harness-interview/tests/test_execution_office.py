"""v0.10.0 추가: 실행 이벤트 원장 + 대시보드 실행(오피스) 탭 + 로컬 서버.

- 랄프는 reports/execution-events.jsonl에 짧은 상태 이벤트만 남긴다
  (프롬프트 본문·비밀·파일 내용 금지).
- 기존 대시보드에 에이전트 탭이 붙는다. 정적 --html은 생성 시점
  스냅샷이고, --serve는 같은 대시보드를 127.0.0.1 로컬 서버
  프로세스 하나로 띄워 주소 접속 시 이벤트를 polling한다.
  자동 열기는 하지 않으며 종료는 Ctrl+C다.
- 일반 세션 서브에이전트는 공식 SubagentStart/SubagentStop 훅을
  선택 연동으로만 기록한다(기본 배선 없음, 실세션 미검증).
"""
import json
import os
os.environ.setdefault("PYTHONIOENCODING", "utf-8")
import re
import subprocess
import sys
import tempfile
import time
import unittest
import urllib.error
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPTS = os.path.join(ROOT, "scripts")
sys.path.insert(0, SCRIPTS)


def read(rel):
    with open(os.path.join(ROOT, rel), encoding="utf-8") as f:
        return f.read()


def read_outside(name):
    # 패키지 안(가이드 동봉)을 먼저 보고, 없으면 바깥 산출물을 본다.
    path = os.path.join(ROOT, name)
    if not os.path.exists(path):
        path = os.path.join(os.path.dirname(os.path.dirname(ROOT)), name)
    if not os.path.exists(path):
        return None
    with open(path, encoding="utf-8") as f:
        return f.read()


SPEC = """project: 샘플 프로젝트
pm:
  mode: basic
requirements:
  - id: REQ-001
    title: "주문 생성 API"
    priority: must
    owner: alice
    status: in-progress
    acceptance: "유효한 요청 시 201 반환"
"""

TASKS = """tasks:
  - id: REQ-001
    title: "주문 생성 API"
    status: todo
    attempts: 0
"""


class ExecutionOfficeTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.proj = os.path.join(self.tmp.name, "proj")
        os.makedirs(self.proj)
        template = read("scripts/pm_report_template.py")
        script = template.replace("__PM_MODE__", "basic").replace(
            "__PM_CONFIG_JSON__",
            json.dumps({"mode": "basic",
                        "report_path": "docs/pm-report.md",
                        "overdue_warn_days": 3}))
        self.pm_script = os.path.join(self.proj, "pm_report.py")
        with open(self.pm_script, "w", encoding="utf-8", newline="\n") as f:
            f.write(script)
        self.write("spec-seed.yaml", SPEC)
        self.write("tasks.yaml", TASKS)
        self.write("verify.sh", "#!/bin/sh\nexit 0\n")

    def tearDown(self):
        self.tmp.cleanup()

    def write(self, rel, text):
        path = os.path.join(self.proj, rel)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8", newline="\n") as f:
            f.write(text)
        return path

    def events_path(self):
        return os.path.join(self.proj, "reports",
                            "execution-events.jsonl")

    def write_events(self, events):
        os.makedirs(os.path.dirname(self.events_path()), exist_ok=True)
        with open(self.events_path(), "w", encoding="utf-8",
                  newline="\n") as f:
            for event in events:
                f.write(json.dumps(event, ensure_ascii=False) + "\n")

    def sample_events(self):
        return [
            {"ts": "2026-12-20T10:00:00+09:00", "run_id": "run-1",
             "agent_role": "implementer", "agent_label": "랄프 구현",
             "task_id": "REQ-001", "req_id": "REQ-001",
             "event": "task_started", "status": "running",
             "attempt": 1, "message": "작업 시작"},
            {"ts": "2026-12-20T10:01:00+09:00", "run_id": "run-1",
             "agent_role": "verify", "agent_label": "verify",
             "task_id": "REQ-001", "req_id": "REQ-001",
             "event": "verify_finished", "status": "passed",
             "attempt": 1, "message": "verify 통과"},
            {"ts": "2026-12-20T10:02:00+09:00", "run_id": "run-1",
             "agent_role": "reviewer", "agent_label": "<script>x</script>",
             "task_id": "REQ-001", "req_id": "REQ-001",
             "event": "reviewer_finished", "status": "passed",
             "attempt": 1, "message": "리뷰 PASS"},
        ]

    def pm(self, *extra):
        return subprocess.run(
            [sys.executable, self.pm_script, "--project-dir", self.proj,
             "--today", "2026-12-20", *extra],
            capture_output=True, text=True, encoding="utf-8",
            cwd=self.proj)

    def dashboard(self):
        r = self.pm("--html")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        with open(os.path.join(self.proj, "docs", "pm-dashboard.html"),
                  encoding="utf-8") as f:
            return f.read()

    # --- 실행 이벤트 원장 (랄프) -----------------------------------
    def test_ralph_records_execution_events_without_prompt(self):
        mock = self.write("mock_agent.py", (
            "import sys\n"
            "prompt = sys.stdin.read()\n"
            "if '리뷰어' in prompt:\n"
            "    print('VERDICT: PASS')\n"
            "else:\n"
            "    print('구현 완료 SECRET-PROMPT-MARKER')\n"))
        r = subprocess.run(
            [sys.executable, os.path.join(SCRIPTS, "ralph_loop.py"),
             "--project-dir", self.proj,
             "--agent-cmd", f"{sys.executable} {mock}",
             # 픽스처 SPEC은 대시보드용 최소본이라 req_check P1이 있다.
             # preflight 차단은 별도 테스트가 검증하므로 여기선 우회한다.
             "--force-gate",
             "--reviewer", "--max-iterations", "3"],
            capture_output=True, text=True, encoding="utf-8",
            cwd=self.proj)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        with open(self.events_path(), encoding="utf-8") as f:
            raw = f.read()
        events = [json.loads(line) for line in raw.splitlines() if line]
        kinds = [e["event"] for e in events]
        for kind in ("run_started", "task_started", "attempt_finished",
                     "verify_finished", "reviewer_finished",
                     "task_finished", "run_finished"):
            self.assertIn(kind, kinds, kind)
        self.assertTrue(all(e.get("run_id") for e in events))
        self.assertTrue(all(e.get("ts") for e in events))
        task_events = [e for e in events if e.get("task_id") == "REQ-001"]
        self.assertTrue(task_events)
        self.assertTrue(all(e.get("req_id") == "REQ-001"
                            for e in task_events))
        self.assertNotIn("SECRET-PROMPT-MARKER", raw)
        self.assertNotIn("작업 원장 tasks.yaml을 읽어라", raw)

    def test_ralph_blocked_and_gate_failure_events(self):
        self.write("verify.sh", "#!/bin/sh\nexit 1\n")
        mock = self.write("mock_agent.py",
                          "import sys\nsys.stdin.read()\nprint('done')\n")
        r = subprocess.run(
            [sys.executable, os.path.join(SCRIPTS, "ralph_loop.py"),
             "--project-dir", self.proj,
             "--agent-cmd", f"{sys.executable} {mock}",
             "--force-gate",  # 위와 같은 이유로 preflight 우회
             "--max-iterations", "2", "--max-attempts", "1"],
            capture_output=True, text=True, encoding="utf-8",
            cwd=self.proj)
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        with open(self.events_path(), encoding="utf-8") as f:
            events = [json.loads(line) for line in f if line.strip()]
        kinds = [(e["event"], e["status"]) for e in events]
        self.assertIn(("verify_finished", "failed"), kinds)
        self.assertIn(("task_blocked", "blocked"), kinds)
        self.assertIn(("run_finished", "blocked"), kinds)

    def test_event_append_trims_to_cap(self):
        import ralph_loop
        path = self.events_path()
        for i in range(30):
            ralph_loop.append_execution_event(
                self.proj,
                {"ts": "2026-12-20T10:00:00+09:00", "run_id": "r",
                 "agent_role": "implementer", "agent_label": "랄프",
                 "task_id": "REQ-001", "req_id": "REQ-001",
                 "event": "task_started", "status": "running",
                 "message": "x" * 200},
                max_bytes=2000, keep_lines=5)
        with open(path, encoding="utf-8") as f:
            lines = [line for line in f if line.strip()]
        self.assertLessEqual(len(lines), 6)
        self.assertLessEqual(os.path.getsize(path), 2600)

    def test_event_symlink_outside_refused(self):
        outside = os.path.join(self.tmp.name, "outside.jsonl")
        os.makedirs(os.path.dirname(self.events_path()), exist_ok=True)
        try:
            os.symlink(outside, self.events_path())
        except (OSError, NotImplementedError):
            self.skipTest("symlink 생성 불가 환경")
        mock = self.write("mock_agent.py",
                          "import sys\nsys.stdin.read()\n")
        r = subprocess.run(
            [sys.executable, os.path.join(SCRIPTS, "ralph_loop.py"),
             "--project-dir", self.proj,
             "--agent-cmd", f"{sys.executable} {mock}", "--dry-run"],
            capture_output=True, text=True, encoding="utf-8",
            cwd=self.proj)
        self.assertNotEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertFalse(os.path.exists(outside))

    # --- 대시보드 에이전트 탭 (정적 스냅샷) -----------------------------
    def test_static_dashboard_execution_tab_office_snapshot(self):
        self.write_events(self.sample_events())
        body = self.dashboard()
        # verify 이벤트가 있어 검증 탭은 보이지만 DB·스냅샷 변경이
        # 없어 데이터베이스·변경이력 탭은 숨겨진다
        self.assertEqual(body.count('class="tab" role="tab"'), 4)
        for label in ("개요", "요구사항", "검증", "에이전트"):
            self.assertIn(f">{label}<", body, label)
        self.assertNotIn(">변경이력<", body)
        panel = body.split('id="panel-agents"', 1)[1]
        self.assertIn("오피스", panel)
        self.assertIn("office-desk", panel)
        self.assertIn("char-photo", panel)
        self.assertIn("타임라인", panel)
        self.assertIn("REQ-001", panel)
        self.assertIn("생성 시점 스냅샷", body)
        self.assertIn("실시간이 아닙니다", body)
        # 이벤트 문자열 이스케이프 (XSS)
        self.assertNotIn("<script>x</script>", body)
        self.assertIn("&lt;script&gt;", body)
        # 외부 자산 금지 유지
        self.assertNotRegex(body, r'<script[^>]+src=')
        self.assertNotRegex(body, r'<link[^>]+href=')

    def test_character_roles_and_statuses_static(self):
        roles = [
            ("implementer", "랄프 구현", "running"),
            ("reviewer", "랄프 리뷰", "passed"),
            ("cross-reviewer", "교차 리뷰", "running"),
            ("verify", "verify", "failed"),
            ("subagent", "Explore 서브에이전트", "blocked"),
            ("gate", "게이트 검사", "waiting"),
            ("pr", "PR 자동화", "done"),
            ("orchestrator", "랄프 루프", "skipped"),
        ]
        self.write_events([
            {"ts": f"2026-12-20T10:0{i}:00+09:00", "run_id": "run-1",
             "agent_role": role, "agent_label": label,
             "task_id": "REQ-001", "req_id": "REQ-001",
             "event": "task_started", "status": status,
             "attempt": 1, "message": "상태 표시"}
            for i, (role, label, status) in enumerate(roles)])
        body = self.dashboard()
        panel = body.split('id="panel-agents"', 1)[1]
        for role, label, status in roles:
            self.assertIn(f'data-role="{role}"', panel, role)
            self.assertIn(f"char-role-{role}", panel, role)
            self.assertIn(f"char-status-{status}", panel, status)
        # 캐릭터는 CSS/SVG로 그리지 않고 상태별 애니메이션 GIF를
        # data URI로 내장해 쓴다 (작업 중 땀·대기 졸음·완료·차단)
        self.assertIn("char-photo", panel)
        self.assertNotIn("data:image/webp;base64,", body)
        self.assertEqual(body.count("data:image/gif;base64,"), 4)
        # 상태별 눈 뜨는 정도 차등: 작업 중은 눈을 크게 뜨고(눈동자
        # 면적 큼), 대기는 졸며 눈을 감고, 완료는 전 프레임 웃는 눈
        # (눈동자 없음), 차단은 굵은 X자 눈이라 어두운 픽셀 수가
        # 상태마다 확실히 갈린다
        try:
            import base64
            import io
            from PIL import Image
        except ImportError:
            Image = None
        if Image is not None:
            uris = re.findall(
                r'data:image/gif;base64,([A-Za-z0-9+/=]+)', body)
            self.assertEqual(len(uris), 4)
            dark = []
            for uri in uris:
                gif = Image.open(io.BytesIO(base64.b64decode(uri)))
                counts = []
                for i in range(gif.n_frames):
                    gif.seek(i)
                    frame = gif.convert("RGB")
                    total = 0
                    for box in ((52, 54, 86, 88), (95, 54, 128, 88)):
                        total += sum(
                            1 for r, g, b in frame.crop(box).getdata()
                            if r < 90 and g < 100 and b < 140)
                    counts.append(total)
                dark.append(counts)
            running, waiting, done, blocked = dark
            self.assertGreater(sorted(running)[len(running) // 2], 800)
            self.assertLess(max(waiting), 300)
            self.assertLess(min(waiting), 160)
            self.assertLess(max(done), 205)
            self.assertGreater(min(blocked), 350)
        for sel in (".char-status-waiting .char-photo",
                    ".char-status-skipped .char-photo",
                    ".char-status-passed .char-photo",
                    ".char-status-done .char-photo",
                    ".char-status-blocked .char-photo",
                    ".char-status-failed .char-photo"):
            self.assertIn(sel, body, sel)
        for needle in ("char-face", "char-ear", "char-cheek",
                       "char-eye", "char-mouth", "char-prop-"):
            self.assertNotIn(needle, body, needle)
        # 역할 명찰·상태 말풍선으로 구분을 유지한다
        for needle in ("char-bubble", "char-badge",
                       "작업 중", "차단됨", "대기 중"):
            self.assertIn(needle, panel, needle)
        # 개요(처음 전체 보는 곳) 에이전트 요약에는 캐릭터를 넣지 않는다
        overview = body.split('id="panel-overview"', 1)[1].split(
            'id="panel-requirements"', 1)[0]
        self.assertNotIn("agent-mini-char", overview)
        self.assertNotIn("char-photo", overview)
        # CSS url 문자열 안에 줄바꿈이 있으면 선언이 무효가 돼 이미지가
        # 안 보인다 — data URI는 한 줄이어야 한다
        self.assertRegex(
            body, r'\.char-photo\{[^}]*background-image:'
                  r'url\("data:image/gif;base64,[A-Za-z0-9+/=]+"\)')
        # 접근성: 버튼 aria-label에 이름과 상태가 들어간다
        self.assertRegex(panel, r'aria-label="랄프 구현[^"]*실행 중')
        self.assertRegex(panel, r'aria-label="Explore 서브에이전트[^"]*차단됨')
        # 가벼운 애니메이션 + reduced-motion 존중
        self.assertIn("@keyframes char-bob", body)
        self.assertIn("@keyframes char-nod", body)
        self.assertIn("@keyframes char-shake", body)
        self.assertIn("prefers-reduced-motion", body)
        # 외부 자산·그라데이션 금지 유지
        self.assertNotIn("linear-gradient", body)
        self.assertNotRegex(body, r'<img[^>]+src="https?://')

    def test_character_click_detail_dialog_markup_and_js(self):
        self.write_events(self.sample_events())
        body = self.dashboard()
        panel = body.split('id="panel-agents"', 1)[1]
        # 클릭하면 상세 팝업(dialog)이 열린다: 담당 요구사항·상태·
        # 마지막 이벤트·최근 활동. 키보드(버튼+Esc+닫기+포커스 복귀) 유지
        self.assertIn('id="agent-detail-dialog"', panel)
        self.assertIn('aria-haspopup="dialog"', panel)
        for needle in ("담당 요구사항", "마지막 이벤트", "최근 활동",
                       "openAgentDialog", "agent-detail-close",
                       "showModal", "recentActivity"):
            self.assertIn(needle, body, needle)
        # 정적 상세 패널에도 담당 요구사항과 최근 활동이 있다
        self.assertIn("최근 활동", panel)
        # 이벤트 문자열은 textContent 전용 (innerHTML에 섞지 않음)
        self.assertNotIn("innerHTML=agent", body)
        self.assertNotIn("<script>x</script>", body)

    def test_character_live_js_rerender_markup(self):
        self.write_events(self.sample_events())
        body = self.dashboard()
        # 실시간 polling 재렌더(JS)도 같은 이미지 캐릭터 마크업을 만든다
        for needle in ("deskChar(agent)",
                       "char-photo", "char-role-", "char-status-",
                       "char-bubble", "char-badge", "aria-label",
                       "aria-haspopup"):
            self.assertIn(needle, body, needle)
        self.assertNotIn("miniChar", body)
        self.assertNotIn("agent-mini-char", body)
        self.assertNotIn("innerHTML=agent", body)
        self.assertNotIn("<script>x</script>", body)

    def test_static_dashboard_execution_empty_state(self):
        # 실행 이벤트가 없으면 에이전트 탭을 만들지 않고,
        # 개요 요약에만 '기록 없음'이 남는다
        body = self.dashboard()
        self.assertNotIn('id="tab-agents"', body)
        self.assertNotIn('id="panel-agents"', body)
        overview = body.split('id="panel-overview"', 1)[1].split(
            'id="panel-requirements"', 1)[0]
        self.assertIn("기록 없음", overview)

    # --- 로컬 서버 (같은 대시보드, 프로세스 하나) --------------------
    def test_serve_same_dashboard_and_live_events(self):
        self.write_events(self.sample_events()[:1])
        proc = subprocess.Popen(
            [sys.executable, self.pm_script, "--project-dir", self.proj,
             "--today", "2026-12-20", "--serve", "--port", "0"],
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
            text=True, encoding="utf-8", cwd=self.proj)
        try:
            address = None
            deadline = time.time() + 10
            lines = []
            while time.time() < deadline:
                line = proc.stdout.readline()
                if not line:
                    break
                lines.append(line)
                m = re.search(r"http://127\.0\.0\.1:(\d+)/", line)
                if m:
                    address = f"http://127.0.0.1:{m.group(1)}"
                    break
            self.assertIsNotNone(address, "".join(lines))
            self.assertIn("Ctrl+C", "".join(lines))
            with urllib.request.urlopen(address + "/", timeout=5) as resp:
                body = resp.read().decode("utf-8")
            # 구현 이벤트만 있어도 요구사항 관계 그래프 때문에 검증 탭은
            # 보이고 데이터베이스·변경이력 탭은 숨겨진다 (4탭)
            self.assertEqual(body.count('class="tab" role="tab"'), 4)
            self.assertIn('id="panel-agents"', body)
            self.assertIn('id="tab-verification"', body)
            self.assertNotIn('id="tab-changes"', body)
            self.assertIn("/api/execution-events", body)
            self.assertIn("실시간", body)
            with urllib.request.urlopen(
                    address + "/api/execution-events",
                    timeout=5) as resp:
                payload = json.loads(resp.read().decode("utf-8"))
            self.assertEqual(len(payload["events"]), 1)
            self.assertEqual(payload["agents"][0]["task_id"], "REQ-001")
            # 새 이벤트가 polling 응답에 반영된다
            with open(self.events_path(), "a", encoding="utf-8") as f:
                f.write(json.dumps(self.sample_events()[1],
                                   ensure_ascii=False) + "\n")
            with urllib.request.urlopen(
                    address + "/api/execution-events",
                    timeout=5) as resp:
                payload = json.loads(resp.read().decode("utf-8"))
            self.assertEqual(len(payload["events"]), 2)
            # 경로 탈출 거부
            for path in ("/../spec-seed.yaml", "/%2e%2e/spec-seed.yaml",
                         "/api/../spec-seed.yaml"):
                with self.assertRaises(urllib.error.HTTPError) as ctx:
                    urllib.request.urlopen(address + path, timeout=5)
                self.assertEqual(ctx.exception.code, 404, path)
        finally:
            proc.terminate()
            try:
                proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait(timeout=5)
            if proc.stdout:
                proc.stdout.close()

    def test_serve_events_symlink_outside_not_served(self):
        outside = os.path.join(self.tmp.name, "outside.jsonl")
        with open(outside, "w", encoding="utf-8") as f:
            f.write(json.dumps(
                {"ts": "2026-12-20T10:00:00+09:00", "run_id": "x",
                 "agent_role": "implementer",
                 "agent_label": "OUTSIDE-SECRET", "task_id": "REQ-001",
                 "event": "task_started", "status": "running",
                 "message": "밖"}) + "\n")
        os.makedirs(os.path.dirname(self.events_path()), exist_ok=True)
        try:
            os.symlink(outside, self.events_path())
        except (OSError, NotImplementedError):
            self.skipTest("symlink 생성 불가 환경")
        body = self.dashboard()
        self.assertNotIn("OUTSIDE-SECRET", body)
        # 밖 symlink 이벤트는 읽지 않으므로 에이전트 탭도 없다
        self.assertNotIn('id="tab-agents"', body)
        self.assertIn("기록 없음", body)

    # --- 일반 세션 서브에이전트 선택 연동 ----------------------------
    def test_render_does_not_generate_optional_subagent_hook(self):
        seed = read("examples/harness-seed.example.yaml")
        seed_path = self.write("harness-seed.yaml", seed)
        out = os.path.join(self.tmp.name, "rendered")
        os.makedirs(out)
        r = subprocess.run(
            [sys.executable, os.path.join(SCRIPTS, "render_harness.py"),
             seed_path, "--project-dir", out],
            capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        hook = os.path.join(out, ".claude", "hooks",
                            "execution_event.py")
        # 다이어트: 훅은 기본 생성하지 않는다. 템플릿은 패키지에 남아
        # 배선 요청 시 수동 생성할 수 있다.
        self.assertFalse(os.path.exists(hook))
        self.assertTrue(os.path.exists(os.path.join(
            SCRIPTS, "execution_event_template.py")))
        with open(os.path.join(out, ".claude", "settings.json"),
                  encoding="utf-8") as f:
            settings = f.read()
        self.assertNotIn("SubagentStart", settings)
        with open(os.path.join(out, ".codex", "hooks.json"),
                  encoding="utf-8") as f:
            codex_hooks = f.read()
        self.assertNotIn("SubagentStart", codex_hooks)
        # 수동 생성한 훅 직접 실행: 본문·트랜스크립트 경로는 기록하지 않는다
        os.makedirs(os.path.dirname(hook), exist_ok=True)
        with open(hook, "w", encoding="utf-8", newline="\n") as f:
            f.write(read("scripts/execution_event_template.py").replace(
                "__PM_MODE__", "basic"))
        payload = {
            "hook_event_name": "SubagentStop",
            "session_id": "session-secret-id",
            "agent_id": "agent-123",
            "agent_type": "Explore",
            "agent_transcript_path": "/tmp/secret-transcript.jsonl",
            "last_assistant_message": "SECRET-MESSAGE",
            "cwd": out,
        }
        r = subprocess.run(
            [sys.executable, hook], input=json.dumps(payload),
            capture_output=True, text=True, encoding="utf-8", cwd=out)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(json.loads(r.stdout), {})
        events_file = os.path.join(out, "reports",
                                   "execution-events.jsonl")
        with open(events_file, encoding="utf-8") as f:
            raw = f.read()
        self.assertIn("subagent_finished", raw)
        self.assertIn("Explore", raw)
        for secret in ("SECRET-MESSAGE", "secret-transcript",
                       "session-secret-id"):
            self.assertNotIn(secret, raw)

    def test_render_specs_no_hook_and_residual_warn_only(self):
        # render_specs도 훅을 생성하지 않는다 (pm_report는 유지)
        spec_path = self.write(
            "spec-seed.yaml", read("examples/spec-seed.example.yaml"))
        out = os.path.join(self.tmp.name, "spec-rendered")
        os.makedirs(out)
        r = subprocess.run(
            [sys.executable, os.path.join(SCRIPTS, "render_specs.py"),
             spec_path, "--project-dir", out],
            capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        hook = os.path.join(out, ".claude", "hooks",
                            "execution_event.py")
        self.assertFalse(os.path.exists(hook))
        self.assertTrue(os.path.exists(os.path.join(
            out, "scripts", "pm_report.py")))
        # 기존 프로젝트 잔존 훅: 재렌더가 지우지 않고 WARN만 한다
        os.makedirs(os.path.dirname(hook), exist_ok=True)
        with open(hook, "w", encoding="utf-8", newline="\n") as f:
            f.write('"""harness-interview가 .claude/hooks/'
                    'execution_event.py로 생성한다."""\n')
        r = subprocess.run(
            [sys.executable, os.path.join(SCRIPTS, "render_specs.py"),
             spec_path, "--project-dir", out],
            capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("execution_event.py", r.stdout)
        self.assertIn("WARN", r.stdout)
        self.assertTrue(os.path.exists(hook))

    def test_doctor_residual_hook_warn_not_fail_and_wiring_kept(self):
        out = os.path.join(self.tmp.name, "doctor-rendered")
        os.makedirs(out)
        seed_path = os.path.join(out, "harness-seed.yaml")
        with open(seed_path, "w", encoding="utf-8", newline="\n") as f:
            f.write(read("examples/harness-seed.example.yaml"))
        r = subprocess.run(
            [sys.executable, os.path.join(SCRIPTS, "render_harness.py"),
             seed_path, "--project-dir", out],
            capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        hook = os.path.join(out, ".claude", "hooks",
                            "execution_event.py")
        self.assertFalse(os.path.exists(hook))
        # 훅이 없어도 doctor는 생성 기대 없이 통과한다
        d = subprocess.run(
            [sys.executable, os.path.join(SCRIPTS, "doctor.py"), out],
            capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(d.returncode, 0, d.stdout + d.stderr)
        # 구버전 잔존 훅 + 수동 배선: doctor WARN(FAIL 아님),
        # 재렌더 병합이 수동 배선을 걷어내지 않는다
        with open(hook, "w", encoding="utf-8", newline="\n") as f:
            f.write('"""harness-interview가 .claude/hooks/'
                    'execution_event.py로 생성한다."""\n')
        d = subprocess.run(
            [sys.executable, os.path.join(SCRIPTS, "doctor.py"), out],
            capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(d.returncode, 0, d.stdout + d.stderr)
        self.assertIn("WARN", d.stdout)
        self.assertIn("execution_event.py", d.stdout)
        settings_path = os.path.join(out, ".claude", "settings.json")
        with open(settings_path, encoding="utf-8") as f:
            settings = json.load(f)
        settings.setdefault("hooks", {}).setdefault(
            "SubagentStop", []).append(
                {"hooks": [{"type": "command",
                            "command": "python3 .claude/hooks/"
                                       "execution_event.py",
                            "timeout": 10}]})
        with open(settings_path, "w", encoding="utf-8",
                  newline="\n") as f:
            json.dump(settings, f, ensure_ascii=False, indent=2)
        r = subprocess.run(
            [sys.executable, os.path.join(SCRIPTS, "render_harness.py"),
             seed_path, "--project-dir", out],
            capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("execution_event.py", r.stdout)
        self.assertIn("WARN", r.stdout)
        self.assertTrue(os.path.exists(hook))
        with open(settings_path, encoding="utf-8") as f:
            self.assertIn("execution_event.py", f.read())
        d = subprocess.run(
            [sys.executable, os.path.join(SCRIPTS, "doctor.py"), out],
            capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(d.returncode, 0, d.stdout + d.stderr)
        self.assertIn("WARN", d.stdout)

    # --- 문서 동기화 -------------------------------------------------
    def test_docs_describe_static_vs_serve(self):
        for rel in ("README.md", "SKILL.md",
                    "references/generation-rules.md",
                    "references/orchestration.md"):
            text = read(rel)
            for needle in ("execution-events.jsonl", "--serve",
                           "127.0.0.1", "Ctrl+C", "에이전트 탭"):
                self.assertIn(needle, text, f"{rel}: {needle}")
        guide = read_outside("harness-interview-가이드-v0.12.13.html")
        if guide is None:
            self.skipTest("가이드가 패키지 밖에 없음")
        for needle in ("execution-events.jsonl", "--serve",
                       "127.0.0.1", "Ctrl+C", "정적 파일", "서버 접속",
                       "자동으로 열지", "에이전트 탭", "SubagentStart",
                       "SubagentStop", "선택 연동"):
            self.assertIn(needle, guide, needle)
        checklist = read_outside(
            "harness-interview-파일럿-검증-체크리스트.md")
        if checklist is not None:
            self.assertIn("--serve", checklist)
            self.assertIn("에이전트 탭", checklist)
        prompt = read_outside("harness-interview-점검-프롬프트.md")
        if prompt is not None:
            self.assertIn("--serve", prompt)
            self.assertIn("execution-events.jsonl", prompt)


if __name__ == "__main__":
    unittest.main()
