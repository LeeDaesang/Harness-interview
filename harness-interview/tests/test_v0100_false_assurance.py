"""v0.10.0 안에서 다관점 검토 우선 추가 4묶음.

1. 거짓 안심 제거: TEST/code_paths 실재(P2), done 증거 없음(P2+품질 탭),
   verify 신선도(.harness/last-verify.json 기록+품질 탭 표시)
2. risk 차등 게이트: 고위험이면 approval_evidence 필수, 감리 기록 강제,
   interviewer=approver 경고
3. 변경 diff 확장: acceptance/policy_rules/exceptions 변경 요약 표시
4. 컨텍스트 린트: doctor가 지침 파일 줄 수 상한·깨진 내부 링크 경고
"""
import datetime
import importlib.util
import json
import os
import subprocess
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


def read(rel):
    with open(os.path.join(ROOT, rel), encoding="utf-8") as fh:
        return fh.read()


def write(path, text):
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(text)


def dev_req(**over):
    req = {
        "id": "REQ-001", "title": "주문 조회 API", "priority": "must",
        "requirement_kind": "development", "status": "in-progress",
        "scope_out": ["배송 추적 조회 제외"],
        "exceptions": [{"id": "EXC-001", "text": "없는 주문은 404"}],
        "acceptance": [{"id": "AC-001", "format": "checklist",
                        "checklist": ["본인 주문 조회 시 200 반환"],
                        "verifies": ["EXC-001"],
                        "verification": ["TEST-001"]}],
        "tests": [{"id": "TEST-001", "path": "tests/test_order.py"}],
        "code_paths": ["src/order.py"],
    }
    req.update(over)
    return req


def seed(reqs=None, **over):
    base = {"problem": "주문 문의가 많다", "users": ["고객"],
            "scope_in": ["주문 조회"], "scope_out": ["배송 추적"],
            "nonfunctional": ["REQ-001: 응답 p95 300ms 이하"],
            "requirements": reqs if reqs is not None else [dev_req()]}
    base.update(over)
    return base


def codes(findings, severity=None):
    return {f["code"] for f in findings
            if severity is None or f["severity"] == severity}


