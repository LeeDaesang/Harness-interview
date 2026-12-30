"""v0.9.3: 세션 시작 잔소리(pm.nag_on_start off/summary/detail).

대시보드 자동실행은 없고 잔소리만 SessionStart에 배선되며, 구버전 seed는 summary 기본.
항목이 없으면 무출력, 실패해도 세션 시작을 막지 않는다(exit 0).
"""
import json
import os
os.environ.setdefault("PYTHONIOENCODING", "utf-8")
import re
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPTS = os.path.join(ROOT, "scripts")
EXAMPLE_SEED = os.path.join(ROOT, "examples", "harness-seed.example.yaml")


def run(script, *args, cwd=None, env=None):
    return subprocess.run(
        [sys.executable, os.path.join(SCRIPTS, script), *args],
        capture_output=True, text=True, encoding="utf-8", cwd=cwd, env=env)


# 기준일 2026-12-17: 초과 2(REQ-001 7일, REQ-002 2일), 장기 차단 1
# (REQ-003 6일째), 담당 미정 1(REQ-004), 임박 1(REQ-005, 2일 뒤).
# REQ-006은 차단 2일째라 장기 아님, REQ-007은 완료라 전부 제외.
SPEC = """project: 샘플
pm:
  mode: basic
requirements:
  - {id: REQ-001, title: "오래된 초과", owner: alice, due: "2026-12-10", status: in-progress}
  - {id: REQ-002, title: "최근 초과", owner: bob, due: "2026-12-15", status: todo}
  - {id: REQ-003, title: "장기 차단", owner: alice, due: "2026-12-31", status: blocked, blocked_since: "2026-12-11"}
  - {id: REQ-004, title: "담당 없음", due: "2026-12-31", status: todo}
  - {id: REQ-005, title: "임박", owner: bob, due: "2026-12-19", status: todo}
  - {id: REQ-006, title: "단기 차단", owner: bob, due: "2026-12-31", status: blocked, blocked_since: "2026-12-15"}
  - {id: REQ-007, title: "완료 초과", due: "2026-12-01", status: done}
"""

CLEAN_SPEC = """project: 샘플
pm:
  mode: basic
requirements:
  - {id: REQ-001, title: "정상", owner: alice, due: "2027-01-31", status: in-progress}
"""


class NagTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.proj = os.path.join(self.tmp.name, "proj")
        os.makedirs(self.proj)
        with open(EXAMPLE_SEED, encoding="utf-8") as f:
            self.seed_text = f.read()

    def tearDown(self):
        self.tmp.cleanup()

    def seed_with_pm(self, mode="basic", dashboard=None, nag=None):
        text = re.sub(r"(?m)^pm:\n(?:  .*\n)+", "", self.seed_text)
        block = ("pm:\n"
                 f"  mode: {mode}\n"
                 "  report_path: docs/pm-report.md\n"
                 "  overdue_warn_days: 3\n")
        if dashboard is not None:
            block += f"  dashboard_on_start: {dashboard}\n"
            if dashboard == "update-open":
                block += "  dashboard_on_start_consent: explicit\n"
        if nag is not None:
            block += f"  nag_on_start: {nag}\n"
        return text.replace("agents:\n", block + "agents:\n", 1)

    def render(self, text):
        seed = os.path.join(self.proj, "harness-seed.yaml")
        with open(seed, "w", encoding="utf-8", newline="\n") as f:
            f.write(text)
        return run("render_harness.py", seed, "--project-dir", self.proj)

    def doctor(self):
        return run("doctor.py", self.proj)

    def policy_pm(self):
        with open(os.path.join(self.proj, ".harness", "policy.json"),
                  encoding="utf-8") as f:
            return json.load(f)["pm"]

    def write_spec(self, text=SPEC):
        with open(os.path.join(self.proj, "spec-seed.yaml"), "w",
                  encoding="utf-8", newline="\n") as f:
            f.write(text)

    def run_nag(self, today="2026-12-17"):
        script = os.path.join(self.proj, "scripts", "nag_on_start.py")
        return subprocess.run(
            [sys.executable, script, "--project-dir", self.proj,
             "--today", today],
            capture_output=True, text=True, encoding="utf-8", cwd=self.proj)

    def hook_texts(self):
        out = {}
        for name, rel in (("claude", ".claude/settings.json"),
                          ("codex", ".codex/hooks.json")):
            path = os.path.join(self.proj, rel)
            if os.path.exists(path):
                with open(path, encoding="utf-8") as fh:
                    out[name] = fh.read()
            else:
                out[name] = ""
        return out

    def test_summary_output_counts_oldest_next_action(self):
        r = self.render(self.seed_with_pm(dashboard="off", nag="summary"))
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.write_spec()
        n = self.run_nag()
        self.assertEqual(n.returncode, 0, n.stdout + n.stderr)
        self.assertIn("기한 초과 2건", n.stdout)
        self.assertIn("REQ-001", n.stdout)          # 가장 오래된 항목
        self.assertIn("7일 초과", n.stdout)
        self.assertIn("장기 차단 1건", n.stdout)
        self.assertIn("REQ-003", n.stdout)
        self.assertIn("담당 미정 1건", n.stdout)
        self.assertIn("기한 임박 1건", n.stdout)
        self.assertIn("다음 행동", n.stdout)
        self.assertNotIn("REQ-006", n.stdout)       # 차단 2일째는 장기 아님
        self.assertNotIn("REQ-007", n.stdout)       # 완료 제외
        # summary는 짧다: 요약 + 다음 행동 두 줄 이하
        self.assertLessEqual(len(n.stdout.strip().splitlines()), 2)

    def test_detail_lists_items(self):
        r = self.render(self.seed_with_pm(dashboard="off", nag="detail"))
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.write_spec()
        n = self.run_nag()
        self.assertEqual(n.returncode, 0, n.stdout + n.stderr)
        for rid in ("REQ-001", "REQ-002", "REQ-003", "REQ-004", "REQ-005"):
            self.assertIn(rid, n.stdout)
        self.assertIn("다음 행동", n.stdout)
        self.assertGreater(len(n.stdout.strip().splitlines()), 2)

    def test_no_items_no_output_and_no_ledger_silent(self):
        r = self.render(self.seed_with_pm(dashboard="off", nag="summary"))
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        # 원장 없음: 조용히 건너뜀
        n = self.run_nag()
        self.assertEqual(n.returncode, 0)
        self.assertEqual(n.stdout, "")
        # 항목 없음: 무출력
        self.write_spec(CLEAN_SPEC)
        n = self.run_nag()
        self.assertEqual(n.returncode, 0)
        self.assertEqual(n.stdout, "")

    def test_long_blocked_threshold_three_days(self):
        r = self.render(self.seed_with_pm(dashboard="off", nag="summary"))
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        spec = ("project: 샘플\npm:\n  mode: basic\nrequirements:\n"
                '  - {id: REQ-010, title: "차단 3일째", owner: alice, '
                'due: "2026-12-31", status: blocked, '
                'blocked_since: "2026-12-14"}\n')
        self.write_spec(spec)
        n = self.run_nag()  # 2026-12-17 기준 정확히 3일
        self.assertIn("장기 차단 1건", n.stdout)
        n = self.run_nag(today="2026-12-16")  # 2일째는 아직 아님
        self.assertEqual(n.stdout, "")

    def test_nag_wired_both_hosts_no_dashboard_autorun(self):
        # 잔소리만 양쪽 호스트에 배선되고 대시보드 자동실행은 없다
        # (구버전 dashboard_on_start 값이 있어도 무시).
        r = self.render(self.seed_with_pm(dashboard="update-open",
                                          nag="summary"))
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        hooks = self.hook_texts()
        for text in hooks.values():
            self.assertIn("nag_on_start.py", text)
            self.assertNotIn("dashboard_on_start.py", text)
        self.assertTrue(os.path.exists(
            os.path.join(self.proj, "scripts", "nag_on_start.py")))
        self.assertEqual(self.policy_pm()["nag_on_start"], "summary")
        self.assertNotIn("dashboard_on_start", self.policy_pm())
        self.assertEqual(self.doctor().returncode, 0,
                         self.doctor().stdout)
        # 잔소리 off: 배선 제거, 남은 스크립트는 doctor FAIL (자동 삭제 안 함)
        r = self.render(self.seed_with_pm(nag="off"))
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        for text in self.hook_texts().values():
            self.assertNotIn("nag_on_start.py", text)
            self.assertNotIn("dashboard_on_start.py", text)
        self.assertEqual(self.policy_pm()["nag_on_start"], "off")
        self.assertNotEqual(self.doctor().returncode, 0)
        os.remove(os.path.join(self.proj, "scripts", "nag_on_start.py"))
        self.assertEqual(self.render(
            self.seed_with_pm(nag="off")).returncode, 0)
        self.assertEqual(self.doctor().returncode, 0, self.doctor().stdout)

    def test_legacy_seed_defaults_summary(self):
        # nag_on_start 없는 구버전 seed: summary 기본 (출력만이라 동의 게이트 없음)
        r = self.render(self.seed_with_pm())
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(self.policy_pm()["nag_on_start"], "summary")
        self.assertIn("nag_on_start.py", self.hook_texts()["claude"])
        self.assertEqual(self.doctor().returncode, 0, self.doctor().stdout)

    def test_invalid_nag_value_rejected(self):
        seed = os.path.join(self.proj, "harness-seed.yaml")
        with open(seed, "w", encoding="utf-8", newline="\n") as f:
            f.write(self.seed_with_pm(nag="banana"))
        self.assertNotEqual(run("validate_seed.py", seed).returncode, 0)

    def test_doctor_detects_nag_hook_removal(self):
        r = self.render(self.seed_with_pm(dashboard="off", nag="detail"))
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(self.doctor().returncode, 0, self.doctor().stdout)
        # settings에서 잔소리 훅만 제거하면 doctor FAIL
        path = os.path.join(self.proj, ".claude", "settings.json")
        with open(path, encoding="utf-8") as f:
            settings = json.load(f)
        settings["hooks"].pop("SessionStart", None)
        with open(path, "w", encoding="utf-8", newline="\n") as f:
            json.dump(settings, f, ensure_ascii=False, indent=2)
        d = self.doctor()
        self.assertNotEqual(d.returncode, 0)
        self.assertIn("nag_on_start", d.stdout)

    def test_version_and_docs_sync(self):
        def read(rel):
            with open(os.path.join(ROOT, rel), encoding="utf-8") as f:
                return f.read()
        self.assertIn('SKILL_VERSION = "0.12.29"',
                      read("scripts/render_harness.py"))
        self.assertIn("0.12.29", read("README.md"))
        self.assertIn("버전: 0.12.29", read("SKILL.md"))
        self.assertIn("## 0.9.3", read("CHANGELOG.md"))
        for rel in ("README.md", "SKILL.md",
                    "references/interview-dimensions.md",
                    "references/harness-seed-schema.md",
                    "references/generation-rules.md",
                    "examples/harness-seed.example.yaml"):
            self.assertIn("nag_on_start", read(rel), rel)


if __name__ == "__main__":
    unittest.main()
