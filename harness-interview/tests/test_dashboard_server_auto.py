"""대시보드 로컬 서버 세션 시작 자동 실행 (브라우저 자동 열기 없음).

- pm.dashboard_server auto(기본)/off, pm.mode=none이면 서버 없음
- SessionStart 훅이 pm_report.py --ensure-server를 실행해 주소만 출력
- 이미 떠 있으면 중복 실행하지 않고, 다른 프로젝트가 포트를 쓰면 다음 포트
- --server-status/--stop-server로 확인·종료 (신원 확인 후에만 종료)
"""
import json
import os
os.environ.setdefault("PYTHONIOENCODING", "utf-8")
import re
import socket
import subprocess
import sys
import tempfile
import unittest
import urllib.request
from pathlib import Path

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPTS = os.path.join(ROOT, "scripts")
EXAMPLE_SEED = os.path.join(ROOT, "examples", "harness-seed.example.yaml")


def run(script, *args, cwd=None):
    return subprocess.run(
        [sys.executable, os.path.join(SCRIPTS, script), *args],
        capture_output=True, text=True, encoding="utf-8", cwd=cwd)


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


class DashboardServerAutoTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.proj = os.path.join(self.tmp.name, "proj")
        os.makedirs(self.proj)
        with open(EXAMPLE_SEED, encoding="utf-8") as f:
            self.seed_text = f.read()
        self.started = []  # (script, proj) 종료 정리용

    def tearDown(self):
        for script, proj in self.started:
            subprocess.run([sys.executable, script, "--project-dir", proj,
                            "--stop-server"],
                           capture_output=True, text=True, encoding="utf-8")
        self.tmp.cleanup()

    def seed_with_pm(self, mode="basic", server=None, nag="summary"):
        text = re.sub(r"(?m)^pm:\n(?:  .*\n)+", "", self.seed_text)
        block = ("pm:\n"
                 f"  mode: {mode}\n"
                 "  report_path: docs/pm-report.md\n"
                 "  overdue_warn_days: 3\n")
        if server is not None:
            block += f"  dashboard_server: {server}\n"
        if nag is not None:
            block += f"  nag_on_start: {nag}\n"
        return text.replace("agents:\n", block + "agents:\n", 1)

    def render(self, text, proj=None):
        proj = proj or self.proj
        os.makedirs(proj, exist_ok=True)
        seed = os.path.join(proj, "harness-seed.yaml")
        with open(seed, "w", encoding="utf-8", newline="\n") as f:
            f.write(text)
        return run("render_harness.py", seed, "--project-dir", proj)

    def hook_texts(self, proj=None):
        proj = proj or self.proj
        out = {}
        for name, rel in (("claude", ".claude/settings.json"),
                          ("codex", ".codex/hooks.json")):
            path = os.path.join(proj, rel)
            out[name] = Path(path).read_text(encoding="utf-8") \
                if os.path.exists(path) else ""
        return out

    def policy_pm(self, proj=None):
        proj = proj or self.proj
        with open(os.path.join(proj, ".harness", "policy.json"),
                  encoding="utf-8") as f:
            return json.load(f)["pm"]

    def pm_report(self, proj, *args):
        script = os.path.join(proj, "scripts", "pm_report.py")
        return subprocess.run(
            [sys.executable, script, "--project-dir", proj, *args],
            capture_output=True, text=True, encoding="utf-8", cwd=proj)

    def test_default_auto_wires_session_hook_and_policy(self):
        r = self.render(self.seed_with_pm())
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        for text in self.hook_texts().values():
            self.assertIn("pm_report.py", text)
            self.assertIn("--ensure-server", text)
            self.assertIn("nag_on_start.py", text)  # 잔소리 유지
            self.assertNotIn("dashboard_on_start.py", text)  # 구 자동열기 아님
        self.assertEqual(self.policy_pm()["dashboard_server"], "auto")
        body = Path(os.path.join(self.proj, "CLAUDE.md")).read_text(
            encoding="utf-8")
        self.assertIn("dashboard_server=auto", body)
        self.assertIn("브라우저는 자동으로 열지 않는다", body)
        self.assertIn("--stop-server", body)
        d = run("doctor.py", self.proj)
        self.assertEqual(d.returncode, 0, d.stdout)
        self.assertIn("대시보드 서버", d.stdout)

    def test_off_and_none_do_not_wire_server(self):
        r = self.render(self.seed_with_pm(server="off"))
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        for text in self.hook_texts().values():
            self.assertNotIn("--ensure-server", text)
            self.assertIn("nag_on_start.py", text)
        self.assertEqual(self.policy_pm()["dashboard_server"], "off")
        # off여도 수동 --serve는 그대로 쓸 수 있다
        body = Path(os.path.join(self.proj, "CLAUDE.md")).read_text(
            encoding="utf-8")
        self.assertIn("--serve", body)
        d = run("doctor.py", self.proj)
        self.assertEqual(d.returncode, 0, d.stdout)

        none_proj = os.path.join(self.tmp.name, "none-proj")
        r = self.render(self.seed_with_pm(mode="none"), proj=none_proj)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertFalse(os.path.exists(
            os.path.join(none_proj, "scripts", "pm_report.py")))
        for text in self.hook_texts(none_proj).values():
            self.assertNotIn("--ensure-server", text)

    def test_invalid_dashboard_server_rejected(self):
        seed = os.path.join(self.proj, "harness-seed.yaml")
        with open(seed, "w", encoding="utf-8", newline="\n") as f:
            f.write(self.seed_with_pm(server="always"))
        v = run("validate_seed.py", seed)
        self.assertNotEqual(v.returncode, 0, v.stdout + v.stderr)
        self.assertIn("dashboard_server", v.stdout + v.stderr)

    def test_ensure_starts_once_and_stop_works(self):
        r = self.render(self.seed_with_pm())
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        script = os.path.join(self.proj, "scripts", "pm_report.py")
        self.started.append((script, self.proj))
        port = free_port()
        first = self.pm_report(self.proj, "--ensure-server",
                               "--port", str(port))
        self.assertEqual(first.returncode, 0, first.stdout + first.stderr)
        self.assertIn(f"http://127.0.0.1:{port}/", first.stdout)
        with urllib.request.urlopen(
                f"http://127.0.0.1:{port}/api/health", timeout=5) as resp:
            health = json.loads(resp.read().decode("utf-8"))
        self.assertEqual(health["service"], "harness-interview-dashboard")
        self.assertTrue(health["project_id"])
        self.assertEqual(health["port"], port)
        # 두 번째 세션 시작: 중복 실행 없이 같은 주소·같은 pid
        second = self.pm_report(self.proj, "--ensure-server",
                                "--port", str(port))
        self.assertEqual(second.returncode, 0, second.stdout + second.stderr)
        self.assertIn(f"http://127.0.0.1:{port}/", second.stdout)
        status = self.pm_report(self.proj, "--server-status")
        self.assertEqual(status.returncode, 0, status.stdout + status.stderr)
        self.assertIn(str(health["pid"]), status.stdout)
        self.assertIn(f"http://127.0.0.1:{port}/", status.stdout)
        stop = self.pm_report(self.proj, "--stop-server")
        self.assertEqual(stop.returncode, 0, stop.stdout + stop.stderr)
        status = self.pm_report(self.proj, "--server-status")
        self.assertIn("실행 중이 아닙니다", status.stdout)

    def test_other_project_port_conflict_uses_next_port(self):
        port = free_port()
        other = os.path.join(self.tmp.name, "other")
        for proj in (self.proj, other):
            r = self.render(self.seed_with_pm(), proj=proj)
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            self.started.append(
                (os.path.join(proj, "scripts", "pm_report.py"), proj))
        first = self.pm_report(self.proj, "--ensure-server",
                               "--port", str(port))
        self.assertIn(f"http://127.0.0.1:{port}/", first.stdout)
        second = self.pm_report(other, "--ensure-server",
                                "--port", str(port))
        self.assertEqual(second.returncode, 0, second.stdout + second.stderr)
        m = re.search(r"http://127\.0\.0\.1:(\d+)/", second.stdout)
        self.assertIsNotNone(m, second.stdout)
        self.assertNotEqual(int(m.group(1)), port)

    def test_ensure_respects_off_config(self):
        r = self.render(self.seed_with_pm(server="off"))
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        port = free_port()
        out = self.pm_report(self.proj, "--ensure-server",
                             "--port", str(port))
        self.assertEqual(out.returncode, 0, out.stdout + out.stderr)
        self.assertNotIn("http://127.0.0.1:", out.stdout)
        status = self.pm_report(self.proj, "--server-status")
        self.assertIn("실행 중이 아닙니다", status.stdout)

    def test_doctor_detects_missing_or_unexpected_wiring(self):
        r = self.render(self.seed_with_pm())
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        settings = os.path.join(self.proj, ".claude", "settings.json")
        data = json.loads(Path(settings).read_text(encoding="utf-8"))
        hooks = data["hooks"]["SessionStart"]
        data["hooks"]["SessionStart"] = [
            h for h in hooks
            if "--ensure-server" not in json.dumps(h)]
        with open(settings, "w", encoding="utf-8", newline="\n") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
        d = run("doctor.py", self.proj)
        self.assertNotEqual(d.returncode, 0, d.stdout)
        self.assertIn("대시보드 서버", d.stdout)


if __name__ == "__main__":
    unittest.main()
