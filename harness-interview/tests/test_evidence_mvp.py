"""증거 레코드 MVP(0.12.35): verify.sh 기록 + req_check 대조."""
import json
import os
import re
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPTS = os.path.join(ROOT, "scripts")
sys.path.insert(0, SCRIPTS)
import _spec_schema as schema  # noqa: E402
import render_harness as rh  # noqa: E402
import ralph_loop  # noqa: E402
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

    def test_spec_meta_excluded_from_fingerprint(self):
        # verify 후 status를 done으로 표시하는 편집이 지문을
        # 바꾸면 안 된다. 코드 파일 편집은 여전히 바꿔야 한다.
        with tempfile.TemporaryDirectory() as tmp:
            make_repo(tmp)
            for name in ("spec-seed.yaml", "tasks.yaml",
                         "traceability.yaml"):
                with open(os.path.join(tmp, name), "w",
                          encoding="utf-8") as fh:
                    fh.write("status: in-progress\n")
            before = schema.tree_fingerprint(tmp)
            for name in ("spec-seed.yaml", "tasks.yaml",
                         "traceability.yaml"):
                with open(os.path.join(tmp, name), "w",
                          encoding="utf-8") as fh:
                    fh.write("status: done\n")
            self.assertEqual(before, schema.tree_fingerprint(tmp))
            with open(os.path.join(tmp, "a.txt"), "a",
                      encoding="utf-8") as fh:
                fh.write("edit\n")
            self.assertNotEqual(before, schema.tree_fingerprint(tmp))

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
        # 레코드는 있으나 지문이 다르면 missing이 아니라 stale
        self.assertEqual(
            schema.done_evidence_state(req, [rec], "sha256:xyz"),
            "stale")
        # bool/float exit_code는 pass로 인정하지 않는다 (False == 0)
        for bad in (False, 0.0):
            rec = {"srs": ["SRS-001"], "result": "pass",
                   "exit_code": bad, "tree_fingerprint": "sha256:abc"}
            self.assertEqual(
                schema.done_evidence_state(req, [rec], "sha256:abc"),
                "missing", bad)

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
            stale = [f for f in findings
                     if f["code"] == "done-evidence-missing"]
            self.assertIn("낡았습니다", stale[0]["message"])


