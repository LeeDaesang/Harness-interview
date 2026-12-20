"""v0.9.4: cp949 출력 크래시 공통 처리, traceability 계약 정정+경고,
doctor sandbox/훅 Python 보고, 대시보드 열기 종료 코드 확인."""
import importlib.util
import os
os.environ.setdefault("PYTHONIOENCODING", "utf-8")
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPTS = os.path.join(ROOT, "scripts")
EXAMPLE_SEED = os.path.join(ROOT, "examples", "harness-seed.example.yaml")
sys.path.insert(0, SCRIPTS)


def read(rel):
    with open(os.path.join(ROOT, rel), encoding="utf-8") as f:
        return f.read()


def run_cp949(script, *args, cwd=None, stdin=None):
    env = dict(os.environ, PYTHONIOENCODING="cp949")
    return subprocess.run(
        [sys.executable, os.path.join(SCRIPTS, script), *args],
        capture_output=True, cwd=cwd, env=env,
        input=stdin.encode("utf-8") if stdin else None)


class Cp949OutputTest(unittest.TestCase):
    def test_validate_seed_cp949_no_crash(self):
        r = run_cp949("validate_seed.py", EXAMPLE_SEED)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        out = r.stdout.decode("utf-8")  # UTF-8로 재구성됐어야 한다
        self.assertIn("—", out)

    def test_doctor_cp949_no_crash(self):
        with tempfile.TemporaryDirectory() as proj:
            r = run_cp949("doctor.py", proj)
        self.assertNotIn(b"UnicodeEncodeError", r.stdout + r.stderr)
        r.stdout.decode("utf-8")

    def test_all_entry_points_reconfigure_utf8(self):
        import glob
        for path in sorted(glob.glob(os.path.join(SCRIPTS, "*.py"))):
            name = os.path.basename(path)
            with open(path, encoding="utf-8") as f:
                text = f.read()
            self.assertTrue(
                "ensure_python_version" in text
                or "ensure_utf8_output" in text
                or "reconfigure" in text,
                f"{name}에 UTF-8 출력 재구성이 없음")

    def test_generated_hooks_reconfigure_utf8(self):
        with tempfile.TemporaryDirectory() as proj:
            seed = os.path.join(proj, "harness-seed.yaml")
            with open(EXAMPLE_SEED, encoding="utf-8") as f:
                text = f.read()
            with open(seed, "w", encoding="utf-8", newline="\n") as f:
                f.write(text)
            r = subprocess.run(
                [sys.executable, os.path.join(SCRIPTS, "render_harness.py"),
                 seed, "--project-dir", proj],
                capture_output=True, text=True, encoding="utf-8")
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            for rel in (".claude/hooks/protect_paths.py",
                        ".claude/hooks/precompact_handoff.py",
                        "scripts/nag_on_start.py",
                        "scripts/pm_report.py"):
                with open(os.path.join(proj, rel), encoding="utf-8") as f:
                    self.assertIn("reconfigure", f.read(), rel)
            # 보호 훅을 cp949 환경에서 실행: 차단 메시지가 UTF-8로 나와야 한다
            env = dict(os.environ, PYTHONIOENCODING="cp949")
            hook = subprocess.run(
                [sys.executable,
                 os.path.join(proj, ".claude/hooks/protect_paths.py")],
                capture_output=True, env=env,
                input=b'{"tool_name": "Read", "tool_input": '
                      b'{"file_path": ".env"}}')
            self.assertEqual(hook.returncode, 2, hook.stdout + hook.stderr)
            self.assertNotIn(b"UnicodeEncodeError",
                             hook.stdout + hook.stderr)
            (hook.stdout + hook.stderr).decode("utf-8")


