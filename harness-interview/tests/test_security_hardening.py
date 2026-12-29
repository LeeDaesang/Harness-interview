#!/usr/bin/env python3
"""v1.5.0 보안 보완 테스트 (TDD: red 먼저 확인).

YAML 입력 상한/앵커 폭주, _yaml_lite·audit_spec 경계,
approval_evidence 게이트, SessionStart 동의 기록, MCP registry,
보호 훅 우회 패턴, 문서 동기화를 고정한다.
"""
import importlib.util
import json
import os
os.environ.setdefault("PYTHONIOENCODING", "utf-8")  # Windows 한국어 로케일(cp949) 자식 출력 고정
import re
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPTS = os.path.join(ROOT, "scripts")
sys.path.insert(0, SCRIPTS)
EXAMPLE_SEED = os.path.join(ROOT, "examples", "harness-seed.example.yaml")
SPEC_SEED = os.path.join(ROOT, "examples", "spec-seed.example.yaml")

import _yaml_lite  # noqa: E402
import audit_spec  # noqa: E402


def run(script, *args, cwd=None, timeout=60, env=None):
    return subprocess.run(
        [sys.executable, os.path.join(SCRIPTS, script), *args],
        capture_output=True, text=True, encoding="utf-8", cwd=cwd, timeout=timeout, env=env)


def load_module(name, filename):
    spec = importlib.util.spec_from_file_location(
        name, os.path.join(SCRIPTS, filename))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


BILLION_LAUGHS = (
    'a: &a ["lol","lol","lol","lol","lol","lol","lol","lol","lol"]\n'
    'b: &b [*a,*a,*a,*a,*a,*a,*a,*a,*a]\n'
    'c: &c [*b,*b,*b,*b,*b,*b,*b,*b,*b]\n'
    'd: &d [*c,*c,*c,*c,*c,*c,*c,*c,*c]\n'
    'e: &e [*d,*d,*d,*d,*d,*d,*d,*d,*d]\n'
    'f: &f [*e,*e,*e,*e,*e,*e,*e,*e,*e]\n'
    'g: &g [*f,*f,*f,*f,*f,*f,*f,*f,*f]\n'
    'h: [*g,*g,*g,*g,*g,*g,*g,*g,*g]\n')


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.proj = os.path.join(self.tmp.name, "proj")
        os.makedirs(self.proj)
        with open(EXAMPLE_SEED, encoding="utf-8") as f:
            self.seed_text = f.read()
        with open(SPEC_SEED, encoding="utf-8") as f:
            self.spec_text = f.read()

    def tearDown(self):
        self.tmp.cleanup()

    def write(self, rel, text):
        path = os.path.join(self.proj, rel)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            f.write(text)
        return path

    def write_seed(self, text=None):
        return self.write("harness-seed.yaml",
                          self.seed_text if text is None else text)

    def render(self, text=None, *extra):
        seed = self.write_seed(text)
        return run("render_harness.py", seed, "--project-dir", self.proj,
                   *extra)

    def doctor(self):
        return run("doctor.py", self.proj)

    def read_proj(self, rel):
        with open(os.path.join(self.proj, rel), encoding="utf-8") as f:
            return f.read()


