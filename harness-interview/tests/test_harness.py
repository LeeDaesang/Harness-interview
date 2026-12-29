#!/usr/bin/env python3
"""harness-interview 1.2.0 자동 테스트 (표준 라이브러리만 사용).

실행: python3 -m unittest discover -s tests -v   (패키지 루트에서)
"""
import hashlib
import json
import os
os.environ.setdefault("PYTHONIOENCODING", "utf-8")  # Windows 한국어 로케일(cp949) 자식 출력 고정
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPTS = os.path.join(ROOT, "scripts")
EXAMPLE_SEED = os.path.join(ROOT, "examples", "harness-seed.example.yaml")


def run(script, *args, cwd=None):
    return subprocess.run(
        [sys.executable, os.path.join(SCRIPTS, script), *args],
        capture_output=True, text=True, encoding="utf-8", cwd=cwd)


class HarnessTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.proj = os.path.join(self.tmp.name, "proj")
        os.makedirs(self.proj)
        with open(EXAMPLE_SEED, encoding="utf-8") as f:
            self.seed_text = f.read()

    def tearDown(self):
        self.tmp.cleanup()

    def write_seed(self, text=None):
        path = os.path.join(self.proj, "harness-seed.yaml")
        with open(path, "w", encoding="utf-8") as f:
            f.write(text if text is not None else self.seed_text)
        return path

    def render(self, text=None, *extra):
        seed = self.write_seed(text)
        return run("render_harness.py", seed, "--project-dir", self.proj, *extra)

    def doctor(self, where=None):
        return run("doctor.py", where or self.proj)

    def hashes(self):
        out = {}
        for base, _dirs, files in os.walk(self.proj):
            if ".harness-backup" in base:
                continue
            for name in files:
                p = os.path.join(base, name)
                with open(p, "rb") as fh:
                    out[os.path.relpath(p, self.proj)] = hashlib.sha256(
                        fh.read()).hexdigest()
        return out

    # --- 핵심 흐름 -----------------------------------------------------
    def test_example_render_and_doctor(self):
        r = self.render()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        d = self.doctor()
        self.assertEqual(d.returncode, 0, d.stdout + d.stderr)
        self.assertIn("FAIL 0", d.stdout)

    def test_rerender_idempotent(self):
        self.assertEqual(self.render().returncode, 0)
        before = self.hashes()
        self.assertEqual(self.render().returncode, 0)
        self.assertEqual(before, self.hashes())

    def test_subdir_doctor_finds_root(self):
        self.assertEqual(self.render().returncode, 0)
        sub = os.path.join(self.proj, "services", "order")
        d = self.doctor(sub)
        self.assertEqual(d.returncode, 0, d.stdout + d.stderr)

    def test_doctor_fails_without_manifest(self):
        self.assertEqual(self.render().returncode, 0)
        os.remove(os.path.join(self.proj, ".harness", "manifest.yaml"))
        self.assertNotEqual(self.doctor().returncode, 0)

    def test_doctor_detects_seed_change(self):
        self.assertEqual(self.render().returncode, 0)
        self.write_seed(self.seed_text.replace("sandbox: true", "sandbox: false"))
        self.assertNotEqual(self.doctor().returncode, 0)

    # --- P0: 경로/게이트 ----------------------------------------------
    def test_path_escape_rejected(self):
        bad = self.seed_text.replace(
            "name: contract-reviewer", 'name: "../../../evil"')
        r = self.render(bad)
        self.assertNotEqual(r.returncode, 0)
        self.assertFalse(os.path.exists(os.path.join(self.tmp.name, "evil.md")))
        self.assertNotIn("Traceback", r.stdout + r.stderr)

    def test_sandbox_off_without_risk_acceptance_rejected(self):
        bad = self.seed_text.replace("sandbox: true", "sandbox: false")
        r = self.render(bad)
        self.assertNotEqual(r.returncode, 0)

    def test_deny_paths_string_rejected(self):
        bad = self.seed_text.replace(
            'deny_paths: [".env", "~/.ssh/**"]', 'deny_paths: ".env"')
        seed = self.write_seed(bad)
        r = run("validate_seed.py", seed)
        self.assertNotEqual(r.returncode, 0)
        self.assertNotIn("Traceback", r.stdout + r.stderr)

    def test_missing_seed_korean_error(self):
        r = run("validate_seed.py", os.path.join(self.proj, "nope.yaml"))
        self.assertNotEqual(r.returncode, 0)
        self.assertNotIn("Traceback", r.stdout + r.stderr)

    # --- P0: 결정 반영 --------------------------------------------------
    def test_verify_script_false(self):
        text = self.seed_text.replace("verify_script: true", "verify_script: false")
        r = self.render(text)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertFalse(os.path.exists(os.path.join(self.proj, "verify.sh")))
        self.assertEqual(self.doctor().returncode, 0)

    def test_managed_settings_generated(self):
        text = self.seed_text.replace("managed_settings: false",
                                       "managed_settings: true")
        r = self.render(text)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertTrue(os.path.exists(
            os.path.join(self.proj, ".harness", "managed-settings.json")))
        self.assertTrue(os.path.exists(
            os.path.join(self.proj, ".harness", "managed-settings.README.md")))

    def test_network_deny_reflected(self):
        text = self.seed_text.replace("network: ask", "network: deny")
        self.assertEqual(self.render(text).returncode, 0)
        settings = json.loads(Path(os.path.join(
            self.proj, ".claude", "settings.json")).read_text(encoding="utf-8"))
        deny = settings["permissions"]["deny"]
        self.assertTrue(any("WebFetch" in d for d in deny), deny)

    def test_agent_model_and_use_when(self):
        self.assertEqual(self.render().returncode, 0)
        agent = Path(os.path.join(
            self.proj, ".claude", "agents", "contract-reviewer.md")).read_text(encoding="utf-8")
        self.assertIn("model: inherit", agent)
        self.assertIn("Use when", agent)

    # --- P0: 병합/거부 --------------------------------------------------
    def test_settings_merge_preserves_existing(self):
        os.makedirs(os.path.join(self.proj, ".claude"))
        with open(os.path.join(self.proj, ".claude", "settings.json"), "w", encoding="utf-8") as f:
            json.dump({"model": "opus",
                       "permissions": {"allow": ["Bash(ls)"]}}, f)
        r = self.render()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        settings = json.loads(Path(os.path.join(
            self.proj, ".claude", "settings.json")).read_text(encoding="utf-8"))
        self.assertEqual(settings.get("model"), "opus")
        self.assertIn("Bash(ls)", settings["permissions"]["allow"])

    def test_reject_loop(self):
        with open(os.path.join(self.proj, "CLAUDE.md"), "w", encoding="utf-8") as f:
            f.write("# 기존 문서\n")
        self.assertEqual(self.render().returncode, 0)
        new = os.path.join(self.proj, "CLAUDE.md.new")
        self.assertTrue(os.path.exists(new))
        r = run("render_harness.py", "--project-dir", self.proj,
                "--reject", "CLAUDE.md")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertFalse(os.path.exists(new))
        self.assertEqual(self.render().returncode, 0)
        self.assertFalse(os.path.exists(new), "거부한 제안이 재생성됨")

    # --- P1: 주변 스크립트 ----------------------------------------------
    def test_scan_pure_java_not_spring(self):
        with open(os.path.join(self.proj, "build.gradle"), "w", encoding="utf-8") as f:
            f.write("plugins { id 'java' }\n")
        r = run("scan_repo.py", "--json", self.proj)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertNotIn("spring", json.loads(r.stdout).get("presets", []))

    def test_scan_missing_dir_error(self):
        r = run("scan_repo.py", os.path.join(self.tmp.name, "nope"))
        self.assertNotEqual(r.returncode, 0)
        self.assertNotIn("Traceback", r.stdout + r.stderr)

    def test_yaml_lite_block_scalar_and_unsupported(self):
        sys.path.insert(0, SCRIPTS)
        import _yaml_lite
        data = _yaml_lite.safe_load("a: |\n  line1\n  line2\nb: 1\n")
        self.assertEqual(data["a"], "line1\nline2\n")
        with self.assertRaises(Exception):
            _yaml_lite.safe_load("a: !!python/object {}\n")

    def test_k8s_policy_detects(self):
        manifest = os.path.join(self.proj, "deploy.yaml")
        with open(manifest, "w", encoding="utf-8") as f:
            f.write(
                "apiVersion: apps/v1\nkind: Deployment\nspec:\n  template:\n"
                "    spec:\n      hostNetwork: true\n      containers:\n"
                "        - name: app\n          image: nginx\n"
                "          securityContext:\n            privileged: true\n")
        r = run("check_k8s_policy.py", manifest)
        self.assertNotEqual(r.returncode, 0)
        out = r.stdout + r.stderr
        for keyword in ("privileged", "hostNetwork"):
            self.assertIn(keyword, out)

    def test_all_scripts_help(self):
        for name in sorted(os.listdir(SCRIPTS)):
            if name.endswith(".py"):
                r = run(name, "--help")
                self.assertEqual(r.returncode, 0, name + r.stdout + r.stderr)
                self.assertTrue((r.stdout + r.stderr).strip(), name)


    # --- PR 자동화 단계 -------------------------------------------------
    def seed_with_pr(self, automation, labels="[]", reviewers="[]",
                     risk=None, approver=True):
        text = re.sub(r"(?m)^pr:\n(?:  .*\n)+", "", self.seed_text)
        block = ("pr:\n"
                 f"  automation: {automation}\n"
                 "  base_branch: main\n"
                 "  branch_prefix: feature/\n"
                 f"  labels: {labels}\n"
                 f"  reviewers: {reviewers}\n"
                 "  merge_method: squash\n")
        text = text.replace("interview:\n", block + "interview:\n", 1)
        if risk is not None:
            text = re.sub(r"(?m)^  risk_acceptance:.*$",
                          f"  risk_acceptance: {risk}", text)
        if not approver:
            text = re.sub(r"(?m)^  approver:.*\n", "", text)
        return text

    def create_pr_dry_run(self):
        script = os.path.join(self.proj, "scripts", "create_pr.py")
        return subprocess.run(
            [sys.executable, script, "--dry-run", "--branch", "feature/test",
             "--title", "REQ-1 테스트", "--verify-result", "verify.sh 통과"],
            capture_output=True, text=True, encoding="utf-8", cwd=self.proj)

    def test_pr_none_no_script(self):
        r = self.render(self.seed_with_pr("none"))
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertFalse(os.path.exists(
            os.path.join(self.proj, "scripts", "create_pr.py")))
        policy = json.loads(Path(os.path.join(
            self.proj, ".harness", "policy.json")).read_text(encoding="utf-8"))
        self.assertEqual(policy["pr"]["automation"], "none")
        self.assertEqual(self.doctor().returncode, 0)

    def test_pr_draft_render_and_dry_run(self):
        r = self.render(self.seed_with_pr(
            "draft", labels="[enhancement]", reviewers="[octocat]"))
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertTrue(os.path.exists(
            os.path.join(self.proj, "scripts", "create_pr.py")))
        self.assertEqual(self.doctor().returncode, 0)
        dry = self.create_pr_dry_run()
        self.assertEqual(dry.returncode, 0, dry.stdout + dry.stderr)
        self.assertIn("--draft", dry.stdout)
        self.assertIn("git push", dry.stdout)
        # 1단계는 상위 단계 동작이 절대 없어야 한다
        for forbidden in ("--reviewer", "--label", "pr checks", "pr merge"):
            self.assertNotIn(forbidden, dry.stdout)

    def test_pr_ready_dry_run(self):
        r = self.render(self.seed_with_pr(
            "ready", labels="[enhancement]", reviewers="[octocat]"))
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        dry = self.create_pr_dry_run()
        self.assertEqual(dry.returncode, 0, dry.stdout + dry.stderr)
        self.assertIn("--label enhancement", dry.stdout)
        self.assertIn("--reviewer octocat", dry.stdout)
        self.assertIn("pr checks", dry.stdout)
        self.assertNotIn("--draft", dry.stdout)
        self.assertNotIn("pr merge", dry.stdout)

    def test_pr_auto_merge_gate(self):
        # 위험 수용 없으면 validate/render 거부
        bad = self.seed_with_pr("auto-merge")
        seed = self.write_seed(bad)
        self.assertNotEqual(run("validate_seed.py", seed).returncode, 0)
        self.assertNotEqual(self.render(bad).returncode, 0)
        # 승인자 없으면 거부
        no_approver = self.seed_with_pr(
            "auto-merge", risk='[{target: auto-merge, accepted: true, reason: "CI 통과 시 자동 머지 수용"}]',
            approver=False)
        self.assertNotEqual(self.render(no_approver).returncode, 0)
        # 둘 다 있으면 통과 + dry-run에 자동 머지 명령
        good = self.seed_with_pr(
            "auto-merge", risk='[{target: auto-merge, accepted: true, reason: "CI 통과 시 자동 머지 수용"}]')
        r = self.render(good)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        dry = self.create_pr_dry_run()
        self.assertIn("pr merge", dry.stdout)
        self.assertIn("--auto", dry.stdout)
        self.assertIn("--squash", dry.stdout)
        self.assertEqual(self.doctor().returncode, 0)

    def test_pr_invalid_values_rejected(self):
        for text in (self.seed_with_pr("banana"),
                     self.seed_with_pr("ready", reviewers="[bad name!]"),
                     self.seed_with_pr("draft", labels="enhancement")):
            seed = self.write_seed(text)
            r = run("validate_seed.py", seed)
            self.assertNotEqual(r.returncode, 0, text)
            self.assertNotIn("Traceback", r.stdout + r.stderr)

    def test_pr_stage_change_and_none_stale(self):
        self.assertEqual(self.render(self.seed_with_pr("draft")).returncode, 0)
        r = self.render(self.seed_with_pr("ready"))
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        script = Path(os.path.join(
            self.proj, "scripts", "create_pr.py")).read_text(encoding="utf-8")
        self.assertIn('PR_AUTOMATION = "ready"', script)
        self.assertFalse(os.path.exists(
            os.path.join(self.proj, "scripts", "create_pr.py.new")))
        self.assertEqual(self.doctor().returncode, 0)
        # none으로 바꾸면 자동 삭제 없이 경고 + doctor FAIL
        r = self.render(self.seed_with_pr("none"))
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("create_pr.py가 남아 있습니다", r.stdout)
        self.assertTrue(os.path.exists(
            os.path.join(self.proj, "scripts", "create_pr.py")))
        self.assertNotEqual(self.doctor().returncode, 0)

    def test_doctor_pr_stage_mismatch(self):
        self.assertEqual(self.render(self.seed_with_pr("draft")).returncode, 0)
        path = os.path.join(self.proj, "scripts", "create_pr.py")
        body = Path(path).read_text(encoding="utf-8").replace(
            'PR_AUTOMATION = "draft"', 'PR_AUTOMATION = "ready"')
        with open(path, "w", encoding="utf-8") as f:
            f.write(body)
        d = self.doctor()
        self.assertNotEqual(d.returncode, 0)
        self.assertIn("PR 자동화 단계 불일치", d.stdout)

    def test_ralph_pr_option(self):
        # --pr은 --reviewer 없이는 거부
        r = run("ralph_loop.py", "--project-dir", self.proj, "--pr")
        self.assertNotEqual(r.returncode, 0)

        def setup(name):
            proj = os.path.join(self.tmp.name, name)
            os.makedirs(os.path.join(proj, "scripts"))
            with open(os.path.join(proj, "verify.sh"), "w", encoding="utf-8") as f:
                f.write("#!/bin/bash\nexit 0\n")
            with open(os.path.join(proj, "tasks.yaml"), "w", encoding="utf-8") as f:
                f.write("tasks:\n  - id: REQ-1\n    title: 테스트 작업\n"
                        "    status: pending\n    attempts: 0\n")
            with open(os.path.join(proj, "fake_agent.py"), "w", encoding="utf-8") as f:
                f.write("print('VERDICT: PASS')\n")
            with open(os.path.join(proj, "scripts", "create_pr.py"), "w", encoding="utf-8") as f:
                f.write("import sys\n"
                        "open('pr-called.txt', 'w', encoding='utf-8').write(' '.join(sys.argv[1:]))\n")
            for cmd in (["git", "init", "-q", "-b", "feature/test"],
                        ["git", "config", "user.email", "test@example.com"],
                        ["git", "config", "user.name", "test"]):
                subprocess.run(cmd, cwd=proj, capture_output=True)
            return proj

        # --pr 없으면 호출 안 함
        proj = setup("ralph-no-pr")
        r = run("ralph_loop.py", "--project-dir", proj, "--reviewer",
                "--agent-cmd", f"{sys.executable} fake_agent.py")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertFalse(os.path.exists(os.path.join(proj, "pr-called.txt")))

        # --pr + --reviewer면 완료 후 목 create_pr.py 호출
        proj = setup("ralph-pr")
        r = run("ralph_loop.py", "--project-dir", proj, "--pr", "--reviewer",
                "--agent-cmd", f"{sys.executable} fake_agent.py")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        marker = Path(os.path.join(proj, "pr-called.txt")).read_text(encoding="utf-8")
        self.assertIn("REQ-1", marker)

    # --- 요구사항 PM ----------------------------------------------------
    SPEC_SEED = os.path.join(ROOT, "examples", "spec-seed.example.yaml")

    def spec_text(self):
        with open(self.SPEC_SEED, encoding="utf-8") as f:
            return f.read()

    def seed_with_pm(self, mode, on_start=None):
        text = re.sub(r"(?m)^pm:\n(?:  .*\n)+", "", self.seed_text)
        block = ("pm:\n"
                 f"  mode: {mode}\n"
                 "  report_path: docs/pm-report.md\n"
                 "  overdue_warn_days: 3\n")
        if on_start is not None:
            block += f"  dashboard_on_start: {on_start}\n"
        return text.replace("agents:\n", block + "agents:\n", 1)

    def render_specs(self, text, *extra):
        path = os.path.join(self.proj, "spec-seed.yaml")
        with open(path, "w", encoding="utf-8") as f:
            f.write(text)
        return run("render_specs.py", path, "--project-dir", self.proj, *extra)

    def pm_report(self, *extra, env=None):
        script = os.path.join(self.proj, "scripts", "pm_report.py")
        return subprocess.run(
            [sys.executable, script, "--project-dir", self.proj, *extra],
            capture_output=True, text=True, encoding="utf-8", cwd=self.proj, env=env)

    def test_pm_none_no_scripts(self):
        r = self.render(self.seed_with_pm("none"))
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertFalse(os.path.exists(
            os.path.join(self.proj, "scripts", "pm_report.py")))
        self.assertFalse(os.path.exists(
            os.path.join(self.proj, "scripts", "sync_issues.py")))
        policy = json.loads(Path(os.path.join(
            self.proj, ".harness", "policy.json")).read_text(encoding="utf-8"))
        self.assertEqual(policy["pm"]["mode"], "none")
        self.assertEqual(self.doctor().returncode, 0)

    def test_pm_basic_render_and_report(self):
        seed = self.seed_with_pm("basic").replace(
            "  enabled: true", "  enabled: false", 1)
        r = self.render(seed)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertTrue(os.path.exists(
            os.path.join(self.proj, "scripts", "pm_report.py")))
        self.assertFalse(os.path.exists(
            os.path.join(self.proj, "scripts", "sync_issues.py")))
        with open(os.path.join(self.proj, "tasks.yaml"), "w", encoding="utf-8") as f:
            f.write(
                "tasks:\n"
                "  - id: REQ-001\n    title: \"완료 건\"\n    status: done\n"
                "    owner: alice\n    due: \"2027-01-10\"\n    milestone: M1\n"
                "    priority: must\n    attempts: 1\n"
                "  - id: REQ-002\n    title: \"기한 초과\"\n    status: in-progress\n"
                "    owner: alice\n    due: \"2027-01-15\"\n    milestone: M1\n"
                "    priority: must\n    attempts: 0\n"
                "  - id: SRS-003\n    title: \"임박+차단\"\n    status: blocked\n"
                "    due: \"2027-01-22\"\n    milestone: M2\n"
                "    priority: should\n    attempts: 3\n"
                "  - id: REQ-004\n    title: \"미정\"\n    status: pending\n"
                "    priority: could\n    attempts: 0\n")
        with open(os.path.join(self.proj, "traceability.yaml"), "w",
                  encoding="utf-8") as f:
            f.write("requirements:\n  - id: REQ-001\n"
                    "    code: [src/order/]\n    tests: [tests/order/]\n")
        rep = self.pm_report("--today", "2027-01-20", "--json")
        self.assertEqual(rep.returncode, 0, rep.stdout + rep.stderr)
        data = json.loads(rep.stdout)
        self.assertEqual(data["total"], 4)
        self.assertEqual(data["by_status"]["done"], 1)
        self.assertEqual(data["by_status"]["todo"], 1)  # pending→todo 매핑
        self.assertEqual(data["by_status"]["blocked"], 1)
        self.assertEqual(data["by_owner"]["alice"], {"total": 2, "done": 1})
        m1 = data["by_milestone"]["M1"]
        self.assertEqual((m1["total"], m1["done"]), (2, 1))
        self.assertIn("remaining_weight", m1)  # 1.6.0 추가 필드
        self.assertIn("days_left", m1)
        self.assertEqual(data["completion"]["rate"], 0.25)
        # 가중: must 3+3, should 2, could 1 → 완료 3/9
        self.assertEqual(data["completion"]["weighted_rate"], round(3 / 9, 4))
        self.assertEqual([i["id"] for i in data["overdue"]], ["REQ-002"])
        self.assertEqual([i["id"] for i in data["due_soon"]], ["SRS-003"])
        self.assertEqual([i["id"] for i in data["blocked"]], ["SRS-003"])
        self.assertEqual({i["id"] for i in data["owner_missing"]},
                         {"SRS-003", "REQ-004"})
        self.assertEqual([i["id"] for i in data["due_missing"]], ["REQ-004"])
        md = self.pm_report("--today", "2027-01-20")
        self.assertIn("기한 초과 (1건)", md.stdout)
        self.assertIn("실시간 대시보드가 아니", md.stdout)
        # --write는 report_path에 저장
        w = self.pm_report("--today", "2027-01-20", "--write")
        self.assertEqual(w.returncode, 0, w.stdout + w.stderr)
        self.assertTrue(os.path.exists(
            os.path.join(self.proj, "docs", "pm-report.md")))
        # doctor: 기한 초과는 WARN이지만 FAIL은 아님
        d = run("doctor.py", self.proj, "--today", "2027-01-20")
        self.assertEqual(d.returncode, 0, d.stdout + d.stderr)
        self.assertIn("WARN PM 기한 초과 1건", d.stdout)

    def test_pm_full_render_and_doctor_approval(self):
        r = self.render(self.seed_with_pm("full"))
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        for rel in ("scripts/pm_report.py", "scripts/sync_issues.py"):
            self.assertTrue(os.path.exists(os.path.join(self.proj, rel)), rel)
        # spec-seed 없으면 full 승인 확인 불가로 doctor FAIL (v1.2.0)
        d = self.doctor()
        self.assertNotEqual(d.returncode, 0, d.stdout + d.stderr)
        self.assertIn("spec-seed.yaml", d.stdout)
        # 승인 없는 spec-seed면 doctor FAIL
        with open(os.path.join(self.proj, "spec-seed.yaml"), "w",
                  encoding="utf-8") as f:
            f.write(self.spec_text())
        d = self.doctor()
        self.assertNotEqual(d.returncode, 0)
        self.assertIn("승인 기록이 없습니다", d.stdout)
        # 승인 기록을 넣으면 통과
        approved = self.spec_text().replace(
            "requirements:\n",
            "approval:\n  approver: \"팀장\"\n  approved_at: \"2026-12-15\"\n"
            "  evidence: {type: pr, ref: \"https://github.com/example-org/example-repo/pull/9\"}\n"
            "  scope: \"REQ-001~REQ-002\"\nrequirements:\n", 1)
        with open(os.path.join(self.proj, "spec-seed.yaml"), "w",
                  encoding="utf-8") as f:
            f.write(approved)
        d = self.doctor()
        self.assertEqual(d.returncode, 0, d.stdout + d.stderr)

    def test_pm_invalid_values_rejected(self):
        for text in (self.seed_with_pm("banana"),
                     self.seed_with_pm("basic").replace(
                         "overdue_warn_days: 3", "overdue_warn_days: -1"),
                     self.seed_with_pm("basic").replace(
                         "report_path: docs/pm-report.md",
                         "report_path: ../outside.md")):
            seed = self.write_seed(text)
            r = run("validate_seed.py", seed)
            self.assertNotEqual(r.returncode, 0, text)
            self.assertNotIn("Traceback", r.stdout + r.stderr)

    def test_pm_mode_change_and_stale(self):
        self.assertEqual(self.render(self.seed_with_pm("full")).returncode, 0)
        r = self.render(self.seed_with_pm("basic"))
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("sync_issues.py가 남아 있습니다", r.stdout)
        self.assertNotEqual(self.doctor().returncode, 0)
        os.remove(os.path.join(self.proj, "scripts", "sync_issues.py"))
        # basic 재렌더로 manifest 갱신 후 doctor 통과
        self.assertEqual(self.render(self.seed_with_pm("basic")).returncode, 0)
        self.assertEqual(self.doctor().returncode, 0)
        # pm_report 삭제 시 doctor FAIL (구조 불일치)
        os.remove(os.path.join(self.proj, "scripts", "pm_report.py"))
        d = self.doctor()
        self.assertNotEqual(d.returncode, 0)
        self.assertIn("pm_report.py가 없습니다", d.stdout)

    def test_spec_pm_fields_tasks_and_snapshot(self):
        r = self.render_specs(self.spec_text(), "--tasks")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        tasks = Path(os.path.join(self.proj, "tasks.yaml")).read_text(encoding="utf-8")
        for needle in ('owner: "team-a"', 'due: "2027-01-15"',
                       'milestone: "M1"', 'priority: "must"',
                       "status: in-progress", "status: todo", "estimate: 5"):
            self.assertIn(needle, tasks)
        self.assertTrue(os.path.exists(
            os.path.join(self.proj, "scripts", "pm_report.py")))
        self.assertTrue(os.path.exists(os.path.join(
            self.proj, ".harness", "spec-snapshot.yaml")))
        srs = Path(os.path.join(self.proj, "docs", "srs.md")).read_text(encoding="utf-8")
        self.assertIn("담당: team-a", srs)

    def test_spec_pm_must_missing_warns_not_rejects(self):
        text = self.spec_text().replace("    owner: team-a", "    # owner 없음")
        text = re.sub(r"(?m)^    due:.*\n", "", text, count=1)
        r = self.render_specs(text, "--tasks")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("PM 필드 누락: SRS-001", r.stdout)
        self.assertIn("owner, due", r.stdout)

    def test_spec_pm_field_validation_rejected(self):
        for text in (self.spec_text().replace('due: "2027-01-15"',
                                              'due: "2027-13-40"'),
                     self.spec_text().replace("status: in-progress",
                                              "status: doing"),
                     self.spec_text().replace("mode: basic", "mode: banana")):
            r = self.render_specs(text, "--tasks")
            self.assertNotEqual(r.returncode, 0, text)
            self.assertNotIn("Traceback", r.stdout + r.stderr)
        # 레거시 pending은 todo로 매핑돼 통과
        legacy = self.spec_text().replace("status: in-progress",
                                          "status: pending")
        r = self.render_specs(legacy, "--tasks")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        tasks = Path(os.path.join(self.proj, "tasks.yaml")).read_text(encoding="utf-8")
        self.assertIn("status: todo", tasks)
        self.assertNotIn("status: pending", tasks)

    def test_spec_pm_mode_from_harness_seed(self):
        # spec에 pm이 없으면 harness-seed pm.mode를 따른다
        self.write_seed(self.seed_with_pm("basic"))
        text = re.sub(r"(?m)^pm:\n(?:  .*\n)+", "", self.spec_text())
        r = self.render_specs(text, "--tasks")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("pm.mode = basic", r.stdout)
        self.assertTrue(os.path.exists(
            os.path.join(self.proj, "scripts", "pm_report.py")))
        # spec에 명시한 none이 harness basic보다 우선한다
        text_none = self.spec_text().replace("mode: basic", "mode: none")
        r = self.render_specs(text_none, "--tasks")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("pm.mode = none", r.stdout)
        self.assertIn("pm_report.py가 남아 있습니다", r.stdout)

    def test_pm_report_changes_diff(self):
        self.assertEqual(
            self.render_specs(self.spec_text(), "--tasks").returncode, 0)
        changed = self.spec_text()
        changed = changed.replace('due: "2027-01-15"', 'due: "2027-02-01"')
        changed = changed.replace("status: in-progress", "status: done")
        # SRS-002 삭제 + SRS-003 추가
        changed = re.sub(r"(?m)^  - id: SRS-002\n(?:    .*\n)+", "", changed)
        changed = changed.replace(
            "nonfunctional:\n",
            "  - id: SRS-003\n    title: \"주문 취소 API\"\n"
            "    priority: should\n    owner: team-a\n"
            "    due: \"2027-02-10\"\n    milestone: M2\n    status: todo\n"
            "    acceptance: \"취소 시 재고 복원\"\nnonfunctional:\n", 1)
        with open(os.path.join(self.proj, "spec-seed.yaml"), "w",
                  encoding="utf-8") as f:
            f.write(changed)
        rep = self.pm_report("--today", "2027-01-20", "--changes", "--json")
        self.assertEqual(rep.returncode, 0, rep.stdout + rep.stderr)
        changes = json.loads(rep.stdout)["changes"]
        self.assertTrue(changes["available"])
        self.assertEqual([i["id"] for i in changes["added"]], ["SRS-003"])
        self.assertEqual([i["id"] for i in changes["removed"]], ["SRS-002"])
        self.assertEqual(len(changes["changed"]), 1)
        fields = changes["changed"][0]["fields"]
        self.assertEqual(fields["due"], {"from": "2027-01-15",
                                         "to": "2027-02-01"})
        self.assertEqual(fields["status"], {"from": "in-progress",
                                            "to": "done"})
        # 스냅샷이 없으면 그 사실을 알린다
        os.remove(os.path.join(self.proj, ".harness", "spec-snapshot.yaml"))
        rep = self.pm_report("--changes")
        self.assertIn("스냅샷이 없습니다", rep.stdout)

    def test_spec_full_approval_gate(self):
        full = self.spec_text().replace("mode: basic", "mode: full")
        r = self.render_specs(full, "--tasks")
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("승인 게이트", r.stdout + r.stderr)
        approved = full.replace(
            "requirements:\n",
            "approval:\n  approver: \"팀장\"\n  approved_at: \"2026-12-15\"\n"
            "  evidence: {type: pr, ref: \"https://github.com/example-org/example-repo/pull/9\"}\n"
            "  scope: \"REQ-001~REQ-002\"\nrequirements:\n", 1)
        r = self.render_specs(approved, "--tasks")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("승인 게이트 통과", r.stdout)
        self.assertTrue(os.path.exists(
            os.path.join(self.proj, "scripts", "sync_issues.py")))

    def sync_issues(self, *extra, env=None):
        script = os.path.join(self.proj, "scripts", "sync_issues.py")
        return subprocess.run(
            [sys.executable, script, "--project-dir", self.proj, *extra],
            capture_output=True, text=True, encoding="utf-8", cwd=self.proj, env=env)

    def render_full_spec(self):
        full = self.spec_text().replace("mode: basic", "mode: full").replace(
            "requirements:\n",
            "approval:\n  approver: \"팀장\"\n  approved_at: \"2026-12-15\"\n"
            "  evidence: {type: pr, ref: \"https://github.com/example-org/example-repo/pull/9\"}\n"
            "requirements:\n", 1)
        r = self.render_specs(full, "--tasks")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)

    def test_sync_issues_dry_run_and_dedup(self):
        self.render_full_spec()
        dry = self.sync_issues()  # 기본이 dry-run
        self.assertEqual(dry.returncode, 0, dry.stdout + dry.stderr)
        self.assertIn("dry-run", dry.stdout)
        self.assertIn("gh issue create", dry.stdout)
        self.assertIn("--label SRS-001", dry.stdout)
        self.assertIn("--label milestone:M1", dry.stdout)
        self.assertIn("--milestone M1", dry.stdout)
        self.assertIn("--assignee team-a", dry.stdout)
        # dry-run은 issue-map을 만들지 않는다
        self.assertFalse(os.path.exists(os.path.join(
            self.proj, ".harness", "issue-map.yaml")))
        # 이미 기록된 SRS는 건너뛴다
        os.makedirs(os.path.join(self.proj, ".harness"), exist_ok=True)
        with open(os.path.join(self.proj, ".harness", "issue-map.yaml"),
                  "w", encoding="utf-8") as f:
            f.write("issues:\n  SRS-001: 42\n")
        dry = self.sync_issues("--dry-run")
        self.assertIn("건너뜀: SRS-001", dry.stdout)
        self.assertNotIn("--label SRS-001", dry.stdout)
        self.assertIn("--label SRS-002", dry.stdout)

    def test_sync_issues_execute_mock_gh(self):
        self.render_full_spec()
        bin_dir = os.path.join(self.tmp.name, "bin")
        os.makedirs(bin_dir)
        calls = os.path.join(self.tmp.name, "gh-calls.txt")
        # 인자 기록은 python 헬퍼로 한다: cmd의 echo 인자전개 방식은 인자에
        # 특수문자(&, >, 따옴표)가 섞이면 기록이 깨진다.
        with open(os.path.join(bin_dir, "gh_mock.py"), "w",
                  encoding="utf-8", newline="\n") as f:
            f.write("import sys\n"
                    f"with open({calls!r}, 'a', encoding='utf-8') as fh:\n"
                    "    fh.write(' '.join(sys.argv[1:]) + '\\n')\n"
                    "print('https://github.com/example/repo/issues/101')\n")
        with open(os.path.join(bin_dir, "gh"), "w", encoding="utf-8") as f:
            f.write("#!/bin/sh\n"
                    f"exec \"{sys.executable}\" \"{bin_dir}/gh_mock.py\" \"$@\"\n")
        os.chmod(os.path.join(bin_dir, "gh"), 0o755)
        with open(os.path.join(bin_dir, "gh.bat"), "w", newline="\r\n", encoding="utf-8") as f:
            f.write("@echo off\r\n"
                    f"\"{sys.executable}\" \"%~dp0gh_mock.py\" %*\r\n")
        env = dict(os.environ)
        env["PATH"] = bin_dir + os.pathsep + env.get("PATH", "")
        r = self.sync_issues("--execute", env=env)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        issue_map = Path(os.path.join(
            self.proj, ".harness", "issue-map.yaml")).read_text(encoding="utf-8")
        self.assertIn('"SRS-001": 101', issue_map)
        self.assertIn('"SRS-002": 101', issue_map)
        # 다시 실행하면 전부 건너뛰어 gh를 부르지 않는다
        before = Path(calls).read_text(encoding="utf-8")
        r = self.sync_issues("--execute", env=env)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("생성 0건", r.stdout)
        self.assertEqual(Path(calls).read_text(encoding="utf-8"), before)

    def test_ralph_preserves_pm_fields(self):
        proj = os.path.join(self.tmp.name, "ralph-pm")
        os.makedirs(proj)
        with open(os.path.join(proj, "verify.sh"), "w", encoding="utf-8") as f:
            f.write("#!/bin/bash\nexit 0\n")
        with open(os.path.join(proj, "tasks.yaml"), "w", encoding="utf-8") as f:
            f.write(
                "tasks:\n"
                "  - id: REQ-001\n    title: \"첫 작업\"\n    status: pending\n"
                "    owner: alice\n    due: \"2027-01-15\"\n    milestone: M1\n"
                "    priority: must\n    attempts: 0\n"
                "  - id: REQ-002\n    title: \"진행 중\"\n"
                "    status: in-progress\n    owner: bob\n    attempts: 0\n"
                "  - id: SRS-003\n    title: \"다음 작업\"\n    status: todo\n"
                "    owner: carol\n    due: \"2027-01-22\"\n    attempts: 0\n")
        with open(os.path.join(proj, "fake_agent.py"), "w", encoding="utf-8") as f:
            f.write("print('done')\n")
        # max-iterations 1: REQ-001(pending→todo)만 완료, in-progress는 안 건드림
        r = run("ralph_loop.py", "--project-dir", proj,
                "--max-iterations", "1",
                "--agent-cmd", f"{sys.executable} fake_agent.py")
        tasks = Path(os.path.join(proj, "tasks.yaml")).read_text(encoding="utf-8")
        self.assertIn('owner: "alice"', tasks)
        self.assertIn('due: "2027-01-15"', tasks)
        self.assertIn('milestone: "M1"', tasks)
        self.assertIn('priority: "must"', tasks)
        self.assertIn('status: "done"', tasks)
        self.assertIn('status: "in-progress"', tasks)
        self.assertIn('owner: "carol"', tasks)


    # --- HTML 대시보드 (수동 생성, 자동실행 없음) ----------------------
    def write_pm_tasks(self):
        with open(os.path.join(self.proj, "tasks.yaml"), "w",
                  encoding="utf-8") as f:
            f.write(
                "tasks:\n"
                "  - id: REQ-001\n    title: \"완료 건\"\n    status: done\n"
                "    owner: alice\n    due: \"2027-01-10\"\n    milestone: M1\n"
                "    priority: must\n    attempts: 1\n"
                "  - id: REQ-002\n"
                "    title: \"<script>alert(1)</script>\"\n"
                "    status: in-progress\n"
                "    owner: \"<b>eve</b>\"\n    due: \"2027-01-15\"\n"
                "    milestone: M1\n    priority: must\n    attempts: 0\n"
                "  - id: SRS-003\n    title: \"임박\"\n    status: in-review\n"
                "    owner: bob\n    due: \"2027-01-22\"\n    milestone: M2\n"
                "    priority: should\n    attempts: 0\n"
                "  - id: REQ-004\n    title: \"미정\"\n    status: todo\n"
                "    priority: could\n    attempts: 0\n")

    def test_pm_dashboard_html(self):
        self.assertEqual(self.render(self.seed_with_pm("basic")).returncode, 0)
        self.write_pm_tasks()
        r = self.pm_report("--today", "2027-01-20", "--html", "--write")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        dash = os.path.join(self.proj, "docs", "pm-dashboard.html")
        self.assertTrue(os.path.exists(dash))
        self.assertTrue(os.path.exists(
            os.path.join(self.proj, "docs", "pm-report.md")))  # --write 동시 사용
        body = Path(dash).read_text(encoding="utf-8")
        self.assertIn("25.0%", body)          # 건수 완료율 1/4
        self.assertIn("33.3%", body)          # 가중 완료율 3/9
        self.assertIn("기한 초과", body)
        self.assertIn("REQ-002", body)
        self.assertIn("prefers-color-scheme", body)
        self.assertIn("실시간이 아닙니다", body)
        # XSS 이스케이프
        self.assertIn("&lt;script&gt;alert(1)&lt;/script&gt;", body)
        self.assertNotIn("<script>alert", body)
        self.assertIn("&lt;b&gt;eve&lt;/b&gt;", body)
        # 외부 참조 없음 (단일 파일 자급자족)
        for marker in ("http://", "https://", "src=", "<link", "@import",
                       "url(http", "url(//"):  # 캐릭터 이미지는 내장 data URI만
            self.assertNotIn(marker, body, marker)
        # 지정 경로
        r = self.pm_report("--today", "2027-01-20", "--html", "docs/custom.html")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertTrue(os.path.exists(
            os.path.join(self.proj, "docs", "custom.html")))
        # --html --json 동시 사용 시 stdout은 순수 JSON이어야 한다
        r = self.pm_report("--today", "2027-01-20", "--html", "--json")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(json.loads(r.stdout)["total"], 4)
        # 경로 탈출 거부
        r = self.pm_report("--html", "../evil.html")
        self.assertNotEqual(r.returncode, 0)
        self.assertFalse(os.path.exists(
            os.path.join(self.tmp.name, "evil.html")))

    def test_pm_dashboard_html_empty(self):
        self.assertEqual(self.render(self.seed_with_pm("basic")).returncode, 0)
        r = self.pm_report("--today", "2027-01-20", "--html")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        body = Path(os.path.join(self.proj, "docs", "pm-dashboard.html")).read_text(encoding="utf-8")
        self.assertIn("구현 0건", body)
        self.assertIn("없음", body)

    def test_no_dashboard_autorun_user_hook_preserved(self):
        # v0.9.7: 세션 시작 대시보드 자동 최신화/열기 제거.
        # 기존 사용자 SessionStart 훅은 보존되고, 구버전 seed의
        # dashboard_on_start 값과 무관하게 배선·생성되지 않는다.
        os.makedirs(os.path.join(self.proj, ".claude"), exist_ok=True)
        with open(os.path.join(self.proj, ".claude", "settings.json"), "w",
                  encoding="utf-8") as f:
            json.dump({"model": "opus", "hooks": {"SessionStart": [
                {"hooks": [{"type": "command", "command": "echo user-hook"}]}]}},
                f)

        def settings_text():
            return Path(os.path.join(self.proj, ".claude", "settings.json")).read_text(encoding="utf-8")

        for on_start in (None, "update-open", "update", "off", "banana"):
            r = self.render(self.seed_with_pm("basic", on_start=on_start))
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            self.assertNotIn("dashboard_on_start.py", settings_text())
            self.assertIn("echo user-hook", settings_text())
            self.assertFalse(os.path.exists(
                os.path.join(self.proj, "scripts", "dashboard_on_start.py")))
            policy = json.loads(Path(os.path.join(
                self.proj, ".harness", "policy.json")).read_text(encoding="utf-8"))
            self.assertNotIn("dashboard_on_start", policy["pm"])
            if on_start is not None:
                self.assertIn("무시", r.stdout)
        self.assertEqual(self.doctor().returncode, 0, self.doctor().stdout)
        # none이어도 동일하게 자동실행 없음
        r = self.render(self.seed_with_pm("none"))
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertNotIn("dashboard_on_start.py", settings_text())

    def test_pm_report_yaml_fallback(self):
        # PyYAML이 없는 환경(폐쇄망)에서도 내장 파서로 동작해야 한다
        self.assertEqual(self.render(self.seed_with_pm("basic")).returncode, 0)
        with open(os.path.join(self.proj, "spec-seed.yaml"), "w",
                  encoding="utf-8") as f:
            f.write(self.spec_text())
        stub_dir = os.path.join(self.tmp.name, "no-yaml")
        os.makedirs(stub_dir)
        with open(os.path.join(stub_dir, "yaml.py"), "w", encoding="utf-8") as f:
            f.write("raise ImportError('no yaml in this env')\n")
        env = dict(os.environ)
        env["PYTHONPATH"] = stub_dir
        rep = self.pm_report("--today", "2027-01-20", "--json", env=env)
        self.assertEqual(rep.returncode, 0, rep.stdout + rep.stderr)
        data = json.loads(rep.stdout)
        self.assertEqual(data["total"], 2)  # 구현 SRS 2건 (기획 RFP 별도)
        self.assertEqual(data["planning_total"], 1)
        self.assertEqual([i["id"] for i in data["overdue"]], ["SRS-001"])

    # --- v1.0.0: Codex 지원 (targets) -----------------------------------
    def seed_with_targets(self, targets_line):
        """예제 seed의 targets 줄을 교체/제거한 텍스트."""
        lines = [l for l in self.seed_text.splitlines()
                 if not l.startswith("targets:")]
        if targets_line:
            lines.insert(1, targets_line)
        return "\n".join(lines) + "\n"

    def exists(self, rel):
        return os.path.exists(os.path.join(self.proj, rel))

    def read_proj(self, rel):
        with open(os.path.join(self.proj, rel), encoding="utf-8") as f:
            return f.read()

    def test_targets_both_render_and_doctor(self):
        r = self.render()  # 예제 seed targets: both
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        for rel in ("CLAUDE.md", "AGENTS.md", ".claude/settings.json",
                    ".codex/config.toml", ".codex/hooks.json",
                    ".claude/agents/reviewer.md",
                    ".agents/skills/traceability-check/SKILL.md",
                    ".claude/skills/traceability-check/SKILL.md",
                    ".claude/hooks/protect_paths.py", ".mcp.json"):
            self.assertTrue(self.exists(rel), rel)
        policy = json.loads(self.read_proj(".harness/policy.json"))
        self.assertEqual(policy["targets"], ["claude-code", "codex"])
        self.assertEqual(policy["codex"]["approval_policy"], "on-request")
        d = self.doctor()
        self.assertEqual(d.returncode, 0, d.stdout + d.stderr)
        self.assertIn("FAIL 0", d.stdout)
        self.assertIn("대상 호스트(targets): claude-code, codex", d.stdout)

    def test_targets_codex_only(self):
        r = self.render(self.seed_with_targets("targets: [codex]"))
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        for rel in ("AGENTS.md", ".codex/config.toml", ".codex/hooks.json",
                    ".agents/skills/traceability-check/SKILL.md",
                    ".claude/hooks/protect_paths.py", "verify.sh"):
            self.assertTrue(self.exists(rel), rel)
        for rel in ("CLAUDE.md", ".claude/settings.json", ".claude/agents",
                    ".claude/rules", ".claude/skills", ".mcp.json",
                    ".claude/hooks/precompact_handoff.py"):
            self.assertFalse(self.exists(rel), rel)
        d = self.doctor()
        self.assertEqual(d.returncode, 0, d.stdout + d.stderr)
        self.assertIn("FAIL 0", d.stdout)

    def test_targets_claude_only(self):
        r = self.render(self.seed_with_targets("targets: [claude-code]"))
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertTrue(self.exists("CLAUDE.md"))
        for rel in ("AGENTS.md", ".codex/config.toml", ".codex/hooks.json",
                    ".agents/skills"):
            self.assertFalse(self.exists(rel), rel)
        d = self.doctor()
        self.assertEqual(d.returncode, 0, d.stdout + d.stderr)
        self.assertIn("FAIL 0", d.stdout)

    def test_legacy_seed_without_targets_is_claude_only(self):
        r = self.render(self.seed_with_targets(None))
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertTrue(self.exists("CLAUDE.md"))
        self.assertFalse(self.exists("AGENTS.md"))
        self.assertFalse(self.exists(".codex/config.toml"))
        policy = json.loads(self.read_proj(".harness/policy.json"))
        self.assertEqual(policy["targets"], ["claude-code"])
        self.assertIsNone(policy["codex"])
        self.assertEqual(self.doctor().returncode, 0)

    def test_targets_validation_rejected(self):
        for bad in ("targets: []", "targets: [foo]", "targets: [both]",
                    "targets: [codex, codex]", "targets: codex"):
            seed = self.write_seed(self.seed_with_targets(bad))
            r = run("validate_seed.py", seed)
            self.assertNotEqual(r.returncode, 0, bad)
            self.assertIn("targets", r.stdout + r.stderr, bad)
            self.assertNotIn("Traceback", r.stdout + r.stderr, bad)
        # 렌더도 거부한다
        r = self.render(self.seed_with_targets("targets: []"))
        self.assertNotEqual(r.returncode, 0)

    def test_codex_hooks_merge_preserves_user_hooks(self):
        os.makedirs(os.path.join(self.proj, ".codex"))
        user_hooks = {"hooks": {
            "PreToolUse": [{"matcher": "Bash", "hooks": [
                {"type": "command", "command": "echo user-hook"}]}],
            "SessionStart": [{"hooks": [
                {"type": "command", "command": "echo user-start"}]}]}}
        with open(os.path.join(self.proj, ".codex", "hooks.json"), "w", encoding="utf-8") as f:
            json.dump(user_hooks, f)
        r = self.render()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        merged = json.loads(self.read_proj(".codex/hooks.json"))
        text = json.dumps(merged)
        self.assertIn("echo user-hook", text)
        self.assertIn("echo user-start", text)
        self.assertIn("protect_paths.py", text)
        self.assertIn("apply_patch", text)
        # 재렌더해도 사용자 훅이 중복되지 않는다
        self.assertEqual(self.render().returncode, 0)
        merged2 = json.loads(self.read_proj(".codex/hooks.json"))
        self.assertEqual(json.dumps(merged2).count("echo user-hook"), 1)
        self.assertEqual(self.doctor().returncode, 0)

    def test_codex_config_existing_not_overwritten(self):
        os.makedirs(os.path.join(self.proj, ".codex"))
        original = '# 사용자 설정\napproval_policy = "untrusted"\n'
        with open(os.path.join(self.proj, ".codex", "config.toml"), "w", encoding="utf-8") as f:
            f.write(original)
        r = self.render()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(self.read_proj(".codex/config.toml"), original)
        self.assertTrue(self.exists(".codex/config.toml.new"))
        self.assertIn("approval_policy", self.read_proj(".codex/config.toml.new"))

    def test_protect_hook_codex_apply_patch(self):
        self.assertEqual(self.render().returncode, 0)
        hook = os.path.join(self.proj, ".claude", "hooks", "protect_paths.py")

        def call(payload):
            return subprocess.run([sys.executable, hook],
                                  input=json.dumps(payload),
                                  capture_output=True, text=True, encoding="utf-8")

        def patch(*headers):
            body = "*** Begin Patch\n" + "".join(
                f"{h}\n+content\n" for h in headers) + "*** End Patch"
            return {"tool_name": "apply_patch", "tool_input": {"command": body}}

        self.assertEqual(call(patch("*** Add File: .env")).returncode, 2)
        self.assertEqual(call(patch("*** Update File: .env.local")).returncode, 2)
        self.assertEqual(call(patch("*** Delete File: config/.env")).returncode, 2)
        self.assertEqual(call(patch("*** Add File: .env.example")).returncode, 0)
        self.assertEqual(call(patch("*** Update File: src/app.py")).returncode, 0)
        self.assertEqual(call(patch("*** Update File: src/app.py",
                                    "*** Add File: .env")).returncode, 2)
        # Claude 형식도 그대로 동작한다
        self.assertEqual(call({"tool_name": "Edit",
                               "tool_input": {"file_path": ".env"}}).returncode, 2)
        self.assertEqual(call({"tool_name": "Read",
                               "tool_input": {"file_path": "src/app.py"}}).returncode, 0)
        self.assertEqual(call({"tool_name": "Bash",
                               "tool_input": {"command": "curl https://example.com"}}).returncode, 2)
        self.assertEqual(call({"tool_name": "Bash",
                               "tool_input": {"command": "echo curl"}}).returncode, 0)

    def test_codex_config_mapping(self):
        try:
            import tomllib
        except ImportError:
            self.skipTest("tomllib 없음 (Python 3.11 미만)")

        def render_config(text):
            self.assertEqual(self.render(text).returncode, 0)
            return tomllib.loads(self.read_proj(".codex/config.toml"))

        # 예제: gated + bypass forbidden + sandbox on + network ask
        config = render_config(self.seed_text)
        self.assertEqual(config["approval_policy"], "on-request")
        self.assertEqual(config["sandbox_mode"], "workspace-write")
        self.assertIs(config["sandbox_workspace_write"]["network_access"], False)
        # context7 버전 핀 유지
        self.assertEqual(config["mcp_servers"]["context7"]["command"], "npx")
        self.assertIn("@upstash/context7-mcp@1.0.0",
                      config["mcp_servers"]["context7"]["args"])

        # auto + bypass forbidden → never 금지, on-request로 제한
        text = self.seed_text.replace("level: gated", "level: auto")
        self.assertEqual(render_config(text)["approval_policy"], "on-request")
        # auto + disposable-only → never
        text = text.replace("bypass_permissions: forbidden",
                            "bypass_permissions: disposable-only")
        self.assertEqual(render_config(text)["approval_policy"], "never")
        # network allow → true
        text = self.seed_text.replace("network: ask", "network: allow")
        config = render_config(text)
        self.assertIs(config["sandbox_workspace_write"]["network_access"], True)
        # sandbox off (위험 수용 기록 필요) → danger-full-access
        text = self.seed_text.replace("sandbox: true", "sandbox: false").replace(
            "risk_acceptance: []",
            'risk_acceptance: [{target: sandbox-off, accepted: true, reason: "격리 VM에서만 실행한다"}]')
        self.assertEqual(render_config(text)["sandbox_mode"],
                         "danger-full-access")

    def test_doctor_codex_tamper_and_residual_warn(self):
        self.assertEqual(self.render().returncode, 0)
        # config.toml 매핑을 바꾸면 doctor FAIL
        path = os.path.join(self.proj, ".codex", "config.toml")
        with open(path, "w", encoding="utf-8") as f:
            f.write(self.read_proj(".codex/config.toml").replace(
                'approval_policy = "on-request"', 'approval_policy = "never"'))
        d = self.doctor()
        self.assertNotEqual(d.returncode, 0)
        self.assertIn("config.toml 매핑 불일치", d.stdout)
        # hooks.json을 깨면 doctor FAIL
        self.assertEqual(self.render().returncode, 0)
        with open(os.path.join(self.proj, ".codex", "hooks.json"), "w", encoding="utf-8") as f:
            f.write("{broken")
        d = self.doctor()
        self.assertNotEqual(d.returncode, 0)
        self.assertIn("hooks.json 파싱 실패", d.stdout)
        # targets를 claude만으로 바꿔 재렌더: 잔존 Codex 파일은 WARN, FAIL 아님
        self.assertEqual(self.render().returncode, 0)
        r = self.render(self.seed_with_targets("targets: [claude-code]"))
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("잔존", r.stdout + r.stderr)
        self.assertTrue(self.exists("AGENTS.md"))  # 자동 삭제 안 함
        d = self.doctor()
        self.assertEqual(d.returncode, 0, d.stdout + d.stderr)
        self.assertIn("WARN", d.stdout)
        self.assertIn("잔존 파일", d.stdout)
        self.assertIn("FAIL 0", d.stdout)

    def test_agents_claude_common_body_identical(self):
        self.assertEqual(self.render().returncode, 0)

        def common(rel):
            text = self.read_proj(rel)
            start = text.index("<!-- harness:common:start")
            start = text.index("\n", start) + 1
            end = text.index("<!-- harness:common:end -->")
            return text[start:end].strip("\n")

        self.assertEqual(common("CLAUDE.md"), common("AGENTS.md"))
        agents = self.read_proj("AGENTS.md")
        self.assertIn("## 호스트 설정 — Codex", agents)
        self.assertIn("/hooks", agents)
        self.assertIn("reviewer", agents)
        self.assertIn("## 호스트 설정 — Claude Code", self.read_proj("CLAUDE.md"))

    def test_init_seed_has_targets(self):
        proj = os.path.join(self.tmp.name, "init-proj")
        r = run("init_seed.py", proj, "demo")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        with open(os.path.join(proj, "harness-seed.yaml"), encoding="utf-8") as f:
            self.assertIn("targets: [claude-code, codex]", f.read())

    def test_ralph_agent_codex_mock(self):
        proj = os.path.join(self.tmp.name, "ralph-codex")
        os.makedirs(os.path.join(proj, "bin"))
        with open(os.path.join(proj, "verify.sh"), "w", encoding="utf-8") as f:
            f.write("#!/usr/bin/env bash\nexit 0\n")
        with open(os.path.join(proj, "tasks.yaml"), "w", encoding="utf-8") as f:
            f.write("tasks:\n  - id: T-1\n    title: mock 작업\n"
                    "    status: todo\n    attempts: 0\n")
        with open(os.path.join(proj, "harness-seed.yaml"), "w",
                  encoding="utf-8") as f:
            f.write("targets: [codex, claude-code]\n")
        # 목 codex/claude 실행 파일: 호출 인자를 기록한다.
        # 기록은 python 헬퍼로 한다 (cmd echo 인자전개 방식은 특수문자에서 깨짐).
        calls_path = os.path.join(proj, "calls.txt")
        with open(os.path.join(proj, "bin", "mock_recorder.py"), "w",
                  encoding="utf-8", newline="\n") as f:
            f.write("import os, sys\n"
                    "data = sys.stdin.read()\n"
                    "pf = os.environ.get('HARNESS_PROMPT_FILE', '')\n"
                    "file_data = open(pf, encoding='utf-8').read() if pf and os.path.exists(pf) else ''  # mock\n"
                    f"with open({calls_path!r}, 'a', encoding='utf-8') as fh:\n"
                    "    fh.write(' '.join(sys.argv[1:]) + '\\n')\n"
                    "    fh.write(data + '\\n' + file_data + '\\n')\n")
        for name in ("codex", "claude"):
            script = os.path.join(proj, "bin", name)
            with open(script, "w", encoding="utf-8") as f:
                f.write("#!/bin/sh\n"
                        f"exec \"{sys.executable}\" "
                        f"\"{proj}/bin/mock_recorder.py\" {name} \"$@\"\n")
            os.chmod(script, 0o755)
            with open(script + ".bat", "w", newline="\r\n", encoding="utf-8") as f:
                f.write("@echo off\r\n"
                        f"\"{sys.executable}\" \"%~dp0mock_recorder.py\" "
                        f"{name} %*\r\n")
        env = dict(os.environ)
        env["PATH"] = os.path.join(proj, "bin") + os.pathsep + env["PATH"]

        def ralph(*extra):
            return subprocess.run(
                [sys.executable, os.path.join(SCRIPTS, "ralph_loop.py"),
                 "--project-dir", proj, *extra],
                capture_output=True, text=True, encoding="utf-8", env=env)

        # 기본값: seed targets 첫 항목(codex) → codex exec
        r = ralph()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        with open(os.path.join(proj, "calls.txt"), encoding="utf-8") as f:
            calls = f.read()
        self.assertIn("codex exec", calls)
        self.assertIn("T-1", calls)
        self.assertNotIn("claude", calls)
        # --agent claude 명시
        with open(os.path.join(proj, "tasks.yaml"), "w", encoding="utf-8") as f:
            f.write("tasks:\n  - id: T-2\n    title: mock 작업 2\n"
                    "    status: todo\n    attempts: 0\n")
        r = ralph("--agent", "claude")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        with open(os.path.join(proj, "calls.txt"), encoding="utf-8") as f:
            self.assertIn("claude -p", f.read())
        # --help에 --agent 반영
        r = run("ralph_loop.py", "--help")
        self.assertEqual(r.returncode, 0)
        self.assertIn("--agent", r.stdout)
        self.assertIn("codex", r.stdout)

    # --- v1.0.0: 문서 (호스트 중립화/설치/한계) ---------------------------
    def read_pkg(self, rel):
        with open(os.path.join(ROOT, rel), encoding="utf-8") as f:
            return f.read()

    def test_skill_md_host_neutral(self):
        skill = self.read_pkg("SKILL.md")
        self.assertIn("버전: 0.12.21", skill)
        # 양쪽 설치 경로 병기
        self.assertIn(".claude/skills/harness-interview", skill)
        self.assertIn(".agents/skills/harness-interview", skill)
        self.assertIn("~/.agents/skills/harness-interview", skill)
        # 스크립트 경로는 호스트별 기준을 명시하고 CLAUDE 변수 전제만으로 쓰지 않는다
        self.assertIn("SKILL_DIR", skill)
        self.assertNotIn('"${CLAUDE_SKILL_DIR}/scripts/', skill)
        # 인터뷰 targets 질문 + 선권고 both
        self.assertIn("targets", skill)
        self.assertIn("both", skill)
        # Codex 신뢰 승인 절차와 한계
        self.assertIn("/hooks", skill)
        self.assertIn("AGENTS.md", skill)
        self.assertIn(".codex/config.toml", skill)
        self.assertIn(".codex/hooks.json", skill)

    def test_readme_and_references_codex(self):
        readme = self.read_pkg("README.md")
        self.assertIn("1.0.0", readme)
        self.assertIn(".agents/skills", readme)
        self.assertIn("AGENTS.md", readme)
        self.assertIn("/hooks", readme)
        self.assertIn("targets", readme)
        schema = self.read_pkg("references/harness-seed-schema.md")
        self.assertIn("targets", schema)
        self.assertIn("claude-code", schema)
        rules = self.read_pkg("references/generation-rules.md")
        self.assertIn(".codex/config.toml", rules)
        self.assertIn("approval_policy", rules)
        self.assertIn("apply_patch", rules)
        dims = self.read_pkg("references/interview-dimensions.md")
        self.assertIn("targets", dims)
        changelog = self.read_pkg("CHANGELOG.md")
        self.assertIn("## 1.0.0", changelog)
        self.assertIn("Codex", changelog)

    def test_codex_only_managed_and_url_mcp_warnings(self):
        # managed settings는 Claude 전용: codex만이면 만들지 않고 경고한다
        text = self.seed_with_targets("targets: [codex]").replace(
            "managed_settings: false", "managed_settings: true")
        r = self.render(text)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("managed", r.stdout + r.stderr)
        self.assertFalse(self.exists(".harness/managed-settings.json"))
        # url 방식 MCP는 config.toml로 변환하지 않고 주석+경고로 남긴다
        text = self.seed_with_targets("targets: [codex]").replace(
            "allowlist: [context7]",
            'allowlist: [{name: remote-mcp, url: "https://example.com/mcp"}]')
        r = self.render(text)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("remote-mcp", r.stdout + r.stderr)
        config = self.read_proj(".codex/config.toml")
        self.assertIn("remote-mcp", config)  # 주석으로 안내
        self.assertNotIn("[mcp_servers.remote-mcp]", config)
        self.assertEqual(self.doctor().returncode, 0)

    # --- TDD 모드 (verification.tdd) --------------------------------------
    def seed_with_tdd(self, mode):
        """예제 seed에 verification.tdd를 넣거나(mode=None) 뺀 텍스트."""
        lines = [l for l in self.seed_text.splitlines()
                 if not l.strip().startswith(("tdd:", "tdd_confirmed:"))]
        if mode is not None:
            out = []
            for l in lines:
                out.append(l)
                if l.strip().startswith("stop_hook_timeout_sec:"):
                    out.append(f"  tdd: {mode}")
            lines = out
        return "\n".join(lines) + "\n"

    def test_tdd_recommended_render(self):
        r = self.render(self.seed_with_tdd("recommended"))
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        for rel in ("CLAUDE.md", "AGENTS.md", ".claude/rules/guardrails.md"):
            body = self.read_proj(rel)
            self.assertIn("TDD", body, rel)
            self.assertIn("실패하는 테스트를 먼저", body, rel)
        reviewer = self.read_proj(".claude/agents/reviewer.md")
        self.assertIn("테스트가 구현보다 먼저", reviewer)
        self.assertIn("경고", reviewer)
        policy = json.loads(self.read_proj(".harness/policy.json"))
        self.assertEqual(policy["verification"]["tdd"], "recommended")
        self.assertEqual(self.doctor().returncode, 0)

    def test_tdd_required_render_and_reviewer_fail(self):
        r = self.render(self.seed_with_tdd("required"))
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        for rel in ("CLAUDE.md", "AGENTS.md"):
            body = self.read_proj(rel)
            self.assertIn("TDD 필수", body, rel)
            self.assertIn("실패하는 테스트를 먼저", body, rel)
        reviewer = self.read_proj(".claude/agents/reviewer.md")
        self.assertIn("테스트 선행 증거", reviewer)
        self.assertIn("FAIL", reviewer)
        policy = json.loads(self.read_proj(".harness/policy.json"))
        self.assertEqual(policy["verification"]["tdd"], "required")
        self.assertEqual(self.doctor().returncode, 0)

    def test_tdd_off_and_legacy_seed_no_tdd_text(self):
        # 명시적 off는 확정된 값이므로 TDD 문구·선택 안내가 없다.
        r = self.render(self.seed_with_tdd("off"))
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        for rel in ("CLAUDE.md", "AGENTS.md",
                    ".claude/rules/guardrails.md",
                    ".claude/agents/reviewer.md"):
            self.assertNotIn("TDD", self.read_proj(rel), rel)
        policy = json.loads(self.read_proj(".harness/policy.json"))
        self.assertEqual(policy["verification"]["tdd"], "off")
        self.assertEqual(self.doctor().returncode, 0)
        # v0.9.8: tdd 자체가 없는 구버전 seed는 미확정이라 구현 착수 전
        # 선택 안내만 들어가고 모드 문구(권고/필수)는 들어가지 않는다.
        r = self.render(self.seed_with_tdd(None))
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        claude = self.read_proj("CLAUDE.md")
        self.assertIn("구현 착수 전 확인 — TDD 모드 선택", claude)
        self.assertNotIn("TDD 권고:", claude)
        self.assertNotIn("TDD 필수:", claude)
        policy = json.loads(self.read_proj(".harness/policy.json"))
        self.assertEqual(policy["verification"]["tdd"], "off")
        self.assertEqual(self.doctor().returncode, 0)

    def test_tdd_validate_enum_rejected(self):
        seed = self.write_seed(self.seed_with_tdd("sometimes"))
        r = run("validate_seed.py", seed)
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("tdd", r.stdout + r.stderr)
        r = self.render(self.seed_with_tdd("sometimes"))
        self.assertNotEqual(r.returncode, 0)

    def test_tdd_example_seed_is_recommended(self):
        self.assertIn("tdd: recommended", self.seed_text)

    def test_tdd_doctor_policy_mismatch(self):
        self.assertEqual(self.render(self.seed_with_tdd("required")).returncode, 0)
        # seed만 바꾸고 재렌더 안 하면 doctor가 불일치를 잡는다
        self.write_seed(self.seed_with_tdd("off"))
        d = self.doctor()
        self.assertNotEqual(d.returncode, 0)

    def test_tdd_ralph_prompt_required(self):
        proj = os.path.join(self.tmp.name, "ralph-tdd")
        os.makedirs(proj)
        with open(os.path.join(proj, "verify.sh"), "w", encoding="utf-8") as f:
            f.write("#!/usr/bin/env bash\nexit 0\n")
        with open(os.path.join(proj, "tasks.yaml"), "w", encoding="utf-8") as f:
            f.write("tasks:\n  - id: T-1\n    title: tdd 작업\n"
                    "    status: todo\n    attempts: 0\n")
        with open(os.path.join(proj, "fake_agent.py"), "w", encoding="utf-8") as f:
            f.write("import sys\n"
                    "open('prompt.txt', 'w', encoding='utf-8').write(sys.stdin.read())\n")

        def ralph_with_seed(seed_text):
            with open(os.path.join(proj, "harness-seed.yaml"), "w",
                      encoding="utf-8") as f:
                f.write(seed_text)
            with open(os.path.join(proj, "tasks.yaml"), "w",
                      encoding="utf-8") as f:
                f.write("tasks:\n  - id: T-1\n    title: tdd 작업\n"
                        "    status: todo\n    attempts: 0\n")
            r = run("ralph_loop.py", "--project-dir", proj,
                    "--agent-cmd", f"{sys.executable} fake_agent.py")
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            with open(os.path.join(proj, "prompt.txt"), encoding="utf-8") as f:
                return f.read()

        prompt = ralph_with_seed("verification:\n  tdd: required\n")
        self.assertIn("실패하는 테스트", prompt)
        self.assertIn("실패 확인", prompt)
        self.assertIn("리팩터", prompt)
        prompt = ralph_with_seed("verification:\n  tdd: recommended\n")
        self.assertIn("TDD 권고", prompt)
        prompt = ralph_with_seed("verification:\n  tdd: off\n")
        self.assertNotIn("TDD", prompt)
        prompt = ralph_with_seed("targets: [codex]\n")  # 구버전 seed
        self.assertNotIn("TDD", prompt)

    # --- v1.1.0: 요구사항 생성(Interview Me)/적합성 점검(Grill Me) -----
    def write_spec_seed(self, text, name="spec-seed.yaml"):
        path = os.path.join(self.proj, name)
        with open(path, "w", encoding="utf-8") as f:
            f.write(text)
        return path

    def test_req_check_detects_duplicates_conflicts_and_gaps(self):
        seed = self.write_spec_seed(
            'project: demo\n'
            'problem: "주문 누락"\n'
            'scope_out:\n  - "쿠폰 프로모션"\n'
            'pm:\n  mode: basic\n'
            'requirements:\n'
            '  - id: REQ-001\n'
            '    title: "주문 생성 API"\n'
            '    priority: must\n'
            '    acceptance: "유효한 요청 시 201 반환"\n'
            '  - id: REQ-001\n'
            '    title: "주문 생성 API 구현"\n'
            '    priority: must\n'
            '    owner: team-a\n'
            '    due: "2027-01-15"\n'
            '    milestone: M1\n'
            '  - id: REQ-003\n'
            '    title: "쿠폰 프로모션 적용"\n'
            '    priority: should\n'
            '    owner: team-b\n'
            '    due: "2027-02-01"\n'
            '    milestone: M1\n'
            '    acceptance: "빠르게 잘 동작한다"\n'
            'nonfunctional:\n  - "응답 시간 p95 300ms 이하"\n'
            'architecture:\n  data: "주문 데이터는 주문 서비스가 소유"\n')
        r = run("req_check.py", seed)
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        for needle in ("P0", "ID 중복", "제목 유사 중복", "scope_out",
                       "수용 기준 없음", "측정 불가", "owner", "due",
                       "milestone", "휴리스틱"):
            self.assertIn(needle, r.stdout)
        rj = run("req_check.py", seed, "--json")
        self.assertEqual(rj.returncode, 1, rj.stdout + rj.stderr)
        data = json.loads(rj.stdout)
        codes = {f["code"] for f in data["findings"]}
        self.assertTrue({"duplicate-id", "similar-title", "scope-out-overlap",
                         "acceptance-missing", "acceptance-vague",
                         "pm-field-missing"} <= codes)
        self.assertTrue(all(f["severity"] in ("P0", "P1", "P2")
                            for f in data["findings"]))
        self.assertIn("summary", data)

    def test_req_check_example_seed_clean(self):
        example = os.path.join(ROOT, "examples", "spec-seed.example.yaml")
        r = run("req_check.py", example)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("발견 항목 없음", r.stdout)
        rj = run("req_check.py", example, "--json")
        self.assertEqual(rj.returncode, 0, rj.stdout + rj.stderr)
        self.assertEqual(json.loads(rj.stdout)["findings"], [])

    def test_req_check_category_absence_signals(self):
        seed = self.write_spec_seed(
            'project: demo\n'
            'requirements:\n'
            '  - id: REQ-001\n'
            '    title: "목록 화면"\n'
            '    priority: should\n'
            '    acceptance: "항목 20개까지 1초 안에 표시"\n')
        r = run("req_check.py", seed, "--json")
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        codes = {f["code"] for f in json.loads(r.stdout)["findings"]}
        self.assertTrue({"nonfunctional-missing", "security-signal-missing",
                         "data-signal-missing"} <= codes)

    def test_req_check_help_and_missing_file_korean(self):
        r = run("req_check.py", "--help")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("req_check", r.stdout)
        r = run("req_check.py", os.path.join(self.proj, "nope.yaml"))
        self.assertEqual(r.returncode, 2)
        self.assertIn("오류", r.stderr)
        self.assertNotIn("Traceback", r.stderr)

    def test_requirement_create_and_grill_docs(self):
        def read_pkg(rel):
            with open(os.path.join(ROOT, rel), encoding="utf-8") as f:
                return f.read()
        create = read_pkg("references/requirement-create.md")
        for needle in ("Interview Me", "선권고", "승인/수정/거절", "PM",
                       "기획", "설계자", "KPI", "사용자 흐름", "예외",
                       "계약", "데이터 소유", "마이그레이션", "중복",
                       "충돌", "게이트", "수용 기준", "traceability",
                       "tasks", "스냅샷"):
            self.assertIn(needle, create)
        grill = read_pkg("references/requirement-grill.md")
        for needle in ("Grill Me", "틀렸다고 가정", "PM", "기획", "설계자",
                       "P0", "P1", "P2", "추가 항목 목록", "적합",
                       "보완 필요", "재검토", "점검만으로",
                       "Interview Me", "롤백", "정책 충돌", "계약 깨짐"):
            self.assertIn(needle, grill)
        skill = read_pkg("SKILL.md")
        for needle in ("신규 요구사항", "requirement-create.md",
                       "requirement-grill.md", "적합성 점검", "req_check.py",
                       "버전: 0.12.21"):
            self.assertIn(needle, skill)
        readme = read_pkg("README.md")
        for needle in ("1.1.0", "req_check.py", "Interview Me", "Grill Me",
                       "audit_spec"):
            self.assertIn(needle, readme)
        self.assertIn("## 1.1.0", read_pkg("CHANGELOG.md"))



if __name__ == "__main__":
    unittest.main()