class TraceabilityContractTest(unittest.TestCase):
    def test_docs_do_not_promise_auto_registration(self):
        text = read(os.path.join("references", "requirement-create.md"))
        self.assertNotIn("새 REQ 행이 등록되는지", text)
        self.assertIn("자동 등록하지 않", text)
        rules = read(os.path.join("references", "generation-rules.md"))
        self.assertIn("자동 등록하지 않", rules)

    def _render_example(self, proj):
        seed = os.path.join(proj, "harness-seed.yaml")
        with open(EXAMPLE_SEED, encoding="utf-8") as f:
            text = f.read()
        with open(seed, "w", encoding="utf-8", newline="\n") as f:
            f.write(text)
        r = subprocess.run(
            [sys.executable, os.path.join(SCRIPTS, "render_harness.py"),
             seed, "--project-dir", proj],
            capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)

    def test_doctor_warns_traceability_mismatch(self):
        with tempfile.TemporaryDirectory() as proj:
            self._render_example(proj)
            with open(os.path.join(proj, "spec-seed.yaml"), "w",
                      encoding="utf-8", newline="\n") as f:
                f.write("project: 샘플\nrequirements:\n"
                        "  - {id: REQ-001, title: \"첫 요구\", "
                        "acceptance: [\"응답 200ms 이내\"]}\n")
            d = subprocess.run(
                [sys.executable, os.path.join(SCRIPTS, "doctor.py"), proj],
                capture_output=True, text=True, encoding="utf-8")
            self.assertIn("FAIL 0", d.stdout, d.stdout)
            warn_lines = [ln for ln in d.stdout.splitlines()
                          if ln.startswith("WARN") and "traceability" in ln]
            self.assertTrue(warn_lines, d.stdout)
            self.assertIn("REQ-001", warn_lines[0])

    def test_req_check_flags_traceability_mismatch(self):
        with tempfile.TemporaryDirectory() as proj:
            spec = os.path.join(proj, "spec-seed.yaml")
            with open(spec, "w", encoding="utf-8", newline="\n") as f:
                f.write(
                    "project: 샘플\n"
                    "problem: \"주문 조회가 느리다\"\n"
                    "users: [\"운영자\"]\n"
                    "scope: \"조회 화면\"\n"
                    "requirements:\n"
                    "  - id: REQ-001\n"
                    "    title: \"주문 조회 성능\"\n"
                    "    priority: must\n"
                    "    acceptance: [\"p95 응답 200ms 이내, 보안 인증 유지, "
                    "데이터 소유 경계 유지, KPI 지표 기록\"]\n")
            with open(os.path.join(proj, "traceability.yaml"), "w",
                      encoding="utf-8", newline="\n") as f:
                f.write("requirements: []\n")
            r = subprocess.run(
                [sys.executable, os.path.join(SCRIPTS, "req_check.py"),
                 spec, "--json"],
                capture_output=True, text=True, encoding="utf-8")
            self.assertIn("traceability", r.stdout)
            self.assertIn("REQ-001", r.stdout)


class DoctorReportTest(unittest.TestCase):
    def test_sandbox_wording_and_windows_note(self):
        import doctor
        note = doctor.sandbox_platform_note("Windows")
        self.assertIn("Windows", note)
        self.assertIn("미활성", note)
        self.assertIsNone(doctor.sandbox_platform_note("Linux"))
        src = read(os.path.join("scripts", "doctor.py"))
        self.assertIn("sandbox 설정 반영", src)
        self.assertIn("실제 강제", src)

    def test_hook_python_problems(self):
        import doctor
        cmds = ['python3 "${CLAUDE_PROJECT_DIR:-.}/.claude/hooks/'
                'protect_paths.py"',
                'bash "${CLAUDE_PROJECT_DIR:-.}/.claude/hooks/'
                'stop_verify.sh"']
        import subprocess as _sp
        # runner도 목 처리한다: which만 목이면 Windows에서
        # /usr/bin/python3 실행이 WinError 2로 실패해 테스트가 깨진다.
        ok_runner = lambda *a, **k: _sp.CompletedProcess(
            a[0] if a else [], 0, stdout="Python 3.12.0\n", stderr="")
        self.assertEqual(
            doctor.hook_python_problems(
                cmds, which=lambda n: "/usr/bin/" + n,
                runner=ok_runner),
            [])
        problems = doctor.hook_python_problems(
            cmds, which=lambda n: None, runner=ok_runner)
        self.assertTrue(any("python3" in p for p in problems), problems)


class Version094Test(unittest.TestCase):
    def test_version_094(self):
        self.assertIn("0.10.0", read("README.md"))
        self.assertIn("버전: 0.10.0", read("SKILL.md"))
        self.assertIn('SKILL_VERSION = "0.10.0"',
                      read(os.path.join("scripts", "render_harness.py")))
        self.assertIn("## 0.9.4", read("CHANGELOG.md"))


if __name__ == "__main__":
    unittest.main()