class YamlLimitTest(Base):
    def test_lite_size_limit_korean(self):
        big = "key: " + ("x" * (1024 * 1024 + 10)) + "\n"
        with self.assertRaises(_yaml_lite.YamlLiteError) as cm:
            _yaml_lite.safe_load(big)
        self.assertIn("상한", str(cm.exception))

    def test_lite_depth_and_item_and_string_limits(self):
        deep_flow = "a: " + "[" * 100 + "]" * 100 + "\n"
        with self.assertRaises(_yaml_lite.YamlLiteError):
            _yaml_lite.safe_load(deep_flow)
        deep_block = "".join(
            "  " * i + f"k{i}:\n" for i in range(80)) + \
            "  " * 80 + "leaf: 1\n"
        with self.assertRaises(_yaml_lite.YamlLiteError):
            _yaml_lite.safe_load(deep_block)
        old_items = _yaml_lite.MAX_YAML_ITEMS
        old_str = _yaml_lite.MAX_YAML_STRING
        try:
            _yaml_lite.MAX_YAML_ITEMS = 10
            with self.assertRaises(_yaml_lite.YamlLiteError):
                _yaml_lite.safe_load("a: [1,2,3,4,5,6,7,8,9,10,11,12]\n")
            _yaml_lite.MAX_YAML_ITEMS = old_items
            _yaml_lite.MAX_YAML_STRING = 5
            with self.assertRaises(_yaml_lite.YamlLiteError):
                _yaml_lite.safe_load("a: 123456789\n")
        finally:
            _yaml_lite.MAX_YAML_ITEMS = old_items
            _yaml_lite.MAX_YAML_STRING = old_str

    def test_lite_billion_laughs_rejected(self):
        with self.assertRaises(_yaml_lite.YamlLiteError) as cm:
            _yaml_lite.safe_load(BILLION_LAUGHS)
        self.assertIn("상한", str(cm.exception))

    def test_guard_pyyaml_billion_laughs_and_cycle(self):
        guard = load_module("_yaml_guard", "_yaml_guard.py")
        with self.assertRaises(guard.YamlLimitError):
            guard.safe_load_yaml(BILLION_LAUGHS)
        with self.assertRaises(guard.YamlLimitError):
            guard.safe_load_yaml("a: &a [*a]\n")
        with self.assertRaises(guard.YamlLimitError):
            guard.safe_load_yaml("a: " + "x" * (1024 * 1024 + 1))
        # 정상 앵커/별칭은 통과
        value = guard.safe_load_yaml(
            "base: &b {x: 1}\ncopy: *b\nmerged:\n  <<: *b\n  y: 2\n")
        self.assertEqual(value["merged"], {"x": 1, "y": 2})

    def test_huge_seed_and_billion_laughs_seed_rejected(self):
        seed = self.write_seed("version: 1\npad: " + "x" * (1024 * 1024) + "\n")
        r = run("validate_seed.py", seed, timeout=30)
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("상한", r.stdout + r.stderr)
        self.assertNotIn("Traceback", r.stdout + r.stderr)
        seed = self.write_seed(self.seed_text + BILLION_LAUGHS)
        r = run("validate_seed.py", seed, timeout=30)
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("상한", r.stdout + r.stderr)
        # 렌더도 거부하고 파일을 만들지 않는다
        r = self.render(self.seed_text + BILLION_LAUGHS)
        self.assertNotEqual(r.returncode, 0)
        self.assertFalse(os.path.exists(os.path.join(self.proj, "CLAUDE.md")))

    def test_huge_spec_tasks_and_other_loaders_rejected(self):
        big = "pad: " + "x" * (1024 * 1024 + 1) + "\n"
        spec = self.write("spec-seed.yaml", big)
        r = run("render_specs.py", spec, "--project-dir", self.proj)
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("상한", r.stdout + r.stderr)
        r = run("req_check.py", spec)
        self.assertEqual(r.returncode, 2)
        self.assertIn("상한", r.stdout + r.stderr)
        self.write("tasks.yaml", "tasks:\n  - id: T-1\n" + big)
        r = run("ralph_loop.py", "--project-dir", self.proj, "--dry-run")
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("상한", r.stdout + r.stderr)
        # 생성 템플릿(pm_report/sync_issues)의 로더도 상한 적용
        for name in ("pm_report_template.py", "sync_issues_template.py"):
            module = load_module(name[:-3] + "_v150", name)
            with self.assertRaises(Exception) as cm:
                module._yaml_load_text(BILLION_LAUGHS)
            self.assertIn("상한", str(cm.exception), name)
            with self.assertRaises(Exception):
                module._yaml_load_text(big)
        # create_pr 템플릿 원장 리더도 거대 파일을 읽지 않는다
        module = load_module("create_pr_template_v150",
                             "create_pr_template.py")
        cwd = os.getcwd()
        try:
            os.chdir(self.proj)
            self.assertEqual(module.ledger_entries(self.proj), [])
        finally:
            os.chdir(cwd)
        # k8s 정책 체커도 거대 매니페스트를 상한으로 보고한다
        manifest = self.write("k8s/big.yaml",
                              "apiVersion: v1\nkind: Pod\npad: " +
                              "x" * (1024 * 1024) + "\n")
        r = run("check_k8s_policy.py", manifest)
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("상한", r.stdout + r.stderr)

    def test_doctor_huge_seed_fails_without_traceback(self):
        self.assertEqual(self.render().returncode, 0)
        self.write_seed("version: 1\npad: " + "x" * (1024 * 1024) + "\n")
        d = self.doctor()
        self.assertNotEqual(d.returncode, 0)
        self.assertIn("상한", d.stdout + d.stderr)
        self.assertNotIn("Traceback", d.stdout + d.stderr)

    def test_example_yamls_parse_both_paths(self):
        guard = load_module("_yaml_guard2", "_yaml_guard.py")
        for rel in ("harness-seed.example.yaml", "spec-seed.example.yaml",
                    "tasks.example.yaml"):
            with open(os.path.join(ROOT, "examples", rel),
                      encoding="utf-8") as f:
                text = f.read()
            self.assertIsInstance(guard.safe_load_yaml(text), dict, rel)
            self.assertIsInstance(_yaml_lite.safe_load(text), dict, rel)


