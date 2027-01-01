"""create_pr --record-links(0.12.30, 엣지 보완 0.12.31·0.12.32·0.12.33·0.12.34·0.12.35): links.pr/ci 기록."""
import importlib.util
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPTS = os.path.join(ROOT, "scripts")


def load_template():
    spec = importlib.util.spec_from_file_location(
        "create_pr_template",
        os.path.join(SCRIPTS, "create_pr_template.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


cpt = load_template()
PR = "https://github.com/example-org/example-repo/pull/12"
CI = PR + "/checks"
MR = "https://gitlab.com/group/proj/-/merge_requests/7"

SEED = """project: demo
requirements:
  - id: SRS-001
    title: "주문 생성"
    status: done
    links: {doc: "docs/adr/0001.md"}
  - id: SRS-002
    title: "주문 조회"
    status: todo
    acceptance:
      - id: AC-001
        format: checklist
open_questions: []
"""


class ExtractUrlTest(unittest.TestCase):
    def test_extract_prefers_pull_url(self):
        out = "Creating pull request...\nhttps://example.com/help\n" + PR
        self.assertEqual(cpt.extract_pr_url(out), PR)

    def test_extract_gitlab_mr_and_derive_ci(self):
        mr = "https://gitlab.com/group/proj/-/merge_requests/7"
        self.assertEqual(cpt.extract_pr_url("MR: " + mr), mr)
        self.assertEqual(cpt.derive_ci_url(mr), mr + "/pipelines")
        self.assertEqual(cpt.derive_ci_url(PR), CI)
        self.assertEqual(cpt.derive_ci_url("https://example.com/x"), "")


class RecordLinksTextTest(unittest.TestCase):
    def test_done_targets_only_and_flow_links_preserved(self):
        out, ids = cpt.record_links_text(SEED, [], PR, CI)
        self.assertEqual(ids, ["SRS-001"])
        self.assertIn(
            'links: {doc: "docs/adr/0001.md", pr: "%s", ci: "%s"}'
            % (PR, CI), out)
        self.assertNotIn("SRS-002\n    title: \"주문 조회\"\n"
                         "    status: todo\n    links", out)

    def test_explicit_target_inserts_after_status(self):
        out, ids = cpt.record_links_text(SEED, ["SRS-002"], PR, CI)
        self.assertEqual(ids, ["SRS-002"])
        self.assertIn('status: todo\n    links: {pr: "%s", ci: "%s"}'
                      % (PR, CI), out)

    def test_block_links_replace_and_insert(self):
        seed = SEED.replace(
            '    links: {doc: "docs/adr/0001.md"}',
            '    links:\n      doc: "docs/adr/0001.md"\n'
            '      pr: "https://old.example/pull/1"')
        out, _ = cpt.record_links_text(seed, ["SRS-001"], PR, CI)
        self.assertIn('      pr: "%s"' % PR, out)
        self.assertIn('      ci: "%s"' % CI, out)
        self.assertIn('      doc: "docs/adr/0001.md"', out)
        self.assertNotIn("old.example", out)

    def test_pr_url_alias_updated(self):
        seed = SEED.replace(
            '    links: {doc: "docs/adr/0001.md"}',
            '    pr_url: "https://old.example/pull/1"')
        out, _ = cpt.record_links_text(seed, ["SRS-001"], PR, CI)
        self.assertIn('    pr_url: "%s"' % PR, out)
        self.assertIn('    ci_url: "%s"' % CI, out)

    def test_pr_only_without_ci(self):
        out, _ = cpt.record_links_text(SEED, ["SRS-001"], PR, "")
        self.assertIn('pr: "%s"}' % PR, out)
        self.assertNotIn("ci:", out.split("SRS-002")[0])

    def test_missing_target_rejected_without_partial(self):
        with self.assertRaises(ValueError):
            cpt.record_links_text(SEED, ["SRS-001", "SRS-999"], PR, CI)

    def test_no_done_rejected(self):
        seed = SEED.replace("status: done", "status: todo")
        with self.assertRaises(ValueError):
            cpt.record_links_text(seed, [], PR, CI)

    def test_scalar_links_rejected(self):
        seed = SEED.replace('links: {doc: "docs/adr/0001.md"}',
                            'links: "docs/adr/0001.md"')
        with self.assertRaises(ValueError):
            cpt.record_links_text(seed, ["SRS-001"], PR, CI)

    def test_bad_url_rejected(self):
        with self.assertRaises(ValueError):
            cpt.record_links_text(SEED, ["SRS-001"], "not-a-url", CI)

    def test_flow_quoted_value_key_not_matched(self):
        seed = SEED.replace(
            'links: {doc: "docs/adr/0001.md"}',
            'links: {doc: "docs/pr: note.md", pr: "old"}')
        out, _ = cpt.record_links_text(seed, ["SRS-001"], PR, CI)
        self.assertIn('doc: "docs/pr: note.md"', out)
        self.assertIn('pr: "%s", ci: "%s"}' % (PR, CI), out)
        self.assertNotIn('"old"', out)

    def test_flow_unquoted_value_key_not_matched(self):
        seed = SEED.replace(
            'links: {doc: "docs/adr/0001.md"}',
            'links: {doc: docs/pr:note.md}')
        out, _ = cpt.record_links_text(seed, ["SRS-001"], PR, CI)
        self.assertIn('doc: docs/pr:note.md', out)
        self.assertIn('pr: "%s", ci: "%s"}' % (PR, CI), out)

    def test_sequence_links_rejected(self):
        seed = SEED.replace(
            '    links: {doc: "docs/adr/0001.md"}',
            '    links:\n      - pr: "https://old.example/pull/1"')
        with self.assertRaises(ValueError):
            cpt.record_links_text(seed, ["SRS-001"], PR, CI)

    def test_same_indent_sequence_links_rejected(self):
        # PyYAML safe_dump 기본 출력: 대시가 links 키와 같은 열
        seed = SEED.replace(
            '    links: {doc: "docs/adr/0001.md"}',
            '    links:\n    - pr: "https://old.example/pull/1"')
        with self.assertRaises(ValueError):
            cpt.record_links_text(seed, ["SRS-001"], PR, CI)

    def test_next_line_scalar_links_rejected(self):
        # links: 다음 줄이 스칼라(plain·인용·블록)면 끼워 넣지 않는다
        for child in ('      docs/adr/0001.md',
                      '      "docs/adr/0001.md"',
                      "      'docs/adr/0001.md'",
                      '      "a: b"',
                      "      'note: see below'",
                      '      >\n        docs/adr/0001.md',
                      '      |\n        docs/adr/0001.md'):
            seed = SEED.replace(
                '    links: {doc: "docs/adr/0001.md"}',
                '    links:\n' + child)
            with self.assertRaises(ValueError, msg=child):
                cpt.record_links_text(seed, ["SRS-001"], PR, CI)

    def test_next_line_flow_mapping_links_rejected(self):
        seed = SEED.replace(
            '    links: {doc: "docs/adr/0001.md"}',
            '    links:\n      {doc: "docs/adr/0001.md"}')
        with self.assertRaises(ValueError):
            cpt.record_links_text(seed, ["SRS-001"], PR, CI)

    def test_quoted_key_block_links_ok(self):
        seed = SEED.replace(
            '    links: {doc: "docs/adr/0001.md"}',
            '    links:\n      "doc": "docs/adr/0001.md"')
        out, _ = cpt.record_links_text(seed, ["SRS-001"], PR, CI)
        self.assertIn('      pr: "%s"' % PR, out)
        self.assertIn('      ci: "%s"' % CI, out)
        self.assertIn('      "doc": "docs/adr/0001.md"', out)

    def test_nested_sequence_in_block_links_ok(self):
        seed = SEED.replace(
            '    links: {doc: "docs/adr/0001.md"}',
            '    links:\n      tags:\n      - adr\n'
            '      doc: "docs/adr/0001.md"')
        out, _ = cpt.record_links_text(seed, ["SRS-001"], PR, CI)
        self.assertIn('      pr: "%s"' % PR, out)
        self.assertIn('      ci: "%s"' % CI, out)
        self.assertIn('      - adr', out)

    def test_flow_trailing_comma_not_doubled(self):
        seed = SEED.replace(
            'links: {doc: "docs/adr/0001.md"}',
            'links: {doc: "docs/adr/0001.md",}')
        out, _ = cpt.record_links_text(seed, ["SRS-001"], PR, CI)
        self.assertIn(
            'links: {doc: "docs/adr/0001.md", pr: "%s", ci: "%s"}'
            % (PR, CI), out)
        self.assertNotIn(",,", out)

    def test_flow_comment_brace_not_closing(self):
        for links in ('links: {} # }',
                      'links: {doc: "docs/adr/0001.md"} # }'):
            seed = SEED.replace(
                'links: {doc: "docs/adr/0001.md"}', links)
            out, _ = cpt.record_links_text(seed, ["SRS-001"], PR, CI)
            self.assertIn('pr: "%s", ci: "%s"}  # }' % (PR, CI), out)

    def test_flow_comment_before_close_rejected(self):
        seed = SEED.replace(
            'links: {doc: "docs/adr/0001.md"}',
            'links: {doc: "docs/adr/0001.md" # }')
        with self.assertRaises(ValueError):
            cpt.record_links_text(seed, ["SRS-001"], PR, CI)

    def test_block_links_indent_detected(self):
        seed = SEED.replace(
            '    links: {doc: "docs/adr/0001.md"}',
            '    links:\n        doc: "docs/adr/0001.md"')
        out, _ = cpt.record_links_text(seed, ["SRS-001"], PR, CI)
        self.assertIn('        pr: "%s"' % PR, out)
        self.assertIn('        ci: "%s"' % CI, out)
        self.assertIn('        doc: "docs/adr/0001.md"', out)

    def test_nested_status_not_block_status(self):
        seed = SEED.replace("    status: done\n", "").replace(
            "        format: checklist",
            "        status: done")
        with self.assertRaises(ValueError):
            cpt.record_links_text(seed, [], PR, CI)

    def test_alias_order_pr_before_ci(self):
        seed = SEED.replace(
            '    links: {doc: "docs/adr/0001.md"}',
            '    ci_url: "https://old.example/ci"')
        out, _ = cpt.record_links_text(seed, ["SRS-001"], PR, CI)
        self.assertLess(out.index("pr_url:"), out.index("ci_url:"))

    def test_idempotent(self):
        once, _ = cpt.record_links_text(SEED, [], PR, CI)
        twice, _ = cpt.record_links_text(once, [], PR, CI)
        self.assertEqual(once, twice)


class RecordLinksFileTest(unittest.TestCase):
    def test_file_roundtrip_and_unchanged(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "spec-seed.yaml")
            with open(path, "w", encoding="utf-8") as f:
                f.write(SEED)
            ids, changed = cpt.record_links_file(path, [], PR, CI)
            self.assertEqual((ids, changed), (["SRS-001"], True))
            ids, changed = cpt.record_links_file(path, [], PR, CI)
            self.assertEqual((ids, changed), (["SRS-001"], False))

    def test_crlf_file_preserved(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "spec-seed.yaml")
            with open(path, "wb") as f:
                f.write(SEED.replace("\n", "\r\n").encode("utf-8"))
            cpt.record_links_file(path, [], PR, CI)
            with open(path, "rb") as f:
                data = f.read()
            self.assertEqual(data.count(b"\r\n"), data.count(b"\n"))
            self.assertIn(PR.encode(), data)

    def test_missing_file_rejected(self):
        with self.assertRaises(ValueError):
            cpt.record_links_file("/nonexistent/spec-seed.yaml",
                                  [], PR, CI)


@unittest.skipIf(os.name == "nt", "fake gh PATH 스텁은 POSIX 기준")
class MainStubTest(unittest.TestCase):
    """main() 실행 경로: fake gh + 로컬 bare origin으로 실제 실행."""

    def make_project(self, checks_exit=0, provider="github"):
        tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, tmp, ignore_errors=True)
        origin = os.path.join(tmp, "origin.git")
        work = os.path.join(tmp, "work")
        subprocess.run(["git", "init", "-q", "--bare", origin],
                       check=True)
        subprocess.run(["git", "clone", "-q", origin, work],
                       check=True, capture_output=True)
        def git(*args):
            subprocess.run(["git", "-C", work, *args], check=True,
                           capture_output=True)
        git("config", "user.email", "t@example.com")
        git("config", "user.name", "t")
        git("checkout", "-q", "-b", "feature/x")
        with open(os.path.join(SCRIPTS, "create_pr_template.py"),
                  encoding="utf-8") as f:
            template = f.read()
        body = template.replace(
            "__PLATFORM_PROVIDER__", provider).replace(
            "__PR_AUTOMATION__", "ready").replace(
            "__PR_CONFIG_JSON__",
            json.dumps({"automation": "ready", "base_branch": "main",
                        "branch_prefix": "feature/", "labels": [],
                        "reviewers": [], "merge_method": "squash"}))
        script = os.path.join(work, "create_pr.py")
        with open(script, "w", encoding="utf-8") as f:
            f.write(body)
        seed = os.path.join(work, "spec-seed.yaml")
        with open(seed, "w", encoding="utf-8") as f:
            f.write(SEED)
        git("add", "-A")
        git("commit", "-q", "-m", "init")
        bindir = os.path.join(tmp, "bin")
        os.makedirs(bindir)
        cli = "glab" if provider == "gitlab" else "gh"
        create_cmd = "mr create" if provider == "gitlab" else "pr create"
        check_cmd = "ci status" if provider == "gitlab" else "pr checks"
        url = MR if provider == "gitlab" else PR
        gh = os.path.join(bindir, cli)
        with open(gh, "w", encoding="utf-8") as f:
            f.write("#!/bin/sh\n"
                    "if [ \"$1 $2\" = \"" + create_cmd + "\" ]; then "
                    "echo " + url + "; exit 0; fi\n"
                    "if [ \"$1 $2\" = \"" + check_cmd + "\" ]; then "
                    "exit %d; fi\n"
                    "exit 0\n" % checks_exit)
        os.chmod(gh, 0o755)
        # Windows PATHEXT용 병행 목 (확장자 없는 목 단독 금지 규칙)
        with open(os.path.join(bindir, cli + ".cmd"), "w",
                  encoding="utf-8", newline="") as f:
            f.write("@echo off\r\n"
                    "if \"%1 %2\"==\"" + create_cmd + "\" "
                    "(echo " + url + " & exit /b 0)\r\n"
                    "if \"%1 %2\"==\"" + check_cmd + "\" "
                    "exit /b " + str(checks_exit) + "\r\n"
                    "exit /b 0\r\n")
        env = dict(os.environ)
        env["PATH"] = bindir + os.pathsep + env["PATH"]
        return work, script, seed, env

    def run_main(self, work, script, env, *args):
        return subprocess.run(
            [sys.executable, script, "--allow-dirty", *args],
            capture_output=True, text=True, encoding="utf-8",
            cwd=work, env=env)

    def test_ready_create_records_pr_and_ci(self):
        work, script, seed, env = self.make_project()
        r = self.run_main(work, script, env, "--record-links")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        with open(seed, encoding="utf-8") as f:
            self.assertIn('pr: "%s", ci: "%s"' % (PR, CI), f.read())

    def test_ci_failure_no_record_and_retry_hint(self):
        work, script, seed, env = self.make_project(checks_exit=1)
        r = self.run_main(work, script, env, "--record-links")
        self.assertNotEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("--pr-url " + PR, r.stderr)
        with open(seed, encoding="utf-8") as f:
            self.assertNotIn(PR, f.read())

    def test_pr_url_records_without_create(self):
        work, script, seed, env = self.make_project(checks_exit=1)
        r = self.run_main(work, script, env, "--record-links",
                          "SRS-001", "--pr-url", PR)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        with open(seed, encoding="utf-8") as f:
            self.assertIn('pr: "%s", ci: "%s"' % (PR, CI), f.read())

    def test_ci_failure_retry_hint_includes_spec_seed(self):
        work, script, seed, env = self.make_project(checks_exit=1)
        r = self.run_main(work, script, env, "--record-links",
                          "--spec-seed", "custom-seed.yaml")
        self.assertNotEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("--record-links --pr-url " + PR
                      + " --spec-seed custom-seed.yaml", r.stderr)
        self.assertNotIn("--record-links  --pr-url", r.stderr)

    def test_ci_failure_retry_hint_includes_ci_url(self):
        work, script, seed, env = self.make_project(checks_exit=1)
        custom_ci = "https://ci.example.com/run/9"
        r = self.run_main(work, script, env, "--record-links",
                          "--ci-url", custom_ci)
        self.assertNotEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("--pr-url " + PR + " --ci-url " + custom_ci,
                      r.stderr)

    def test_gitlab_ready_create_records_mr_and_ci(self):
        work, script, seed, env = self.make_project(provider="gitlab")
        r = self.run_main(work, script, env, "--record-links")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        with open(seed, encoding="utf-8") as f:
            self.assertIn('pr: "%s", ci: "%s/pipelines"' % (MR, MR),
                          f.read())

    def test_record_only_options_require_record_links(self):
        work, script, seed, env = self.make_project()
        for args in (("--pr-url", PR), ("--ci-url", CI),
                     ("--record-links", "--pr-url", "not-a-url")):
            r = self.run_main(work, script, env, *args)
            self.assertEqual(r.returncode, 2, (args, r.stdout, r.stderr))


if __name__ == "__main__":
    unittest.main()