class PathExistenceTest(unittest.TestCase):
    def setUp(self):
        self.req_check = load("req_check")
        self.tmp = tempfile.TemporaryDirectory()
        self.proj = self.tmp.name

    def tearDown(self):
        self.tmp.cleanup()

    def test_missing_test_and_code_path_p2_with_project_dir(self):
        findings = self.req_check.check(
            seed(), "none", project_dir=self.proj)
        self.assertIn("test-path-missing", codes(findings, "P2"))
        self.assertIn("code-path-missing", codes(findings, "P2"))

    def test_existing_paths_clean(self):
        write(os.path.join(self.proj, "tests/test_order.py"), "x=1\n")
        write(os.path.join(self.proj, "src/order.py"), "x=1\n")
        findings = self.req_check.check(
            seed(), "none", project_dir=self.proj)
        self.assertNotIn("test-path-missing", codes(findings))
        self.assertNotIn("code-path-missing", codes(findings))

    def test_no_project_dir_no_existence_check(self):
        findings = self.req_check.check(seed(), "none")
        self.assertNotIn("test-path-missing", codes(findings))
        self.assertNotIn("code-path-missing", codes(findings))

    def test_code_path_directory_prefix_exists(self):
        write(os.path.join(self.proj, "tests/test_order.py"), "x=1\n")
        os.makedirs(os.path.join(self.proj, "src/order"))
        findings = self.req_check.check(
            seed([dev_req(code_paths=["src/order/"])]), "none",
            project_dir=self.proj)
        self.assertNotIn("code-path-missing", codes(findings))

    def test_cli_project_dir_option(self):
        spec = os.path.join(self.proj, "spec-seed.yaml")
        write(spec, (
            'project: t\nproblem: "문제"\nusers: ["고객"]\n'
            'scope_in: ["조회"]\nscope_out: ["배송"]\n'
            'nonfunctional: ["응답 p95 300ms 이하"]\n'
            'requirements:\n  - id: REQ-001\n    title: "주문 조회"\n'
            '    priority: must\n    status: in-progress\n'
            '    scope_out: ["배송 제외"]\n'
            '    exceptions: [{id: EXC-001, text: "없으면 404"}]\n'
            '    acceptance: [{id: AC-001, format: checklist, '
            'checklist: ["200 반환"], verifies: [EXC-001], '
            'verification: [TEST-001]}]\n'
            '    tests: [{id: TEST-001, path: "tests/nope.py"}]\n'
            '    code_paths: ["src/nope.py"]\n'))
        r = subprocess.run(
            [sys.executable, os.path.join(SCRIPTS, "req_check.py"), spec,
             "--project-dir", self.proj, "--json"],
            capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        found = {f["code"] for f in json.loads(r.stdout)["findings"]}
        self.assertIn("test-path-missing", found)
        self.assertIn("code-path-missing", found)


class DoneEvidenceTest(unittest.TestCase):
    def setUp(self):
        self.req_check = load("req_check")

    def test_done_without_evidence_p2(self):
        findings = self.req_check.check(
            seed([dev_req(status="done")]), "none")
        self.assertIn("done-evidence-missing", codes(findings, "P2"))

    def test_done_with_pr_or_verify_clean(self):
        for over in ({"links": {"pr": "https://example.com/pull/1"}},
                     {"pr_url": "https://example.com/pull/1"},
                     {"verify": "verify.sh 통과 2026-12-19"}):
            findings = self.req_check.check(
                seed([dev_req(status="done", **over)]), "none")
            self.assertNotIn("done-evidence-missing", codes(findings), over)

    def test_not_done_no_evidence_finding(self):
        findings = self.req_check.check(seed(), "none")
        self.assertNotIn("done-evidence-missing", codes(findings))

    def test_quality_tab_marks_done_without_evidence(self):
        pm = load("pm_report_template")
        items = pm.merge_items(
            [dict(dev_req(), status="done"),
             dict(dev_req(id="REQ-002", title="주문 생성"), status="done",
                  links={"pr": "https://example.com/pull/2"})], [])
        report = pm.build_report(items, datetime.date(2026, 12, 19), 3, [],
                                 [])
        quality = {q["id"]: q for q in report["quality"]["items"]}
        self.assertTrue(quality["REQ-001"]["done_evidence_missing"])
        self.assertFalse(quality["REQ-002"]["done_evidence_missing"])
        self.assertEqual(report["quality"]["done_evidence_missing"], 1)
        report.update({"project": "t", "generated_at": "2026-12-19",
                       "items": [pm.brief(i) for i in items],
                       "today": "2026-12-19", "pm_mode": "basic",
                       "overdue_warn_days": 3, "sources": [],
                       "warnings": [], "changes": None})
        html = pm.render_html(report)
        self.assertIn("증거 없음", html)


class LastVerifyTest(unittest.TestCase):
    def test_verify_sh_records_last_verify_pass_and_fail(self):
        render = load("render_harness")
        with tempfile.TemporaryDirectory() as tmp:
            for cmd, want_rc, want_result in (
                    ('python3 -c "import json; assert json.loads(\'1\') == 1"', 0, "pass"),
                    ('python3 -c "raise SystemExit(1)"', 1, "fail")):
                body = render.render_verify(
                    {"stack": {"test_cmd": cmd}}, [])
                path = os.path.join(tmp, "verify.sh")
                write(path, body)
                r = subprocess.run(["bash", path], capture_output=True,
                                   text=True, encoding="utf-8", cwd=tmp)
                self.assertEqual(r.returncode, want_rc, r.stdout + r.stderr)
                record = json.loads(read_path(
                    os.path.join(tmp, ".harness/last-verify.json")))
                self.assertEqual(record["result"], want_result)
                self.assertEqual(record["exit_code"], want_rc)
                self.assertIn("finished_at", record)
                self.assertIn("commit", record)

    def test_quality_tab_freshness_states(self):
        pm = load("pm_report_template")
        today = datetime.date(2026, 12, 19)
        with tempfile.TemporaryDirectory() as tmp:
            missing = pm.load_last_verify(tmp, today)
            self.assertFalse(missing["available"])
            write(os.path.join(tmp, ".harness/last-verify.json"),
                  json.dumps({"finished_at": "2026-12-01T09:00:00Z",
                              "commit": "abc1234", "result": "pass",
                              "exit_code": 0}))
            stale = pm.load_last_verify(tmp, today)
            self.assertTrue(stale["available"])
            self.assertTrue(stale["stale"])
            write(os.path.join(tmp, ".harness/last-verify.json"),
                  json.dumps({"finished_at": "2026-12-19T09:00:00Z",
                              "commit": "abc1234", "result": "pass",
                              "exit_code": 0}))
            fresh = pm.load_last_verify(tmp, today)
            self.assertFalse(fresh["stale"])
        items = pm.merge_items([dev_req()], [])
        report = pm.build_report(items, today, 3, [], [],
                                 last_verify=missing)
        report.update({"project": "t", "generated_at": "2026-12-19",
                       "items": [pm.brief(i) for i in items],
                       "today": "2026-12-19", "pm_mode": "basic",
                       "overdue_warn_days": 3, "sources": [],
                       "warnings": [], "changes": None})
        self.assertIn("기록 없음", pm.render_html(report))
        report["quality"]["last_verify"] = stale
        html = pm.render_html(report)
        self.assertIn("오래됨", html)
        self.assertIn("2026-12-01", html)


def read_path(path):
    with open(path, encoding="utf-8") as fh:
        return fh.read()


class RiskGateTest(unittest.TestCase):
    def harness_seed(self, risk="regulated", evidence=None,
                     interviewer="담당자", approver="팀장"):
        guard = load("_yaml_guard")
        data = guard.load_yaml_file(os.path.join(
            ROOT, "examples/harness-seed.example.yaml"))
        data["project"]["risk"] = risk
        data["interview"]["interviewer"] = interviewer
        data["interview"]["approver"] = approver
        if evidence is None:
            data["interview"].pop("approval_evidence", None)
        else:
            data["interview"]["approval_evidence"] = evidence
        return data

    def test_high_risk_evidence_required_not_warn(self):
        gate = load("_gate")
        for risk in ("high", "regulated", "sensitive-data"):
            errors, warnings = gate.validate_seed_structure(
                self.harness_seed(risk=risk))
            self.assertTrue(
                any("approval_evidence" in e for e in errors),
                (risk, errors, warnings))

    def test_normal_risk_evidence_still_warn_only(self):
        gate = load("_gate")
        errors, warnings = gate.validate_seed_structure(
            self.harness_seed(risk="normal"))
        self.assertFalse(any("approval_evidence" in e for e in errors))
        self.assertTrue(any("approval_evidence" in w for w in warnings))

    def test_high_risk_same_interviewer_approver_warns(self):
        gate = load("_gate")
        evidence = {"type": "pr", "ref": "https://example.com/pull/1"}
        _, warnings = gate.validate_seed_structure(self.harness_seed(
            evidence=evidence, interviewer="김담당", approver="김담당"))
        self.assertTrue(any("직무 분리" in w for w in warnings), warnings)
        _, warnings = gate.validate_seed_structure(self.harness_seed(
            risk="normal", evidence=evidence,
            interviewer="김담당", approver="김담당"))
        self.assertFalse(any("직무 분리" in w for w in warnings), warnings)

    def test_high_risk_forces_audit_perspective_record(self):
        req_check = load("req_check")
        findings = req_check.check(
            seed(), "none",
            harness_seed={"project": {"risk": "regulated"}})
        audit = [f for f in findings
                 if f["code"] == "perspective-review-missing"
                 and "감리" in f["message"]]
        self.assertTrue(audit, findings)
        self.assertEqual(audit[0]["severity"], "P1")
        findings = req_check.check(
            seed(perspective_reviews=[{
                "perspective": "audit", "status": "reviewed",
                "requirements": ["REQ-001"]}]),
            "none", harness_seed={"project": {"risk": "sensitive-data"}})
        self.assertFalse([f for f in findings
                          if f["code"] == "perspective-review-missing"
                          and "감리" in f["message"]], findings)
        findings = req_check.check(
            seed(), "none", harness_seed={"project": {"risk": "normal"}})
        self.assertFalse([f for f in findings
                          if f["code"] == "perspective-review-missing"
                          and "감리" in f["message"]], findings)


class DiffExpansionTest(unittest.TestCase):
    def test_content_fields_change_summary_not_full_text(self):
        pm = load("pm_report_template")
        old = [dict(dev_req(), policy_rules=[{"id": "POL-001",
                                              "text": "본인만 조회"}])]
        new = [dict(dev_req(
            acceptance=[{"id": "AC-001", "format": "checklist",
                         "checklist": ["타인 조회 시 404 반환"],
                         "verifies": ["EXC-001"],
                         "verification": ["TEST-001"]}],
            exceptions=[{"id": "EXC-001", "text": "없는 주문은 410"}]),
            policy_rules=[{"id": "POL-001", "text": "운영자도 조회"}])]
        diff = pm.diff_requirements(old, new)
        fields = diff["changed"][0]["fields"]
        for field in ("acceptance", "policy_rules", "exceptions"):
            self.assertIn(field, fields)
            self.assertIn("해시", str(fields[field]["to"]))
        blob = json.dumps(diff, ensure_ascii=False)
        self.assertNotIn("타인 조회 시 404 반환", blob)
        self.assertNotIn("운영자도 조회", blob)

    def test_old_snapshot_missing_content_field_not_false_change(self):
        pm = load("pm_report_template")
        old_req = dev_req()
        old_req.pop("policy_rules", None)
        old_req.pop("exceptions", None)
        new_req = dict(dev_req(),
                       policy_rules=[{"id": "POL-001", "text": "본인만"}])
        diff = pm.diff_requirements([old_req], [new_req])
        self.assertEqual(diff["changed"], [])

    def test_unchanged_content_no_change(self):
        pm = load("pm_report_template")
        req = dict(dev_req(),
                   policy_rules=[{"id": "POL-001", "text": "본인만 조회"}])
        self.assertEqual(
            pm.diff_requirements([req], [dict(req)])["changed"], [])


class ContextLintTest(unittest.TestCase):
    def test_line_budget_and_broken_link_warn(self):
        doctor = load("doctor")
        with tempfile.TemporaryDirectory() as tmp:
            write(os.path.join(tmp, "CLAUDE.md"),
                  "# 지침\n" + "규칙 줄\n" * 400
                  + "[없는 문서](docs/nope.md)\n"
                  + "[외부](https://example.com/x.md)\n"
                  + "[앵커](#절)\n")
            write(os.path.join(tmp, "AGENTS.md"),
                  "# 지침\n[있는 문서](docs/ok.md)\n")
            write(os.path.join(tmp, "docs/ok.md"), "ok\n")
            problems = doctor.context_lint_problems(tmp)
            self.assertTrue(any("CLAUDE.md" in p and "줄" in p
                                for p in problems), problems)
            self.assertTrue(any("docs/nope.md" in p for p in problems),
                            problems)
            self.assertFalse(any("AGENTS.md" in p for p in problems),
                             problems)

    def test_generated_instruction_files_pass_lint(self):
        doctor = load("doctor")
        render = load("render_harness")
        guard = load("_yaml_guard")
        harness = guard.load_yaml_file(os.path.join(
            ROOT, "examples/harness-seed.example.yaml"))
        plan = render.plan(harness, [])
        with tempfile.TemporaryDirectory() as tmp:
            for rel, content in plan.items():
                if rel in ("CLAUDE.md", "AGENTS.md") or \
                        rel.startswith(".claude/rules/"):
                    write(os.path.join(tmp, rel), content)
            self.assertEqual(doctor.context_lint_problems(tmp), [])


class RenderIntegrationTest(unittest.TestCase):
    SPEC = (
        'project: t\nproblem: "문제가 있다"\nusers: ["고객"]\n'
        'scope_in: ["조회"]\nscope_out: ["배송"]\n'
        'success_metrics: ["문의율 10% 이하"]\n'
        'nonfunctional: ["응답 p95 300ms 이하"]\n'
        'requirements:\n  - id: REQ-001\n    title: "주문 조회"\n'
        '    priority: must\n    status: done\n'
        '    scope_out: ["배송 제외"]\n'
        '    exceptions: [{id: EXC-001, text: "없으면 404"}]\n'
        '    acceptance: [{id: AC-001, format: checklist, '
        'checklist: ["200 반환"], verifies: [EXC-001], '
        'verification: [TEST-001]}]\n'
        '    tests: [{id: TEST-001, path: "tests/nope.py"}]\n'
        '    code_paths: ["src/nope.py"]\n'
        'open_questions: []\ninterview:\n  ambiguity: 0.1\n  clarity:\n'
        + "".join(f'    {d}: 0.95\n' for d in (
            "problem", "users", "scope", "functional", "nonfunctional",
            "architecture", "infrastructure", "acceptance")))

    def render(self, tmp, harness_text=None):
        spec = os.path.join(tmp, "spec-seed.yaml")
        write(spec, self.SPEC)
        if harness_text:
            write(os.path.join(tmp, "harness-seed.yaml"), harness_text)
        return subprocess.run(
            [sys.executable, os.path.join(SCRIPTS, "render_specs.py"), spec,
             "--project-dir", tmp],
            capture_output=True, text=True, encoding="utf-8")

    def test_render_warns_missing_paths_but_not_blocked(self):
        with tempfile.TemporaryDirectory() as tmp:
            r = self.render(tmp)
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            self.assertIn("test-path-missing", r.stdout + r.stderr)
            self.assertIn("done-evidence-missing", r.stdout + r.stderr)

    def test_render_high_risk_without_audit_record_blocked(self):
        with tempfile.TemporaryDirectory() as tmp:
            r = self.render(
                tmp, "project:\n  name: t\n  risk: regulated\n"
                     "pm:\n  mode: none\n")
            self.assertNotEqual(r.returncode, 0, r.stdout + r.stderr)
            self.assertIn("감리", r.stdout + r.stderr)


class DocsSyncTest(unittest.TestCase):
    def test_docs_mention_new_gates(self):
        blob = "\n".join(read(rel) for rel in (
            "README.md", "SKILL.md", "CHANGELOG.md",
            "references/generation-rules.md",
            "references/perspective-expansion.md",
            "references/requirement-grill.md"))
        for needle in ("last-verify.json", "--project-dir", "증거 없음",
                       "직무 분리", "컨텍스트 린트"):
            self.assertIn(needle, blob)


if __name__ == "__main__":
    unittest.main()