class YamlLiteBoundaryTest(unittest.TestCase):
    def test_block_scalars(self):
        value = _yaml_lite.safe_load(
            "lit: |\n  line1\n  line2\n"
            "fold: >\n  word1\n  word2\n\n  para2\n"
            "strip: |-\n  no-newline\n"
            "keep: |+\n  kept\n\n\nnext: 1\n")
        self.assertEqual(value["lit"], "line1\nline2\n")
        self.assertEqual(value["fold"], "word1 word2\npara2\n")
        self.assertEqual(value["strip"], "no-newline")
        self.assertTrue(value["keep"].startswith("kept\n"))
        self.assertEqual(value["next"], 1)

    def test_nested_list_map_and_flow(self):
        value = _yaml_lite.safe_load(
            "services:\n"
            "  - name: order\n"
            "    tags: [a, b]\n"
            "    meta: {owner: team-a, ports: [80, 443]}\n"
            "  - name: pay\n"
            "    nested:\n"
            "      - - deep\n"
            "        - deeper\n"
            "empty_list: []\nempty_map: {}\n")
        self.assertEqual(value["services"][0]["meta"]["ports"], [80, 443])
        self.assertEqual(value["services"][1]["nested"],
                         [["deep", "deeper"]])
        self.assertEqual(value["empty_list"], [])
        self.assertEqual(value["empty_map"], {})

    def test_quotes_comments_and_scalars(self):
        value = _yaml_lite.safe_load(
            "# 주석\n"
            "single: 'it''s # not comment'\n"
            'double: "a\\nb \\"q\\""\n'
            '"quoted key": value # trailing\n'
            "hex: 0x10\nfloat: 1.5e3\noff_value: off\nnull_value: ~\n"
            "date_like: 2026-12-16\n")
        self.assertEqual(value["single"], "it's # not comment")
        self.assertEqual(value["double"], 'a\nb "q"')
        self.assertEqual(value["quoted key"], "value")
        self.assertEqual(value["hex"], 16)
        self.assertEqual(value["float"], 1500.0)
        self.assertIs(value["off_value"], False)
        self.assertIsNone(value["null_value"])
        self.assertEqual(value["date_like"], "2026-12-16")

    def test_anchors_alias_merge_and_doc_markers(self):
        value = _yaml_lite.safe_load(
            "---\nbase: &base\n  x: 1\n  y: 2\n"
            "copy: *base\nmerged:\n  <<: *base\n  y: 3\n...\n")
        self.assertEqual(value["copy"], {"x": 1, "y": 2})
        self.assertEqual(value["merged"], {"x": 1, "y": 3})
        self.assertIsNone(_yaml_lite.safe_load("# only comment\n"))
        self.assertIsNone(_yaml_lite.safe_load(""))

    def test_unsupported_syntax_errors(self):
        for text in ("a: !mytag value\n", "? explicit\n: value\n",
                     "a:\n\tb: 1\n", "a: *undefined\n",
                     "a: 'unclosed\n", "a: [1, 2\n",
                     "---\na: 1\n---\nb: 2\n", "%YAML 1.2\n---\na: 1\n",
                     "a: 1\n  b: 2\n"):
            with self.assertRaises(_yaml_lite.YamlLiteError, msg=text):
                _yaml_lite.safe_load(text)


