"""GitHub·GitLab 연계 선택.

인터뷰에서 platform.provider(github|gitlab|none)를 고른다. 없으면
구형 seed 호환으로 github다. GitHub는 PR·이슈·Actions, GitLab은
MR·이슈·.gitlab-ci.yml을 같은 단계(draft/ready/auto-merge,
pm full 이슈 동기화, ci_gate)로 생성한다. none이면 PR/MR·이슈
자동화와 CI 게이트를 켤 수 없다.
"""
import argparse
import importlib.util
import os
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPTS = os.path.join(ROOT, "scripts")
sys.path.insert(0, SCRIPTS)


def load(name):
    spec = importlib.util.spec_from_file_location(
        name, os.path.join(SCRIPTS, name + ".py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def load_text(name, text):
    with tempfile.NamedTemporaryFile(
            "w", suffix=".py", delete=False, encoding="utf-8") as fh:
        fh.write(text)
        path = fh.name
    try:
        spec = importlib.util.spec_from_file_location(name, path)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        return mod
    finally:
        os.unlink(path)


def read(rel):
    with open(os.path.join(ROOT, rel), encoding="utf-8") as fh:
        return fh.read()


def seed(provider="gitlab", automation="draft", pm_mode="full",
         ci_gate=True):
    return {
        "version": 1, "targets": ["claude-code"],
        "platform": {"provider": provider},
        "project": {"name": "demo", "type": "existing",
                    "goal": "데모", "risk": "normal"},
        "topology": {"kind": "single", "services": []},
        "stack": {"languages": ["python"], "frameworks": [],
                  "build_cmd": "python3 -m compileall .",
                  "test_cmd": "python3 -m unittest",
                  "lint_cmd": "python3 -m compileall ."},
        "autonomy": {"level": "gated",
                     "bypass_permissions": "forbidden"},
        "permission": {"sandbox": True, "sandbox_auto_allow": False,
                       "deny_paths": [".env"],
                       "deny_commands": ["rm -rf"], "network": "ask"},
        "verification": {"verify_script": True, "ci_gate": ci_gate,
                         "reviewer": True, "tdd": "recommended",
                         "tdd_confirmed": True},
        "implementation": {"mode": "interactive",
                           "mode_confirmed": True,
                           "cross_review": "off",
                           "cross_review_confirmed": True,
                           "orchestration": "sequential",
                           "orchestration_confirmed": True},
        "traceability": {"enabled": True, "ledger": "traceability.yaml",
                         "adr_dir": "docs/adr", "req_id_required": True},
        "team": {"size": 2, "sharing": "project",
                 "managed_settings": False},
        "cost": {"model_policy": "inherit", "max_turns": 50},
        "mcp": {"allowlist": [], "approval": "per-server"},
        "memory": {"enabled": True, "max_lines": 150},
        "pr": {"automation": automation, "base_branch": "main",
               "branch_prefix": "feature/", "labels": ["harness"],
               "reviewers": ["alice"], "merge_method": "squash"},
        "pm": {"mode": pm_mode, "report_path": "docs/pm-report.md",
               "overdue_warn_days": 3, "dashboard_server": "off",
               "nag_on_start": "off"},
        "agents": [], "skills": [],
        "interview": {
            "mode": "easy", "stage": "implementation", "preset": "none",
            "interviewer": "담당자", "approver": "팀장",
            "approval_evidence": {"type": "git-commit",
                                  "ref": "abc1234"},
            "approved_at": "2026-12-15T15:00:00+09:00",
            "ambiguity": 0.1,
            "clarity": {"goal": 0.9, "topology": 0.9, "stack": 0.9,
                        "autonomy": 0.9, "permission": 0.9,
                        "verification": 0.9, "traceability": 0.9,
                        "team": 0.9, "cost": 0.9, "mcp_memory": 0.9},
            "decisions": [
                {"dimension": "permission", "decision": "sandbox on",
                 "rationale": "비밀값 차단이 게이트 차원이라 기본 차단 필요",
                 "rejected": []},
                {"dimension": "verification", "decision": "verify+CI",
                 "rationale": "완료 판정을 실행 가능한 검사로 고정한다",
                 "rejected": []}],
            "risk_acceptance": [], "assumptions": [],
            "open_questions": []}}


class GateTest(unittest.TestCase):
    def setUp(self):
        self.gate = load("_gate")

    def test_normalize_default_github_and_choices(self):
        self.assertEqual(self.gate.normalize_platform({})["provider"],
                         "github")
        self.assertEqual(
            self.gate.normalize_platform(
                {"platform": {"provider": "GitLab"}})["provider"],
            "gitlab")
        self.assertEqual(
            self.gate.normalize_platform(
                {"platform": "none"})["provider"], "none")

    def test_invalid_and_none_conflicts_rejected(self):
        for bad in (seed(provider="bitbucket"),
                    seed(provider="none"),
                    seed(provider="none", automation="none",
                         pm_mode="basic"),
                    seed(provider="none", automation="none",
                         pm_mode="full", ci_gate=False)):
            errors, _warnings = self.gate.validate_seed_structure(bad)
            self.assertTrue(
                any("platform" in e for e in errors), errors)

    def test_gitlab_and_github_seeds_validate(self):
        for provider in ("github", "gitlab"):
            errors, _warnings = self.gate.validate_seed_structure(
                seed(provider=provider))
            self.assertEqual(errors, [], provider)


class RenderTest(unittest.TestCase):
    def setUp(self):
        self.render = load("render_harness")

    def test_gitlab_ci_mr_issue_files(self):
        files = self.render.plan(seed("gitlab"), [])
        self.assertIn(".gitlab-ci.yml", files)
        self.assertNotIn(".github/workflows/harness-verify.yml", files)
        ci = files[".gitlab-ci.yml"]
        self.assertIn("merge_request_event", ci)
        self.assertIn("harness-verify", ci)
        self.assertIn("./verify.sh", ci)
        self.assertIn('PLATFORM_PROVIDER = "gitlab"',
                      files["scripts/create_pr.py"])
        self.assertIn('"provider": "gitlab"',
                      files["scripts/sync_issues.py"])
        self.assertIn("GitLab", files["CLAUDE.md"])
        self.assertIn("MR", files["CLAUDE.md"])
        self.assertNotIn("GitLab 미지원", files["CLAUDE.md"])
        policy = self.render.build_policy(seed("gitlab"), "sha")
        self.assertEqual(policy["platform"]["provider"], "gitlab")

    def test_github_ci_pr_issue_files_unchanged(self):
        files = self.render.plan(seed("github"), [])
        self.assertIn(".github/workflows/harness-verify.yml", files)
        self.assertNotIn(".gitlab-ci.yml", files)
        self.assertIn('PLATFORM_PROVIDER = "github"',
                      files["scripts/create_pr.py"])
        self.assertIn('"provider": "github"',
                      files["scripts/sync_issues.py"])


class TemplateCommandTest(unittest.TestCase):
    def setUp(self):
        self.render = load("render_harness")

    def _create_mod(self, provider, automation):
        text = self.render.render_create_pr(
            seed(provider, automation=automation))
        return load_text(f"create_{provider}_{automation}", text)

    def test_gitlab_mr_commands_by_level(self):
        args = argparse.Namespace(
            base=None, create_branch=None, title="제목", body=None,
            verify_result="통과", cross_review=None, dry_run=True)
        draft = self._create_mod("gitlab", "draft")
        cmds = draft.build_commands(args, "feature/x", "제목", ["alice"])
        flat = [" ".join(c) for c in cmds]
        self.assertTrue(any(c.startswith("glab auth status")
                            for c in flat))
        self.assertTrue(any("glab mr create" in c and "--draft" in c
                            and "--target-branch main" in c
                            and "--source-branch feature/x" in c
                            for c in flat))
        self.assertFalse(any("gh " in c or "--reviewer" in c
                             for c in flat))
        ready = self._create_mod("gitlab", "ready")
        flat = [" ".join(c) for c in ready.build_commands(
            args, "feature/x", "제목", ["alice"])]
        self.assertTrue(any("--label harness" in c
                            and "--reviewer alice" in c for c in flat))
        self.assertTrue(any(c.startswith("glab ci status")
                            for c in flat))
        auto = self._create_mod("gitlab", "auto-merge")
        flat = [" ".join(c) for c in auto.build_commands(
            args, "feature/x", "제목", ["alice"])]
        self.assertTrue(any("glab mr merge" in c
                            and "--auto-merge" in c
                            and "--squash" in c for c in flat))

    def test_github_pr_commands_kept(self):
        args = argparse.Namespace(
            base=None, create_branch=None, title="제목", body=None,
            verify_result="통과", cross_review=None, dry_run=True)
        mod = self._create_mod("github", "ready")
        flat = [" ".join(c) for c in mod.build_commands(
            args, "feature/x", "제목", ["alice"])]
        self.assertTrue(any("gh pr create" in c for c in flat))
        self.assertTrue(any("gh pr checks" in c for c in flat))

    def test_gitlab_issue_command_and_number_parse(self):
        gate = load("_gate")
        text = gate.render_pm_script(
            "sync_issues_template.py",
            dict(gate.normalize_pm(seed("gitlab")),
                 provider="gitlab"))
        mod = load_text("sync_gitlab", text)
        req = {"id": "REQ-001", "title": "주문 생성", "owner": "alice",
               "milestone": "M1", "priority": "must", "status": "todo",
               "success_goal": "중복 없는 주문 생성",
               "success_criteria": [
                   {"id": "SC-001", "text": "중복 주문 0건",
                    "verification": ["TEST-001"],
                    "origin": "proposed"}],
               "acceptance": "201 반환"}
        cmd = mod.build_command(req, "group/project", ["harness"])
        self.assertEqual(cmd[:3], ["glab", "issue", "create"])
        joined = " ".join(cmd)
        for token in ("-R group/project", "--label REQ-001",
                      "--label milestone:M1", "--milestone M1",
                      "--assignee alice", "성공 목표", "SC-001", "[제안]"):
            self.assertIn(token, joined)
        self.assertEqual(mod.parse_issue_number(
            "https://gitlab.example.com/g/p/-/issues/12"), 12)
        self.assertEqual(mod.parse_issue_number("#34"), 34)


class DocsTest(unittest.TestCase):
    def test_interview_choice_documented(self):
        for rel in ("SKILL.md", "references/interview-dimensions.md",
                    "references/harness-seed-schema.md",
                    "references/generation-rules.md", "README.md",
                    "examples/harness-seed.example.yaml",
                    "scripts/init_seed.py"):
            text = read(rel)
            self.assertIn("platform", text, rel)
            self.assertIn("gitlab", text.lower(), rel)
        self.assertNotIn("GitLab은 지원하지 않는다", read("SKILL.md"))
        self.assertNotIn("GitLab 미지원", read("README.md"))


if __name__ == "__main__":
    unittest.main()


class AuditTest(unittest.TestCase):
    """점검: 기존 CI 파일 .new 제안, 토큰 미저장."""

    @classmethod
    def setUpClass(cls):
        cls.render = load("render_harness")

    def test_existing_user_ci_file_proposed_as_new(self):
        for provider, rel in (
                ("gitlab", ".gitlab-ci.yml"),
                ("github", ".github/workflows/harness-verify.yml")):
            with tempfile.TemporaryDirectory() as tmp:
                dest = os.path.join(tmp, rel)
                os.makedirs(os.path.dirname(dest), exist_ok=True)
                with open(dest, "w", encoding="utf-8") as fh:
                    fh.write("# 사용자 CI\n")
                files = self.render.plan(seed(provider), [])
                pending, _applied = self.render.apply_files(
                    {rel: files[rel]}, tmp, False, False, {},
                    self.render.Backups(tmp))
                self.assertIn(rel, pending)
                with open(dest, encoding="utf-8") as fh:
                    self.assertEqual(fh.read(), "# 사용자 CI\n")
                self.assertTrue(os.path.exists(dest + ".new"))

    def test_generated_files_store_no_token(self):
        for provider in ("github", "gitlab"):
            files = self.render.plan(seed(provider), [])
            joined = "\n".join(files.values())
            for marker in ("GITHUB_TOKEN", "GITLAB_TOKEN", "ghp_",
                           "glpat-", "Authorization: Bearer"):
                self.assertNotIn(marker, joined, provider)
            self.assertIn("auth login", joined)
            self.assertIn("토큰", joined)
