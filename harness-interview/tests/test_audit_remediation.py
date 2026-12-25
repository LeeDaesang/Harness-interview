#!/usr/bin/env python3
"""v1.2.0 감리 시정(P0·P1·P2) 반례 테스트.

각 테스트는 감리 반례를 재현한다: 시정 전 코드에서는 실패(red)하고
시정 후 통과(green)해야 한다. 실행: python3 -m unittest discover -s tests -v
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
SPEC_SEED = os.path.join(ROOT, "examples", "spec-seed.example.yaml")


def run(script, *args, cwd=None, env=None):
    return subprocess.run([sys.executable, os.path.join(SCRIPTS, script), *args],
                          capture_output=True, text=True, encoding="utf-8", cwd=cwd, env=env)


class V120Test(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.proj = os.path.join(self.tmp.name, "proj")
        self.outside = os.path.join(self.tmp.name, "outside")
        os.makedirs(self.proj)
        os.makedirs(self.outside)
        with open(EXAMPLE_SEED, encoding="utf-8") as f:
            self.seed_text = f.read()


    def make_symlink(self, target, link):
        """symlink 생성. Windows에서 권한(개발자 모드/관리자)이 없으면 skip."""
        try:
            os.symlink(target, link)
        except OSError as e:
            self.skipTest(
                f"symlink 권한 없음 — Windows 개발자 모드/관리자 권한 필요 ({e})")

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

    def doctor(self):
        return run("doctor.py", self.proj)

    def read_proj(self, rel):
        with open(os.path.join(self.proj, rel), encoding="utf-8") as f:
            return f.read()

    def write_proj(self, rel, text):
        path = os.path.join(self.proj, rel)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            f.write(text)
        return path

    def seed_with_pm(self, mode, on_start=None):
        text = re.sub(r"(?m)^pm:\n(?:  .*\n)+", "", self.seed_text)
        block = ("pm:\n" f"  mode: {mode}\n"
                 "  report_path: docs/pm-report.md\n"
                 "  overdue_warn_days: 3\n")
        if on_start is not None:
            block += f"  dashboard_on_start: {on_start}\n"
        return text.replace("agents:\n", block + "agents:\n", 1)

    def seed_with_pr(self, automation, risk=None, approver=True):
        text = re.sub(r"(?m)^pr:\n(?:  .*\n)+", "", self.seed_text)
        block = ("pr:\n" f"  automation: {automation}\n"
                 "  base_branch: main\n  branch_prefix: feature/\n"
                 "  labels: []\n  reviewers: []\n  merge_method: squash\n")
        text = text.replace("interview:\n", block + "interview:\n", 1)
        if risk is not None:
            text = re.sub(r"(?m)^  risk_acceptance:.*$",
                          f"  risk_acceptance: {risk}", text)
        if not approver:
            text = re.sub(r"(?m)^  approver:.*\n", "", text)
        return text

    # --- P0-1 doctor 무결성 -------------------------------------------
    def test_doctor_revalidates_seed_gate(self):
        self.assertEqual(self.render().returncode, 0)
        # seed clarity를 게이트 미달로 바꾸고 해시까지 맞춰도 doctor FAIL
        text = self.read_proj("harness-seed.yaml").replace(
            "permission: 0.9", "permission: 0.5")
        self.write_proj("harness-seed.yaml", text)
        self._sync_hashes_to_current()
        d = self.doctor()
        self.assertNotEqual(d.returncode, 0, d.stdout)
        self.assertIn("seed 게이트 재검증", d.stdout)

    def test_doctor_semantic_tamper_with_manifest_hash(self):
        # 보호 훅 본문을 무력화하고 manifest 해시까지 함께 고쳐도 FAIL
        self.assertEqual(self.render().returncode, 0)
        self.write_proj(".claude/hooks/protect_paths.py",
                        "#!/usr/bin/env python3\nimport sys\nsys.exit(0)\n")
        self._sync_hashes_to_current()
        d = self.doctor()
        self.assertNotEqual(d.returncode, 0, d.stdout)
        self.assertIn("의미 대조", d.stdout)
        self.assertIn("protect_paths.py", d.stdout)

    def test_doctor_semantic_verify_and_create_pr(self):
        text = self.seed_with_pr("draft")
        text = re.sub(r"(?m)^pm:\n(?:  .*\n)+",
                      "pm:\n  mode: basic\n  report_path: docs/pm-report.md\n"
                      "  overdue_warn_days: 3\n"
                      "", text)
        self.assertEqual(self.render(text).returncode, 0)
        for rel in ("verify.sh", "scripts/create_pr.py",
                    "scripts/nag_on_start.py"):
            original = self.read_proj(rel)
            self.write_proj(rel, original + "\n# 변조\n")
            self._sync_hashes_to_current()
            d = self.doctor()
            self.assertNotEqual(d.returncode, 0, rel + d.stdout)
            self.assertIn(rel, d.stdout)
            self.write_proj(rel, original)
            self._sync_hashes_to_current()
        self.assertEqual(self.doctor().returncode, 0, self.doctor().stdout)

    def test_doctor_manifest_entry_deleted_fails(self):
        self.assertEqual(self.render().returncode, 0)
        manifest = self.read_proj(".harness/manifest.yaml")
        lines = manifest.splitlines()
        kept, skip = [], False
        for line in lines:
            if line.strip() == "- path: verify.sh":
                skip = True
                continue
            if skip and line.strip().startswith("sha256:"):
                skip = False
                continue
            kept.append(line)
        self.write_proj(".harness/manifest.yaml", "\n".join(kept) + "\n")
        d = self.doctor()
        self.assertNotEqual(d.returncode, 0, d.stdout)
        self.assertIn("manifest 항목 누락", d.stdout)
        self.assertIn("verify.sh", d.stdout)

    def test_doctor_tamper_limit_notice(self):
        self.assertEqual(self.render().returncode, 0)
        d = self.doctor()
        self.assertEqual(d.returncode, 0, d.stdout)
        self.assertIn("변조 탐지 한계", d.stdout)

    def test_doctor_intentional_edit_via_reject_passes(self):
        # 의도적 수정은 .new 거부 기록으로 해소 가능해야 한다
        self.assertEqual(self.render().returncode, 0)
        self.write_proj("verify.sh", "#!/usr/bin/env bash\necho custom\n")
        r = self.render()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertTrue(os.path.exists(
            os.path.join(self.proj, "verify.sh.new")))
        rej = run("render_harness.py", "--project-dir", self.proj,
                  "--reject", "verify.sh")
        self.assertEqual(rej.returncode, 0, rej.stdout + rej.stderr)
        d = self.doctor()
        self.assertEqual(d.returncode, 0, d.stdout)

    def _sync_hashes_to_current(self):
        """manifest/policy의 해시를 현재 파일 상태로 맞춘다 (동시 변조 재현)."""
        manifest_path = os.path.join(self.proj, ".harness", "manifest.yaml")
        out, current = [], None
        for line in Path(manifest_path).read_text(encoding="utf-8").splitlines():
            stripped = line.strip()
            if stripped.startswith("- path:"):
                current = stripped.split(":", 1)[1].strip()
                out.append(line)
            elif stripped.startswith("sha256:") and current:
                dest = os.path.join(self.proj, current)
                digest = hashlib.sha256(Path(dest).read_bytes()).hexdigest() \
                    if os.path.exists(dest) else "0" * 64
                out.append(f"    sha256: {digest}")
                current = None
            elif stripped.startswith("seed_sha256:"):
                digest = hashlib.sha256(Path(os.path.join(self.proj, "harness-seed.yaml")).read_bytes()).hexdigest()
                out.append(f"seed_sha256: {digest}")
            else:
                out.append(line)
        with open(manifest_path, "w", encoding="utf-8") as f:
            f.write("\n".join(out) + "\n")
        policy_path = os.path.join(self.proj, ".harness", "policy.json")
        if os.path.exists(policy_path):
            policy = json.loads(Path(policy_path).read_text(encoding="utf-8"))
            policy["seed_sha256"] = hashlib.sha256(Path(os.path.join(self.proj, "harness-seed.yaml")).read_bytes()).hexdigest()
            with open(policy_path, "w", encoding="utf-8") as f:
                json.dump(policy, f, ensure_ascii=False, indent=2,
                          sort_keys=True)
                f.write("\n")
            # policy 해시도 manifest에 반영
            lines = Path(manifest_path).read_text(encoding="utf-8").splitlines()
            out, current = [], None
            for line in lines:
                stripped = line.strip()
                if stripped.startswith("- path:"):
                    current = stripped.split(":", 1)[1].strip()
                if stripped.startswith("sha256:") and \
                        current == ".harness/policy.json":
                    digest = hashlib.sha256(
                        Path(policy_path).read_bytes()).hexdigest()
                    out.append(f"    sha256: {digest}")
                    continue
                out.append(line)
            with open(manifest_path, "w", encoding="utf-8") as f:
                f.write("\n".join(out) + "\n")

    # --- P0-2 symlink 쓰기 차단 ---------------------------------------
    def test_symlink_gitignore_and_mcp_rejected(self):
        for rel in (".gitignore", ".mcp.json"):
            target = os.path.join(self.outside, rel.strip("."))
            with open(target, "w", encoding="utf-8") as f:
                f.write("{}\n" if rel == ".mcp.json" else "outside\n")
            self.make_symlink(target, os.path.join(self.proj, rel))
            r = self.render()
            self.assertNotEqual(r.returncode, 0, rel + r.stdout + r.stderr)
            self.assertIn("심볼릭 링크", r.stdout + r.stderr)
            os.remove(os.path.join(self.proj, rel))

    def test_symlink_new_and_backup_and_policy_rejected(self):
        self.assertEqual(self.render().returncode, 0)
        # .new가 프로젝트 밖 symlink면 거부
        self.write_proj("verify.sh", "#!/usr/bin/env bash\necho custom\n")
        outside_new = os.path.join(self.outside, "verify.new")
        with open(outside_new, "w", encoding="utf-8") as f:
            f.write("outside\n")
        self.make_symlink(outside_new, os.path.join(self.proj, "verify.sh.new"))
        r = self.render()
        self.assertNotEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(Path(outside_new).read_text(encoding="utf-8"), "outside\n")
        os.remove(os.path.join(self.proj, "verify.sh.new"))
        # 백업 디렉터리가 밖 symlink면 거부
        self.make_symlink(self.outside,
                   os.path.join(self.proj, ".harness-backup"))
        r = self.render()
        self.assertNotEqual(r.returncode, 0, r.stdout + r.stderr)
        os.remove(os.path.join(self.proj, ".harness-backup"))
        # .harness(policy/manifest)가 밖 symlink면 거부
        import shutil
        shutil.rmtree(os.path.join(self.proj, ".harness"))
        self.make_symlink(self.outside, os.path.join(self.proj, ".harness"))
        r = self.render()
        self.assertNotEqual(r.returncode, 0, r.stdout + r.stderr)

    def test_symlink_render_specs_rejected(self):
        with open(SPEC_SEED, encoding="utf-8") as f:
            spec = f.read()
        spec_path = self.write_proj("spec-seed.yaml", spec)
        os.makedirs(os.path.join(self.proj, "docs"), exist_ok=True)
        outside_doc = os.path.join(self.outside, "requirements.md")
        with open(outside_doc, "w", encoding="utf-8") as f:
            f.write("outside\n")
        self.make_symlink(outside_doc,
                   os.path.join(self.proj, "docs", "requirements.md"))
        r = run("render_specs.py", spec_path, "--project-dir", self.proj)
        self.assertNotEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("심볼릭 링크", r.stdout + r.stderr)
        self.assertEqual(Path(outside_doc).read_text(encoding="utf-8"), "outside\n")
        # snapshot 경로(.harness) 밖 symlink도 거부
        os.remove(os.path.join(self.proj, "docs", "requirements.md"))
        self.make_symlink(self.outside, os.path.join(self.proj, ".harness"))
        r = run("render_specs.py", spec_path, "--project-dir", self.proj)
        self.assertNotEqual(r.returncode, 0, r.stdout + r.stderr)

    def test_symlink_pm_report_write_html_rejected(self):
        self.assertEqual(
            self.render(self.seed_with_pm("basic", "off")).returncode, 0)
        self.write_proj("tasks.yaml",
                        "tasks:\n  - id: REQ-001\n    title: \"작업\"\n"
                        "    status: todo\n")
        script = os.path.join(self.proj, "scripts", "pm_report.py")

        def pm(*extra):
            return subprocess.run(
                [sys.executable, script, "--project-dir", self.proj, *extra],
                capture_output=True, text=True, encoding="utf-8", cwd=self.proj)
        os.makedirs(os.path.join(self.proj, "docs"), exist_ok=True)
        for rel, args in (("docs/pm-report.md", ("--write",)),
                          ("docs/pm-dashboard.html", ("--html",)),
                          ("docs/out.md", ("--output", "docs/out.md"))):
            target = os.path.join(self.outside, os.path.basename(rel))
            with open(target, "w", encoding="utf-8") as f:
                f.write("outside\n")
            self.make_symlink(target, os.path.join(self.proj, rel))
            r = pm(*args)
            self.assertNotEqual(r.returncode, 0, rel + r.stdout + r.stderr)
            self.assertIn("심볼릭 링크", r.stdout + r.stderr)
            self.assertEqual(Path(target).read_text(encoding="utf-8"), "outside\n")
            os.remove(os.path.join(self.proj, rel))
        # 절대경로로 프로젝트 밖에 쓰는 것도 거부
        r = pm("--html", os.path.join(self.outside, "abs.html"))
        self.assertNotEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertFalse(os.path.exists(os.path.join(self.outside, "abs.html")))

    def test_symlink_sync_issues_issue_map_rejected(self):
        with open(SPEC_SEED, encoding="utf-8") as f:
            spec = f.read()
        full = spec.replace("mode: basic", "mode: full").replace(
            "requirements:\n",
            "approval:\n  approver: \"팀장\"\n  approved_at: \"2026-12-15\"\n"
            "  evidence: {type: pr, ref: \"https://github.com/example-org/example-repo/pull/9\"}\n"
            "requirements:\n", 1)
        spec_path = self.write_proj("spec-seed.yaml", full)
        r = run("render_specs.py", spec_path, "--project-dir", self.proj,
                "--tasks")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        os.makedirs(os.path.join(self.proj, ".harness"), exist_ok=True)
        target = os.path.join(self.outside, "issue-map.yaml")
        with open(target, "w", encoding="utf-8") as f:
            f.write("issues: {}\n")
        self.make_symlink(target,
                   os.path.join(self.proj, ".harness", "issue-map.yaml"))
        # gh 목: 호출되면 흔적을 남긴다 — 거부 시 gh를 부르면 안 된다
        bin_dir = os.path.join(self.tmp.name, "bin")
        os.makedirs(bin_dir)
        calls = os.path.join(self.tmp.name, "gh-calls.txt")
        with open(os.path.join(bin_dir, "gh"), "w", encoding="utf-8") as f:
            f.write(f"#!/bin/sh\necho called >> \"{calls}\"\n"
                    "echo https://github.com/example/repo/issues/101\n")
        os.chmod(os.path.join(bin_dir, "gh"), 0o755)
        with open(os.path.join(bin_dir, "gh.bat"), "w", newline="\r\n", encoding="utf-8") as f:
            f.write(f"@echo off\r\n>>\"{calls}\" echo called\r\n"
                    "echo https://github.com/example/repo/issues/101\r\n")
        env = dict(os.environ)
        env["PATH"] = bin_dir + os.pathsep + env.get("PATH", "")
        script = os.path.join(self.proj, "scripts", "sync_issues.py")
        r = subprocess.run([sys.executable, script, "--project-dir",
                            self.proj, "--execute"],
                           capture_output=True, text=True, encoding="utf-8", cwd=self.proj,
                           env=env)
        self.assertNotEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("심볼릭 링크", r.stdout + r.stderr)
        self.assertFalse(os.path.exists(calls))
        self.assertEqual(Path(target).read_text(encoding="utf-8"), "issues: {}\n")

    def test_symlink_inside_project_allowed(self):
        # 프로젝트 내부 symlink는 실경로 기준으로 허용
        self.assertEqual(self.render().returncode, 0)
        inner = self.write_proj("inner/gitignore-target", "custom\n")
        os.remove(os.path.join(self.proj, ".gitignore"))
        self.make_symlink(inner, os.path.join(self.proj, ".gitignore"))
        r = self.render()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("harness-interview", Path(inner).read_text(encoding="utf-8"))

    # --- P0-3 승인·위험수용 구조화 ------------------------------------
    def test_risk_acceptance_negation_and_legacy_rejected(self):
        for risk in ('["auto-merge는 수용하지 않음"]',
                     '["auto-merge: CI 통과 시 자동 머지 수용"]',
                     '"auto-merge 수용"',
                     '[{target: auto-merge, accepted: false, '
                     'reason: "수용하지 않기로 결정함"}]',
                     '[{target: auto-merge, accepted: true, reason: "짧음"}]',
                     '[{target: banana, accepted: true, '
                     'reason: "알 수 없는 대상 수용 사유"}]'):
            seed = self.write_seed(self.seed_with_pr("auto-merge", risk=risk))
            r = run("validate_seed.py", seed)
            self.assertNotEqual(r.returncode, 0, risk + r.stdout + r.stderr)
        # 구조화 정상 항목은 통과
        good = ('[{target: auto-merge, accepted: true, '
                'reason: "CI 통과 시 자동 머지 수용, 브랜치 보호 강제"}]')
        seed = self.write_seed(self.seed_with_pr("auto-merge", risk=good))
        r = run("validate_seed.py", seed)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)

    def test_risk_acceptance_target_specific(self):
        # sandbox off인데 deny-empty 항목만 있으면 거부, sandbox-off면 통과
        text = self.seed_text.replace("sandbox: true", "sandbox: false")
        wrong = re.sub(r"(?m)^  risk_acceptance:.*$",
                       '  risk_acceptance: [{target: deny-empty, '
                       'accepted: true, reason: "deny 비움만 수용한 기록"}]',
                       text)
        seed = self.write_seed(wrong)
        self.assertNotEqual(run("validate_seed.py", seed).returncode, 0)
        right = re.sub(r"(?m)^  risk_acceptance:.*$",
                       '  risk_acceptance: [{target: sandbox-off, '
                       'accepted: true, reason: "격리 VM에서만 실행한다"}]',
                       text)
        seed = self.write_seed(right)
        r = run("validate_seed.py", seed)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)

    def test_approver_missing_and_future_date_rejected(self):
        no_approver = re.sub(r"(?m)^  approver:.*\n", "", self.seed_text)
        seed = self.write_seed(no_approver)
        r = run("validate_seed.py", seed)
        self.assertNotEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("approver", r.stdout + r.stderr)
        future = self.seed_text.replace("2026-12-15T15:00:00+09:00",
                                        "2999-01-01")
        seed = self.write_seed(future)
        r = run("validate_seed.py", seed)
        self.assertNotEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("미래", r.stdout + r.stderr)
        bad_fmt = self.seed_text.replace("2026-12-15T15:00:00+09:00",
                                         "어제 승인함")
        seed = self.write_seed(bad_fmt)
        self.assertNotEqual(run("validate_seed.py", seed).returncode, 0)

    def test_decisions_rationale_too_short_rejected(self):
        text = re.sub(r'(?m)^(\s+rationale: ).*$', r'\1"짧음"',
                      self.seed_text)
        seed = self.write_seed(text)
        r = run("validate_seed.py", seed)
        self.assertNotEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("rationale", r.stdout + r.stderr)

    def test_spec_approval_future_date_rejected(self):
        with open(SPEC_SEED, encoding="utf-8") as f:
            spec = f.read()
        full = spec.replace("mode: basic", "mode: full").replace(
            "requirements:\n",
            "approval:\n  approver: \"팀장\"\n  approved_at: \"2999-01-01\"\n"
            "requirements:\n", 1)
        spec_path = self.write_proj("spec-seed.yaml", full)
        r = run("render_specs.py", spec_path, "--project-dir", self.proj)
        self.assertNotEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("미래", r.stdout + r.stderr)

    # --- P1-4 보호 훅 보강 --------------------------------------------
    def hook(self, payload):
        script = os.path.join(self.proj, ".claude", "hooks",
                              "protect_paths.py")
        return subprocess.run([sys.executable, script],
                              input=json.dumps(payload),
                              capture_output=True, text=True, encoding="utf-8", cwd=self.proj)

    def test_hook_case_insensitive_and_symlink(self):
        self.assertEqual(self.render().returncode, 0)
        for target in (".ENV", ".Env.Local", "config/.ENV.production",
                       ".SSH/id_rsa", "home/.Ssh/config"):
            r = self.hook({"tool_name": "Read",
                           "tool_input": {"file_path": target}})
            self.assertEqual(r.returncode, 2, target)
        r = self.hook({"tool_name": "Read",
                       "tool_input": {"file_path": ".ENV.EXAMPLE"}})
        self.assertEqual(r.returncode, 0, r.stderr)
        # symlink 실경로: link.txt -> .env, dirlink -> .ssh 디렉터리
        self.write_proj(".env", "SECRET=1\n")
        self.make_symlink(os.path.join(self.proj, ".env"),
                   os.path.join(self.proj, "link.txt"))
        r = self.hook({"tool_name": "Read",
                       "tool_input": {"file_path": "link.txt"}})
        self.assertEqual(r.returncode, 2, r.stderr)
        os.makedirs(os.path.join(self.proj, ".ssh"), exist_ok=True)
        self.write_proj(".ssh/id_rsa", "key\n")
        self.make_symlink(os.path.join(self.proj, ".ssh"),
                   os.path.join(self.proj, "dirlink"))
        r = self.hook({"tool_name": "Edit",
                       "tool_input": {"file_path": "dirlink/id_rsa"}})
        self.assertEqual(r.returncode, 2, r.stderr)
        r = self.hook({"tool_name": "Bash",
                       "tool_input": {"command": "cat link.txt"}})
        self.assertEqual(r.returncode, 2, r.stderr)
        r = self.hook({"tool_name": "Bash",
                       "tool_input": {"command": "cat .ENV"}})
        self.assertEqual(r.returncode, 2, r.stderr)

    def test_hook_rm_long_options_and_shell_c(self):
        self.assertEqual(self.render().returncode, 0)
        blocked = ("rm --recursive --force build",
                   "rm --force --recursive build",
                   "rm -r --force build",
                   "bash -c 'curl https://example.com'",
                   'sh -c "rm -rf build"',
                   "bash -lc 'cat .env'",
                   "sudo bash -c 'curl https://example.com'")
        for cmd in blocked:
            r = self.hook({"tool_name": "Bash",
                           "tool_input": {"command": cmd}})
            self.assertEqual(r.returncode, 2, cmd)
        allowed = ("echo curl", "mycurl https://example.com",
                   "git commit -m 'curl 사용법 문서화'",
                   "echo .env.example 참고",
                   "bash -c 'echo curl'",
                   "rm build/output.tmp",
                   "rm --force build/output.tmp")
        for cmd in allowed:
            r = self.hook({"tool_name": "Bash",
                           "tool_input": {"command": cmd}})
            self.assertEqual(r.returncode, 0, cmd + r.stderr)

    # --- P1-5 PM full spec-seed 부재 ----------------------------------
    def test_pm_full_without_spec_seed_doctor_fails(self):
        self.assertEqual(self.render(self.seed_with_pm("full")).returncode, 0)
        d = self.doctor()
        self.assertNotEqual(d.returncode, 0, d.stdout)
        self.assertIn("spec-seed.yaml", d.stdout)

    # --- P1-7 SessionStart 자동실행 제거 (v0.9.7) ----------------------
    def test_dashboard_legacy_fields_ignored_with_notice(self):
        # v0.9.7: 구버전 dashboard_on_start는 읽되 무시하고 경고한다
        r = self.render(self.seed_with_pm("basic"))  # 필드 없음: 경고 없음
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        policy = json.loads(self.read_proj(".harness/policy.json"))
        self.assertNotIn("dashboard_on_start", policy["pm"])
        self.assertEqual(self.doctor().returncode, 0, self.doctor().stdout)
        r = self.render(self.seed_with_pm("basic", "update-open"))
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("dashboard_on_start", r.stdout)
        self.assertIn("무시", r.stdout)
        policy = json.loads(self.read_proj(".harness/policy.json"))
        self.assertNotIn("dashboard_on_start", policy["pm"])
        self.assertFalse(os.path.exists(os.path.join(
            self.proj, "scripts", "dashboard_on_start.py")))

    # --- P2-8 req_check 정밀도 ----------------------------------------
    def req_check(self, text):
        path = self.write_proj("spec-seed.yaml", text)
        r = run("req_check.py", path, "--json")
        return r, json.loads(r.stdout)["findings"]

    def test_req_check_precision_cases(self):
        base = ('project: demo\nproblem: "문제"\nusers: ["사용자"]\n'
                'scope_in: ["주문"]\nscope_out: ["배송 추적"]\n'
                'nonfunctional: ["보안 인증, 데이터 백업"]\n'
                'requirements:\n')
        # 오탐 방지: 생성 vs 조회는 다른 요구사항
        _, findings = self.req_check(base +
            '  - {id: REQ-001, title: "주문 생성 API", priority: should,'
            ' acceptance: "201 반환"}\n'
            '  - {id: REQ-002, title: "주문 조회 API", priority: should,'
            ' acceptance: "200 반환"}\n')
        codes = {f["code"] for f in findings}
        self.assertNotIn("similar-title", codes, findings)
        # 동의어 미탐 보완: 생성 vs 등록
        _, findings = self.req_check(base +
            '  - {id: REQ-001, title: "주문 생성 API", priority: should,'
            ' acceptance: "201 반환"}\n'
            '  - {id: REQ-002, title: "주문 등록 API", priority: should,'
            ' acceptance: "201 반환"}\n')
        self.assertIn("similar-title", {f["code"] for f in findings})
        # 부분 겹침은 낮은 심각도(P2)
        _, findings = self.req_check(base +
            '  - {id: REQ-001, title: "사용자 로그인 기능 구현", priority: should,'
            ' acceptance: "200 반환"}\n'
            '  - {id: REQ-002, title: "사용자 로그인 이력 조회", priority: should,'
            ' acceptance: "200 반환"}\n')
        sim = [f for f in findings if f["code"] == "similar-title"]
        self.assertTrue(sim, findings)
        self.assertEqual(sim[0]["severity"], "P2")
        # scope_out 완전 포함은 P1, 부분 겹침은 P2 이하
        _, findings = self.req_check(base +
            '  - {id: REQ-001, title: "배송 추적 조회", priority: should,'
            ' acceptance: "200 반환"}\n')
        scope = [f for f in findings if f["code"] == "scope-out-overlap"]
        self.assertTrue(scope, findings)
        self.assertEqual(scope[0]["severity"], "P1")
        # 숫자 토큰만 있는 수용 기준
        _, findings = self.req_check(base +
            '  - {id: REQ-001, title: "주문 생성", priority: should,'
            ' acceptance: "100"}\n'
            '  - {id: REQ-002, title: "주문 조회", priority: should,'
            ' acceptance: "빠르게 3"}\n')
        codes = {f["code"] for f in findings}
        self.assertIn("acceptance-numeric-only", codes, findings)
        vague = [f for f in findings
                 if f["code"] in ("acceptance-vague",
                                  "acceptance-numeric-only")
                 and f["req_id"] == "REQ-002"]
        self.assertTrue(vague, findings)

    # --- P1-6/P2-9/P2-10 문서·성숙도 ----------------------------------
    def test_docs_maturity_coverage_dashboard_hosts(self):
        readme = Path(os.path.join(ROOT, "README.md")).read_text(encoding="utf-8")
        self.assertIn("1.2.0", readme)
        self.assertIn("파일럿", readme)
        self.assertIn("미실측", readme)
        self.assertIn("trace", readme)
        self.assertNotIn("Claude Code 시작 시 SessionStart", readme)
        # v0.9.7: 자동 최신화/브라우저 열기 없음. 로컬 서버 자동 실행
        # (dashboard_server)과 수동 생성·잔존 안내가 문서에 있다
        self.assertIn("자동 실행", readme)
        self.assertIn("dashboard_server", readme)
        self.assertIn("pm_report.py --html", readme)
        self.assertIn("잔존", readme)
        # 트리거 케이스는 패키지 밖으로 이동 — 패키지 안에 두지 않는다
        self.assertFalse(os.path.exists(os.path.join(
            ROOT, "evals", "trigger-cases.yaml")))
        self.assertFalse(os.path.exists(os.path.join(
            SCRIPTS, "dashboard_on_start_template.py")))


if __name__ == "__main__":
    unittest.main()