def write_docs(root, req, srs, arch):
    os.makedirs(os.path.join(root, "docs"), exist_ok=True)
    for name, text in (("requirements.md", req), ("srs.md", srs),
                       ("architecture.md", arch)):
        with open(os.path.join(root, "docs", name), "w",
                  encoding="utf-8") as f:
            f.write(text)


EN_REQ = """# Requirements
## Problem
Manual order handling causes frequent omissions and delays for staff.
## Users
- customers placing orders
- operators managing order status
## Scope
- order creation and lookup
## Out of scope
- delivery tracking in phase two
## Requirements
- REQ-001 order creation API for customers
"""
EN_SRS = """# SRS
## Functional requirements
- REQ-001 create an order and return its identifier
- REQ-002 look up an order by identifier
## Non-functional
- p95 response time under 300ms for lookups
- acceptance criteria: REQ-001 returns 201 with order id, duplicate returns 409
- acceptance criteria: REQ-002 returns the order, unknown id returns 404
"""
EN_ARCH = """# Architecture
## Boundary
The order service owns ordering, payment is an external gateway boundary.
## Integrations
- payment gateway API for charging cards
## Data
Order data is owned by the order service database exclusively.
## Infrastructure
- private AKS cluster with digest pinned images
"""


class AuditSpecBoundaryTest(Base):
    def test_missing_and_empty_docs(self):
        gaps = audit_spec.audit(self.proj)
        self.assertEqual(len(gaps), 3)
        self.assertTrue(all("없음" in g for g in gaps))
        write_docs(self.proj, "", "  \n", "# 제목만\n")
        gaps = audit_spec.audit(self.proj)
        self.assertTrue(any("비어 있음" in g for g in gaps), gaps)
        self.assertTrue(any("섹션 없음" in g for g in gaps), gaps)

    def test_english_complete_docs_pass(self):
        write_docs(self.proj, EN_REQ, EN_SRS, EN_ARCH)
        self.assertEqual(audit_spec.audit(self.proj), [])
        r = run("audit_spec.py", self.proj)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)

    def test_tbd_and_missing_acceptance(self):
        write_docs(self.proj, EN_REQ.replace("phase two", "TBD"),
                   EN_SRS.replace(
                       "- acceptance criteria: REQ-002 returns the order,"
                       " unknown id returns 404\n", ""),
                   EN_ARCH)
        gaps = audit_spec.audit(self.proj)
        self.assertTrue(any("TBD" in g for g in gaps), gaps)
        self.assertTrue(any("수용 기준" in g for g in gaps), gaps)

    def test_no_req_and_short_acceptance_and_word_list(self):
        srs = EN_SRS.replace("REQ-001", "order").replace("REQ-002", "lookup")
        srs = re.sub(r"acceptance criteria:.*", "acceptance criteria: ok",
                     srs)
        write_docs(self.proj, EN_REQ, srs, EN_ARCH)
        gaps = audit_spec.audit(self.proj)
        self.assertTrue(any("수용 기준" in g for g in gaps), gaps)
        # 단어 나열만 있는 섹션 본문은 부족으로 본다
        write_docs(self.proj,
                   EN_REQ.replace(
                       "Manual order handling causes frequent omissions"
                       " and delays for staff.", "problem"),
                   EN_SRS, EN_ARCH)
        gaps = audit_spec.audit(self.proj)
        self.assertTrue(any("본문 부족" in g for g in gaps), gaps)

    def test_main_exit_codes(self):
        self.assertEqual(audit_spec.main(["--help"]), 0)
        self.assertEqual(audit_spec.main(["--bogus"]), 2)
        self.assertEqual(
            audit_spec.main([os.path.join(self.proj, "nope")]), 2)
        self.assertEqual(audit_spec.main([self.proj]), 1)


