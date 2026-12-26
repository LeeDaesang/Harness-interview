"""전면검토 P1 묶음 회귀 테스트.

init_seed 생성물 파싱, depends_on 중복 키, gitignore 비밀 제외,
Claude settings deny 확장, UX 누락 봉합, git plumbing 차단,
대시보드 서버 Host 검증. 차단/허용 쌍을 함께 단언한다.
"""
import http.client
import importlib.util
import json
import os
os.environ.setdefault("PYTHONIOENCODING", "utf-8")
import subprocess
import sys
import tempfile
import threading
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPTS = os.path.join(ROOT, "scripts")
sys.path.insert(0, SCRIPTS)
import render_harness as rh  # noqa: E402
import render_specs as rs  # noqa: E402


def load(name):
    spec = importlib.util.spec_from_file_location(
        name, os.path.join(SCRIPTS, name + ".py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def load_seed():
    return rh.load_seed(os.path.join(
        ROOT, "examples", "harness-seed.example.yaml"))


class InitSeedParseTest(unittest.TestCase):
    def test_generated_seed_and_state_parse(self):
        with tempfile.TemporaryDirectory() as td:
            proj = os.path.join(td, "proj")
            r = subprocess.run(
                [sys.executable, os.path.join(SCRIPTS, "init_seed.py"),
                 proj, "demo"],
                capture_output=True, text=True, encoding="utf-8")
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            seed_path = os.path.join(proj, "harness-seed.yaml")
            # 생성물을 실제로 파싱한다 (문구 단언으로 대체하지 않음)
            seed = rh.load_seed(seed_path)
            interview = seed["interview"]
            self.assertEqual(interview["code_map_tool"], "none")
            self.assertEqual(interview["code_map_tool_name"], "")
            self.assertEqual(interview["product_kind"], "unset")
            self.assertEqual(interview["product_kind_detail"], "")
            v = subprocess.run(
                [sys.executable, os.path.join(SCRIPTS, "validate_seed.py"),
                 seed_path],
                capture_output=True, text=True, encoding="utf-8")
            self.assertNotIn("YAML 파싱 실패", v.stdout + v.stderr)
            state_path = os.path.join(
                proj, ".harness", "interview-state.yaml")
            with open(state_path, encoding="utf-8") as f:
                state_text = f.read()
            import _yaml_lite
            state = _yaml_lite.safe_load(state_text)
            self.assertEqual(state["code_map_tool"], "none")
            self.assertEqual(state["code_map_tool_name"], "")
            self.assertEqual(state["product_kind"], "unset")


class DependsOnDuplicateTest(unittest.TestCase):
    def test_tasks_depends_on_written_once(self):
        spec = {"project": "demo", "requirements": [{
            "id": "REQ-001", "title": "주문", "status": "todo",
            "requirement_kind": "development",
            "depends_on": ["REQ-000"]}]}
        text = rs.render_tasks(spec)
        self.assertEqual(text.count("depends_on:"), 1, text)
        self.assertIn('depends_on: ["REQ-000"]', text)
        snap = rs.render_snapshot(spec, {"mode": "basic"})
        self.assertEqual(snap.count("depends_on:"), 1, snap)


class GitignoreEntriesTest(unittest.TestCase):
    def test_env_and_dashboard_state_excluded(self):
        entries = rh.GITIGNORE_ENTRIES
        self.assertIn(".env*", entries)
        for example in ("!.env.example", "!.env.sample",
                        "!.env.template"):
            self.assertIn(example, entries)
            self.assertLess(entries.index(".env*"),
                            entries.index(example))
        self.assertIn(".harness/dashboard-server.json", entries)
        self.assertIn(".harness/dashboard-server.log", entries)


class ClaudeSettingsDenyTest(unittest.TestCase):
    def test_env_patterns_expanded(self):
        settings = rh.render_settings(load_seed())
        deny = settings["permissions"]["deny"]
        for pattern in ("Read(.env)", "Read(**/.env)",
                        "Read(**/.env.*)", "Edit(**/.env.*)",
                        "Write(**/.env.*)", "Read(**/.envrc)",
                        "Read(**/.envrc.*)"):
            self.assertIn(pattern, deny)
        deny_read = settings["sandbox"]["filesystem"]["denyRead"]
        self.assertIn(".env", deny_read)
        self.assertIn("**/.env", deny_read)
        self.assertIn("**/.env.*", deny_read)

    def test_no_duplicate_deny_entries(self):
        settings = rh.render_settings(load_seed())
        deny = settings["permissions"]["deny"]
        self.assertEqual(len(deny), len(set(deny)), deny)


def dev_req(**over):
    req = {
        "id": "REQ-001", "title": "주문 목록 조회", "priority": "must",
        "requirement_kind": "development",
        "scope_out": ["배송 추적 조회 제외"],
        "exceptions": [{"id": "EXC-001", "text": "없는 주문은 404"}],
        "acceptance": [{"id": "AC-001", "format": "checklist",
                        "checklist": ["본인 주문 조회 시 200 반환"],
                        "verifies": ["EXC-001"],
                        "verification": ["TEST-001"]}],
        "tests": [{"id": "TEST-001", "path": "tests/test_order.py"}],
    }
    req.update(over)
    return req


def spec_seed(reqs=None, **over):
    base = {"problem": "주문 문의가 많다", "users": ["고객"],
            "scope_in": ["주문 조회"], "scope_out": ["배송 추적"],
            "nonfunctional": ["REQ-001: 응답 p95 300ms 이하"],
            "requirements": reqs if reqs is not None else [dev_req()]}
    base.update(over)
    return base


class UxGapTest(unittest.TestCase):
    def setUp(self):
        self.schema = load("_spec_schema")
        self.req_check = load("req_check")

    def findings(self, s):
        return self.req_check._perspective_decision_findings(s, {})

    def test_screen_form_not_applicable_design_is_p1(self):
        # ux_depth 미기록 + 그럴듯한 사유로 통과하던 경로
        s = spec_seed(
            product_direction={"form": "web",
                               "architecture": "monolith"},
            perspective_reviews=[{
                "perspective": "design", "status": "not_applicable",
                "reason": "기존 디자인 시스템 재사용, 신규 흐름 없음",
                "requirements": []}])
        hits = [f for f in self.findings(s)
                if f["severity"] == "P1"
                and f["code"] == "ux-depth-mismatch"]
        self.assertTrue(hits, self.findings(s))

    def test_screen_form_not_applicable_depth_is_p1(self):
        s = spec_seed(
            product_direction={"form": "mobile-app",
                               "architecture": "monolith"},
            interview={"ux_depth": "not_applicable"},
            perspective_reviews=[{
                "perspective": "design", "status": "not_applicable",
                "reason": "기존 디자인 시스템 재사용, 신규 흐름 없음",
                "requirements": []}])
        hits = [f for f in self.findings(s)
                if f["severity"] == "P1"
                and f["code"] == "ux-depth-mismatch"]
        self.assertTrue(hits, self.findings(s))

    def test_no_screen_form_not_applicable_still_allowed(self):
        s = spec_seed(
            product_direction={"form": "api",
                               "architecture": "monolith"},
            interview={"ux_depth": "not_applicable"},
            perspective_reviews=[{
                "perspective": "design", "status": "not_applicable",
                "reason": "API 전용 변경이라 신규 화면 흐름이 없다",
                "requirements": []}])
        hits = [f for f in self.findings(s)
                if f["code"] == "ux-depth-mismatch"]
        self.assertFalse(hits, self.findings(s))

    def test_page_screen_keywords_are_design_signal(self):
        for title in ("로그인 페이지 개선", "대시보드 화면 개편",
                      "회원가입 페이지 추가", "화면 전환 속도 개선",
                      "login page redesign"):
            s = spec_seed(reqs=[dev_req(title=title)])
            signals = self.schema.conditional_perspective_signals(s)
            self.assertIn("design", signals, title)


class HookCase(unittest.TestCase):
    def setUp(self):
        self.seed = load_seed()
        self._td = tempfile.TemporaryDirectory()
        self.td = self._td.name
        self.hook = os.path.join(self.td, "protect_paths.py")
        with open(self.hook, "w", encoding="utf-8", newline="\n") as f:
            f.write(rh.render_protect_paths(self.seed))
        os.makedirs(os.path.join(self.td, "src"))
        with open(os.path.join(self.td, "src", "app.py"), "w",
                  encoding="utf-8") as f:
            f.write("VALUE = 1\n")
        with open(os.path.join(self.td, ".env"), "w",
                  encoding="utf-8") as f:
            f.write("DUMMY_SECRET=1\n")
        self.git("init", "-q")
        self.git("config", "user.email", "test@example.com")
        self.git("config", "user.name", "test")
        self.git("add", "-f", "src/app.py", ".env")
        self.git("commit", "-qm", "init")
        self.env_blob = self.git(
            "rev-parse", "HEAD:.env").stdout.strip()
        self.app_blob = self.git(
            "rev-parse", "HEAD:src/app.py").stdout.strip()

    def git(self, *args):
        proc = subprocess.run(["git", *args], cwd=self.td,
                              capture_output=True, text=True,
                              encoding="utf-8")
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        return proc

    def tearDown(self):
        self._td.cleanup()

    def bash(self, cmd):
        proc = subprocess.run(
            [sys.executable, self.hook],
            input=json.dumps({"tool_name": "Bash",
                              "tool_input": {"command": cmd}}),
            capture_output=True, text=True, encoding="utf-8",
            cwd=self.td)
        return proc.returncode, proc.stderr

    def assertBlocked(self, cmd):
        code, err = self.bash(cmd)
        self.assertEqual(code, 2, cmd + " / " + err)

    def assertAllowed(self, cmd):
        code, err = self.bash(cmd)
        self.assertEqual(code, 0, cmd + " / " + err)


class GitPlumbingTest(HookCase):
    def test_diff_tree_patch_blocked(self):
        self.assertBlocked("git diff-tree -p HEAD")
        self.assertBlocked("git diff-tree --patch HEAD")
        self.assertBlocked("git diff-tree -p --root HEAD")

    def test_diff_tree_safe_allowed(self):
        self.assertAllowed("git diff-tree HEAD")
        self.assertAllowed("git diff-tree --stat HEAD")
        self.assertAllowed("git diff-tree --name-only -p HEAD")
        self.assertAllowed("git diff-tree -p HEAD -- src")

    def test_cat_file_env_blob_blocked(self):
        self.assertBlocked(f"git cat-file -p {self.env_blob}")
        self.assertBlocked("git cat-file -p HEAD:.env")
        self.assertBlocked("git cat-file --batch")

    def test_cat_file_safe_allowed(self):
        self.assertAllowed(f"git cat-file -p {self.app_blob}")
        self.assertAllowed("git cat-file -p HEAD")
        self.assertAllowed(f"git cat-file -t {self.env_blob}")
        self.assertAllowed("git cat-file -p HEAD:src/app.py")


class DashboardHostTest(unittest.TestCase):
    def test_host_validation(self):
        with tempfile.TemporaryDirectory() as td:
            runner = os.path.join(td, "runner.py")
            with open(runner, "w", encoding="utf-8") as f:
                f.write(
                    "import sys\n"
                    f"sys.path.insert(0, {SCRIPTS!r})\n"
                    "import pm_report_template as pm\n"
                    f"pm.serve_dashboard({td!r}, 0, "
                    "lambda: ({'project': 'demo'}, None))\n")
            proc = subprocess.Popen(
                [sys.executable, runner],
                stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                text=True, encoding="utf-8")
            try:
                import time
                port = None
                state_path = os.path.join(
                    td, ".harness", "dashboard-server.json")
                for _ in range(100):
                    if os.path.exists(state_path):
                        with open(state_path, encoding="utf-8") as f:
                            port = int(json.load(f)["port"])
                        break
                    if proc.poll() is not None:
                        break
                    time.sleep(0.05)
                self.assertIsNotNone(
                    port, proc.stdout.read() if proc.poll() else "")
                for host, expected in (
                        (f"127.0.0.1:{port}", 200),
                        (f"localhost:{port}", 200),
                        (f"evil.example:{port}", 403),
                        ("evil.example", 403)):
                    conn = http.client.HTTPConnection(
                        "127.0.0.1", port, timeout=5)
                    conn.putrequest("GET", "/api/health",
                                    skip_host=True)
                    conn.putheader("Host", host)
                    conn.endheaders()
                    resp = conn.getresponse()
                    resp.read()
                    conn.close()
                    self.assertEqual(resp.status, expected, host)
            finally:
                proc.terminate()
                try:
                    proc.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    proc.kill()


if __name__ == "__main__":
    unittest.main()