class RenderVerifyEvidenceTest(unittest.TestCase):
    def test_guardrail_states_current_evidence_contract(self):
        # 생성 프로젝트 지침(CLAUDE.md/AGENTS.md/guardrails.md 공통)이
        # 옛 규칙(links.pr나 verify 기록)이 아니라 현 계약을 말해야 한다.
        seed = rh.load_seed(
            os.path.join(ROOT, "examples", "harness-seed.example.yaml"))
        guardrails = "\n".join(rh.build_guardrails(seed))
        self.assertIn("HARNESS_EVIDENCE_SRS=<ID> ./verify.sh", guardrails)
        self.assertIn("links.pr와 links.ci", guardrails)
        self.assertNotIn("links.pr나 verify 기록", guardrails)
        # 배치 경로까지 고정: 렌더 실물 3곳에도 같은 문장이 있어야 한다
        files = rh.plan(seed, [])
        for name in ("CLAUDE.md", "AGENTS.md",
                     ".claude/rules/guardrails.md"):
            self.assertIn("HARNESS_EVIDENCE_SRS=<ID> ./verify.sh",
                          files[name], name)
            self.assertNotIn("links.pr나 verify 기록", files[name], name)

    def test_verify_sh_e2e_fingerprint_matches_req_check(self):
        # 렌더된 verify.sh가 기록한 지문 == _spec_schema 지문 == req_check
        # 판정을 한 흐름으로 고정한다 (지문 구현 두 벌의 드리프트 방지).
        # 셸은 제품과 같은 해석(resolve_verify_shell)으로 고른다 —
        # Windows에서 PATH의 bash가 WSL 런처면 직접 호출이 실패한다.
        shell = ralph_loop.resolve_verify_shell()
        if not shell:
            self.skipTest("verify.sh 실행 셸 없음")
        with tempfile.TemporaryDirectory() as tmp:
            make_repo(tmp)
            # 제외 3파일을 실제로 둬야 verify.sh 임베드 제외 목록이
            # _spec_schema와 어긋날 때 이 e2e가 잡는다
            for name in ("spec-seed.yaml", "tasks.yaml",
                         "traceability.yaml"):
                with open(os.path.join(tmp, name), "w",
                          encoding="utf-8") as fh:
                    fh.write("status: in-progress\n")
            os.makedirs(os.path.join(tmp, "tests"))
            with open(os.path.join(tmp, "tests", "test_x.py"), "w",
                      encoding="utf-8") as fh:
                fh.write("import unittest\n"
                         "class T(unittest.TestCase):\n"
                         "    def test_ok(self): self.assertTrue(True)\n")
            warnings = []
            script = rh.render_verify(
                {"stack": {"test_cmd":
                           "python3 -m unittest discover -s tests"}},
                warnings)
            self.assertEqual(warnings, [])
            verify = os.path.join(tmp, "verify.sh")
            with open(verify, "w", encoding="utf-8") as fh:
                fh.write(script)
            env = dict(os.environ, HARNESS_EVIDENCE_SRS="SRS-001",
                       HARNESS_EVIDENCE_SC="SC-001",
                       HARNESS_EVIDENCE_TESTS="TEST-001")
            run = subprocess.run([shell, "./verify.sh"], cwd=tmp, env=env,
                                 capture_output=True, text=True,
                                 encoding="utf-8")
            self.assertEqual(run.returncode, 0, run.stdout + run.stderr)
            records = schema.load_evidence_records(tmp)
            self.assertEqual(len(records), 1)
            self.assertEqual(records[0]["result"], "pass")
            self.assertEqual(records[0]["tree_fingerprint"],
                             schema.tree_fingerprint(tmp))
            findings = req_check.check(
                seed_done(), "none", project_dir=tmp)
            self.assertNotIn("done-evidence-missing", codes(findings))
            # verify 후 done 표시 편집은 지문을 바꾸지 않아야 한다
            for name in ("spec-seed.yaml", "tasks.yaml",
                         "traceability.yaml"):
                with open(os.path.join(tmp, name), "w",
                          encoding="utf-8") as fh:
                    fh.write("status: done\n")
            self.assertEqual(records[0]["tree_fingerprint"],
                             schema.tree_fingerprint(tmp))
            findings = req_check.check(
                seed_done(), "none", project_dir=tmp)
            self.assertNotIn("done-evidence-missing", codes(findings))
            with open(os.path.join(tmp, "a.txt"), "a",
                      encoding="utf-8") as fh:
                fh.write("edit\n")
            findings = req_check.check(
                seed_done(), "none", project_dir=tmp)
            self.assertIn("done-evidence-missing", codes(findings))
            # 실패한 verify는 fail 레코드를 남기고 증거로 인정되지 않는다
            with open(os.path.join(tmp, "tests", "test_x.py"), "w",
                      encoding="utf-8") as fh:
                fh.write("import unittest\n"
                         "class T(unittest.TestCase):\n"
                         "    def test_ng(self): self.assertTrue(False)\n")
            run = subprocess.run([shell, "./verify.sh"], cwd=tmp, env=env,
                                 capture_output=True, text=True,
                                 encoding="utf-8")
            self.assertNotEqual(run.returncode, 0)
            records = schema.load_evidence_records(tmp)
            self.assertEqual(records[-1]["result"], "fail")
            findings = req_check.check(
                seed_done(), "none", project_dir=tmp)
            self.assertIn("done-evidence-missing", codes(findings))

    def test_k8s_preset_renders_pyversion_and_checker_runs(self):
        # check_k8s_policy.py가 import하는 _pyversion.py가 함께 렌더돼
        # 생성 프로젝트에서 자립 실행되는지 고정한다.
        seed = rh.load_seed(
            os.path.join(ROOT, "examples", "harness-seed.example.yaml"))
        files = rh.plan(seed, [])
        self.assertIn("scripts/check_k8s_policy.py", files)
        self.assertIn("scripts/_pyversion.py", files)
        with tempfile.TemporaryDirectory() as tmp:
            os.makedirs(os.path.join(tmp, "scripts"))
            for name in ("check_k8s_policy.py", "_pyversion.py"):
                with open(os.path.join(tmp, "scripts", name), "w",
                          encoding="utf-8") as fh:
                    fh.write(files["scripts/" + name])
            run = subprocess.run(
                [sys.executable,
                 os.path.join(tmp, "scripts", "check_k8s_policy.py"), tmp],
                capture_output=True, text=True, encoding="utf-8")
            self.assertEqual(run.returncode, 0, run.stdout + run.stderr)
            self.assertIn("정책 검사 통과", run.stdout)

    def test_verify_sh_records_evidence(self):
        warnings = []
        out = rh.render_verify(
            {"stack": {"test_cmd": "python3 -m unittest"}}, warnings)
        self.assertIn("reports/evidence.jsonl", out)
        self.assertIn("HARNESS_EVIDENCE_SRS", out)
        self.assertIn("_record_evidence", out)
        # 제외 목록은 _spec_schema가 단일 원본이고 임베드는 주입값이다:
        # 임베드 줄 전체가 주입값과 같고, 템플릿에 튜플 리터럴 복제가
        # 다시 나타나지 않아야 한다.
        self.assertIn(
            "        if rel in %r or rel.startswith('.harness/'):"
            % (schema.EVIDENCE_EXCLUDED,), out)
        # 인용부호 스타일을 바꿔 복제해도 잡히도록 정규식으로 본다.
        literal = re.compile(r"rel in \(\s*['\"]reports/")
        self.assertRegex("rel in ('reports/evidence.jsonl',)", literal)
        self.assertRegex('rel in ("reports/evidence.jsonl",)', literal)
        with open(os.path.join(SCRIPTS, "render_harness.py"),
                  encoding="utf-8") as fh:
            self.assertNotRegex(fh.read(), literal)


if __name__ == "__main__":
    unittest.main()