class ApprovalEvidenceTest(Base):
    def without_evidence(self, text=None):
        text = self.seed_text if text is None else text
        return re.sub(r"(?m)^  approval_evidence:.*\n", "", text)

    def test_example_has_evidence_and_no_warn(self):
        self.assertIn("approval_evidence", self.seed_text)
        seed = self.write_seed()
        r = run("validate_seed.py", seed)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertNotIn("approval_evidence", r.stdout + r.stderr)
        self.assertEqual(self.render().returncode, 0)
        d = self.doctor()
        self.assertEqual(d.returncode, 0, d.stdout + d.stderr)
        self.assertIn("FAIL 0", d.stdout)

    def test_auto_merge_and_pm_full_require_evidence(self):
        auto = self.without_evidence().replace(
            "automation: draft", "automation: auto-merge").replace(
            "risk_acceptance: []",
            'risk_acceptance: [{target: auto-merge, accepted: true, '
            'reason: "CI 통과 시 자동 머지 수용"}]')
        seed = self.write_seed(auto)
        r = run("validate_seed.py", seed)
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("approval_evidence", r.stdout + r.stderr)
        self.assertNotEqual(self.render(auto).returncode, 0)
        full = self.without_evidence().replace("mode: basic", "mode: full")
        seed = self.write_seed(full)
        r = run("validate_seed.py", seed)
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("approval_evidence", r.stdout + r.stderr)
        # 증거가 있으면 둘 다 통과
        good = auto.replace(
            "  approver:", '  approval_evidence: {type: pr, ref: '
            '"https://github.com/example-org/example-repo/pull/7"}\n'
            "  approver:", 1)
        self.assertEqual(self.render(good).returncode, 0)

    def test_missing_evidence_warns_otherwise_and_doctor_warn(self):
        seed = self.write_seed(self.without_evidence())
        r = run("validate_seed.py", seed)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("WARN", r.stdout)
        self.assertIn("approval_evidence", r.stdout)
        self.assertEqual(self.render(self.without_evidence()).returncode, 0)
        d = self.doctor()
        self.assertEqual(d.returncode, 0, d.stdout + d.stderr)
        self.assertIn("WARN", d.stdout)
        self.assertIn("approval_evidence", d.stdout)

    def test_evidence_format_validation(self):
        for bad in ('{type: banana, ref: "x"}',
                    '{type: pr, ref: ""}',
                    '{type: pr, ref: "   "}',
                    '{type: pr, ref: "http://example.com/pull/1"}',
                    '{type: pr, ref: "has space"}',
                    '{type: pr}',
                    '{ref: "abc123"}',
                    '"just-a-string"'):
            text = re.sub(r"(?m)^  approval_evidence:.*$",
                          f"  approval_evidence: {bad}", self.seed_text)
            seed = self.write_seed(text)
            r = run("validate_seed.py", seed)
            self.assertNotEqual(r.returncode, 0, bad + r.stdout + r.stderr)
            self.assertIn("approval_evidence", r.stdout + r.stderr)
        for good in ('{type: git-commit, ref: "0123456789abcdef"}',
                     '{type: codeowners, ref: ".github/CODEOWNERS"}',
                     '{type: pr, ref: "#123"}'):
            text = re.sub(r"(?m)^  approval_evidence:.*$",
                          f"  approval_evidence: {good}", self.seed_text)
            seed = self.write_seed(text)
            r = run("validate_seed.py", seed)
            self.assertEqual(r.returncode, 0, good + r.stdout + r.stderr)

    def test_spec_full_requires_evidence_somewhere(self):
        full = self.spec_text.replace("mode: basic", "mode: full").replace(
            "requirements:\n",
            'approval:\n  approver: "팀장"\n  approved_at: "2026-12-15"\n'
            "requirements:\n", 1)
        spec = self.write("spec-seed.yaml", full)
        r = run("render_specs.py", spec, "--project-dir", self.proj)
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("approval_evidence", r.stdout + r.stderr)
        approved = full.replace(
            '  approved_at: "2026-12-15"\n',
            '  approved_at: "2026-12-15"\n'
            '  evidence: {type: pr, ref: '
            '"https://github.com/example-org/example-repo/pull/9"}\n')
        spec = self.write("spec-seed.yaml", approved)
        r = run("render_specs.py", spec, "--project-dir", self.proj)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)


