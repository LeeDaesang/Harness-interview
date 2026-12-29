"""증거 레코드 MVP(0.12.22): verify.sh 기록 + req_check 대조."""
import json
import os
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPTS = os.path.join(ROOT, "scripts")
sys.path.insert(0, SCRIPTS)
import _spec_schema as schema  # noqa: E402
import render_harness as rh  # noqa: E402
import req_check  # noqa: E402


def git(cwd, *args):
    subprocess.run(["git", "-C", cwd, *args], check=True,
                   capture_output=True, text=True, encoding="utf-8")


def make_repo(tmp):
    git(tmp, "init", "-q")
    git(tmp, "config", "user.email", "t@example.com")
    git(tmp, "config", "user.name", "t")
    with open(os.path.join(tmp, "a.txt"), "w", encoding="utf-8") as fh:
        fh.write("hello\n")
    git(tmp, "add", ".")
    git(tmp, "commit", "-qm", "init")
    return tmp


def seed_done():
    return {
        "problem": "p", "users": "u", "scope_in": ["s"],
        "requirements": [{
            "id": "SRS-001", "title": "주문 조회", "kind": "development",
            "status": "done", "priority": "must",
            "scope_out": ["제외"], "exceptions": ["없으면 404"],
            "success_goal": "조회 성공",
            "success_criteria": [{
                "id": "SC-001", "text": "200 반환 100%",
                "verification": ["TEST-001"], "origin": "original"}],
            "acceptance": [{"id": "AC-001", "format": "checklist",
                            "checklist": ["200 반환"],
                            "verification": ["TEST-001"]}],
            "tests": [{"id": "TEST-001", "path": "a.txt"}],
        }],
        "open_questions": [],
    }


def codes(findings):
    return {f["code"] for f in findings}


class FingerprintTest(unittest.TestCase):
    def test_stable_across_commit_and_changes_on_edit(self):
        with tempfile.TemporaryDirectory() as tmp:
            make_repo(tmp)
            with open(os.path.join(tmp, "b.txt"), "w",
                      encoding="utf-8") as fh:
                fh.write("new\n")
            before = schema.tree_fingerprint(tmp)
            git(tmp, "add", ".")
            git(tmp, "commit", "-qm", "add b")
            self.assertEqual(before, schema.tree_fingerprint(tmp))
            with open(os.path.join(tmp, "b.txt"), "a",
                      encoding="utf-8") as fh:
                fh.write("edit\n")
            self.assertNotEqual(before, schema.tree_fingerprint(tmp))

    def test_evidence_file_excluded(self):
        with tempfile.TemporaryDirectory() as tmp:
            make_repo(tmp)
            before = schema.tree_fingerprint(tmp)
            os.makedirs(os.path.join(tmp, "reports"))
            with open(os.path.join(tmp, "reports", "evidence.jsonl"),
                      "w", encoding="utf-8") as fh:
                fh.write("{}\n")
            self.assertEqual(before, schema.tree_fingerprint(tmp))

    def test_non_git_returns_none(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.assertIsNone(schema.tree_fingerprint(tmp))


class DoneEvidenceStateTest(unittest.TestCase):
    def test_pass_record_fingerprint_match_ok(self):
        req = seed_done()["requirements"][0]
        rec = {"srs": ["SRS-001"], "result": "pass", "exit_code": 0,
               "tree_fingerprint": "sha256:abc"}
        self.assertEqual(
            schema.done_evidence_state(req, [rec], "sha256:abc"), "ok")
        self.assertEqual(
            schema.done_evidence_state(req, [rec], "sha256:xyz"),
            "missing")

    def test_pr_without_ci_and_verify_string_unstructured(self):
        base = seed_done()["requirements"][0]
        for over in ({"links": {"pr": "https://example.com/pull/1"}},
                     {"verify": "verify.sh 통과"}):
            req = dict(base, **over)
            self.assertEqual(
                schema.done_evidence_state(req, [], None),
                "unstructured", over)
        req = dict(base, links={"pr": "https://example.com/pull/1",
                                "ci": "https://example.com/ci/1"})
        self.assertEqual(
            schema.done_evidence_state(req, [], None), "ok")


class ReqCheckEvidenceTest(unittest.TestCase):
    def test_done_with_evidence_record_clean(self):
        with tempfile.TemporaryDirectory() as tmp:
            make_repo(tmp)
            os.makedirs(os.path.join(tmp, "reports"))
            rec = {"srs": ["SRS-001"], "sc": ["SC-001"],
                   "tests": ["TEST-001"], "command": "./verify.sh",
                   "exit_code": 0, "result": "pass",
                   "tree_fingerprint": schema.tree_fingerprint(tmp)}
            with open(os.path.join(tmp, "reports", "evidence.jsonl"),
                      "w", encoding="utf-8") as fh:
                fh.write(json.dumps(rec) + "\n")
            findings = req_check.check(
                seed_done(), "none", project_dir=tmp)
            self.assertNotIn("done-evidence-missing", codes(findings))

    def test_done_stale_evidence_p2(self):
        with tempfile.TemporaryDirectory() as tmp:
            make_repo(tmp)
            os.makedirs(os.path.join(tmp, "reports"))
            rec = {"srs": ["SRS-001"], "exit_code": 0, "result": "pass",
                   "tree_fingerprint": "sha256:stale"}
            with open(os.path.join(tmp, "reports", "evidence.jsonl"),
                      "w", encoding="utf-8") as fh:
                fh.write(json.dumps(rec) + "\n")
            findings = req_check.check(
                seed_done(), "none", project_dir=tmp)
            self.assertIn("done-evidence-missing", codes(findings))


class RenderVerifyEvidenceTest(unittest.TestCase):
    def test_verify_sh_records_evidence(self):
        warnings = []
        out = rh.render_verify(
            {"stack": {"test_cmd": "python3 -m unittest"}}, warnings)
        self.assertIn("reports/evidence.jsonl", out)
        self.assertIn("HARNESS_EVIDENCE_SRS", out)
        self.assertIn("_record_evidence", out)


if __name__ == "__main__":
    unittest.main()