class DashboardLegacyFieldTest(Base):
    """v0.9.7: 자동 열기 동의 게이트 제거. 구버전 필드는 무시+경고."""

    def test_example_has_no_dashboard_autorun_fields(self):
        self.assertNotIn("dashboard_on_start", self.seed_text)
        seed = self.write_seed()
        r = run("validate_seed.py", seed)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertNotIn("dashboard_on_start", r.stdout + r.stderr)

    def test_legacy_update_open_ignored_warns_doctor(self):
        text = self.seed_text.replace(
            "  nag_on_start:",
            "  dashboard_on_start: update-open\n"
            "  dashboard_on_start_consent: explicit\n"
            "  nag_on_start:", 1)
        seed = self.write_seed(text)
        r = run("validate_seed.py", seed)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("dashboard_on_start", r.stdout)
        self.assertIn("무시", r.stdout)
        self.assertEqual(self.render(text).returncode, 0)
        policy = json.loads(self.read_proj(".harness/policy.json"))
        self.assertNotIn("dashboard_on_start", policy["pm"])
        self.assertNotIn("dashboard_on_start_consent", policy["pm"])
        d = self.doctor()
        self.assertEqual(d.returncode, 0, d.stdout + d.stderr)
        self.assertIn("WARN", d.stdout)
        self.assertIn("dashboard_on_start", d.stdout)

    def test_legacy_invalid_values_also_ignored(self):
        # 값 형식이 옛 규칙과 달라도 오류가 아니라 무시+경고다
        text = self.seed_text.replace(
            "  nag_on_start:",
            "  dashboard_on_start: banana\n"
            "  dashboard_on_start_consent: assumed\n"
            "  nag_on_start:", 1)
        seed = self.write_seed(text)
        r = run("validate_seed.py", seed)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("무시", r.stdout)

    def test_init_seed_has_no_dashboard_autorun(self):
        proj = os.path.join(self.tmp.name, "init-proj")
        r = run("init_seed.py", proj, "demo")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        with open(os.path.join(proj, "harness-seed.yaml"),
                  encoding="utf-8") as f:
            text = f.read()
        self.assertNotIn("dashboard_on_start", text)
        self.assertIn("approval_evidence", text)
        self.assertIn("registry", text)


class McpRegistryTest(Base):
    def without_registry(self, text=None):
        text = self.seed_text if text is None else text
        return re.sub(r"(?m)^  registry:.*\n", "", text)

    def test_example_registry_reflected_both_hosts(self):
        self.assertIn("registry:", self.seed_text)
        r = self.render()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertNotIn("무결성 미검증", r.stdout)
        mcp = json.loads(self.read_proj(".mcp.json"))
        args = mcp["mcpServers"]["context7"]["args"]
        self.assertTrue(any(a.startswith("--registry=https://")
                            for a in args), args)
        config = self.read_proj(".codex/config.toml")
        self.assertIn("--registry=https://", config)
        policy = json.loads(self.read_proj(".harness/policy.json"))
        self.assertTrue(policy["mcp"]["registry"].startswith("https://"))
        d = self.doctor()
        self.assertEqual(d.returncode, 0, d.stdout + d.stderr)
        self.assertIn("FAIL 0", d.stdout)

    def test_no_registry_warns_npx_auto_install(self):
        r = self.render(self.without_registry())
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("npx", r.stdout)
        self.assertIn("자동 설치", r.stdout)
        self.assertIn("무결성 미검증", r.stdout)
        self.assertIn("registry", r.stdout)

    def test_registry_url_validation(self):
        for bad in ("http://mirror.example.com/",
                    "ftp://mirror.example.com/",
                    "mirror.example.com",
                    "https://user:pass@mirror.example.com/",
                    "https://mirror.example.com/?token=x",
                    "https://mirror example.com/"):
            text = re.sub(r"(?m)^  registry:.*$",
                          f'  registry: "{bad}"', self.seed_text)
            seed = self.write_seed(text)
            r = run("validate_seed.py", seed)
            self.assertNotEqual(r.returncode, 0, bad + r.stdout + r.stderr)
            self.assertIn("registry", r.stdout + r.stderr)

    def test_custom_npx_and_existing_registry_and_conflict(self):
        text = self.seed_text.replace(
            "allowlist: [context7]",
            'allowlist: [{name: custom, command: npx, '
            'args: ["-y", "custom-mcp@1.2.3"]}, '
            '{name: preset, command: npx, args: '
            '["--registry=https://other.example.com/", "-y", '
            '"preset-mcp@1.0.0"]}]')
        r = self.render(text)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        mcp = json.loads(self.read_proj(".mcp.json"))
        custom_args = mcp["mcpServers"]["custom"]["args"]
        self.assertTrue(any(a.startswith("--registry=https://")
                            for a in custom_args), custom_args)
        preset_args = mcp["mcpServers"]["preset"]["args"]
        self.assertEqual(
            [a for a in preset_args if a.startswith("--registry=")],
            ["--registry=https://other.example.com/"])
        # 기존 .mcp.json 동일 이름 다른 설정 충돌 경고 유지 + 기존 유지
        existing = {"mcpServers": {"custom": {"command": "python3",
                                              "args": ["server.py"]}}}
        self.write(".mcp.json", json.dumps(existing))
        r = self.render(text)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("이미 다른 설정", r.stdout)
        mcp = json.loads(self.read_proj(".mcp.json"))
        self.assertEqual(mcp["mcpServers"]["custom"]["command"], "python3")

    def test_doctor_detects_registry_removed_from_config(self):
        self.assertEqual(self.render().returncode, 0)
        config = self.read_proj(".codex/config.toml")
        config = re.sub(r'"--registry=[^"]*", ', "", config)
        self.write(".codex/config.toml", config)
        d = self.doctor()
        self.assertNotEqual(d.returncode, 0)
        self.assertIn("MCP", d.stdout)


class ProtectHookBypassTest(Base):
    def setUp(self):
        super().setUp()
        r = self.render()
        assert r.returncode == 0, r.stdout + r.stderr
        self.hook = os.path.join(self.proj, ".claude", "hooks",
                                 "protect_paths.py")

    def bash(self, command):
        return subprocess.run(
            [sys.executable, self.hook],
            input=json.dumps({"tool_name": "Bash",
                              "tool_input": {"command": command}}),
            capture_output=True, text=True, encoding="utf-8", cwd=self.proj)

    def test_blocked_bypass_patterns(self):
        blocked = (
            # 따옴표/이스케이프 분할
            "'curl' https://example.com",
            "cu''rl https://example.com",
            'cu""rl https://example.com',
            "c\\url https://example.com",
            "$'curl' https://example.com",
            "$'\\x63\\x75\\x72\\x6c' https://example.com",
            "cat .e''nv",
            'cat ".env"',
            # 서브셸/그룹/함수/케이스
            "(curl https://example.com)",
            "( (curl https://example.com) )",
            "{ curl https://example.com; }",
            "f() { curl https://example.com; }; f",
            "until curl https://example.com; do sleep 1; done",
            # here-doc / here-string (셸 실행)
            "bash <<'EOF'\ncurl https://example.com\nEOF",
            "sh -s <<EOF\ncurl https://example.com\nEOF",
            "bash <<< 'curl https://example.com'",
            # 환경변수 경유
            "X=curl; $X https://example.com",
            "X=cu; ${X}rl https://example.com",
            "export X=curl; $X https://example.com",
            "F=.env; cat $F",
            "F=.e; cat ${F}nv",
            "curl${IFS}https://example.com",
            "URL=https://example.com curl $URL",
            "env FOO=1 curl https://example.com",
            # 래퍼/간접 실행
            "eval curl https://example.com",
            "eval 'curl https://example.com'",
            "exec curl https://example.com",
            "timeout 5 curl https://example.com",
            "timeout -k 1 5 curl https://example.com",
            "nice -n 5 curl https://example.com",
            "sudo -u root curl https://example.com",
            "xargs -a urls.txt curl",
            "find . -exec curl {} \\;",
            "find . -execdir curl {} +",
            "busybox curl https://example.com",
            "setsid curl https://example.com",
            "command curl https://example.com",
            # 인코딩/파이프 셸
            "echo Y3VybCBodHRwczovL2V4YW1wbGUuY29t | base64 -d | sh",
            "printf 'curl https://example.com' | sh",
            "echo curl https://example.com | bash",
            "source <(echo 'curl https://example.com')",
            "bash <(echo 'curl https://example.com')",
        )
        for cmd in blocked:
            r = self.bash(cmd)
            self.assertEqual(r.returncode, 2, cmd + " :: " + r.stderr)

    def test_allowed_false_positive_patterns(self):
        allowed = (
            "echo curl",
            "echo 'curl https://example.com'",
            "printf curl",
            "mycurl https://example.com",
            "git commit -m 'curl 사용법 문서화'",
            "git log --grep=curl",
            "which curl",
            "command -v curl",
            "bash -c 'echo curl'",
            "cat .env.example",
            "echo .env",
            "cat <<'EOF'\ncurl https://example.com 라고 문서에 적는다\nEOF",
            "cat > notes.md <<'EOF'\ncurl 사용법\nEOF",
            "cat <<< curl",
            "rm build/output.tmp",
            "ls -la",
        )
        for cmd in allowed:
            r = self.bash(cmd)
            self.assertEqual(r.returncode, 0, cmd + " :: " + r.stderr)

    def test_hook_limits_documented_in_generated_file(self):
        body = self.read_proj(".claude/hooks/protect_paths.py")
        self.assertIn("한계", body)
        self.assertIn("인터프리터", body)


class DocsVersionTest(Base):
    def read_pkg(self, rel):
        with open(os.path.join(ROOT, rel), encoding="utf-8") as f:
            return f.read()

    def test_version_and_security_docs(self):
        readme = self.read_pkg("README.md")
        skill = self.read_pkg("SKILL.md")
        changelog = self.read_pkg("CHANGELOG.md")
        self.assertIn("1.5.0", readme)
        self.assertIn("버전: 0.12.22", skill)
        self.assertIn("파일럿", readme)
        self.assertIn("## 1.5.0", changelog)
        for needle in ("신뢰 경계", "approval_evidence",
                       "dashboard_on_start", "잔존", "registry",
                       "무결성 미검증", "YAML", "상한", "훅 한계",
                       "doctor"):
            self.assertIn(needle, readme, needle)
        for needle in ("approval_evidence", "registry"):
            self.assertIn(needle, skill, needle)
        self.assertNotIn("dashboard_on_start_consent: explicit", skill)
        schema = self.read_pkg("references/harness-seed-schema.md")
        for needle in ("approval_evidence", "dashboard_on_start",
                       "registry"):
            self.assertIn(needle, schema, needle)
        rules = self.read_pkg("references/generation-rules.md")
        for needle in ("approval_evidence", "registry", "상한"):
            self.assertIn(needle, rules, needle)
        dims = self.read_pkg("references/interview-dimensions.md")
        for needle in ("approval_evidence", "registry"):
            self.assertIn(needle, dims, needle)
        self.assertNotIn("dashboard_on_start", dims)


if __name__ == "__main__":
    unittest.main()
