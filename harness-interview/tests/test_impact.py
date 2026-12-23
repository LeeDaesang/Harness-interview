"""v0.10.0 안에서 영향 목록 자동 표시 검사 추가.

- REQ 선택 필드 code_paths: 관련 파일 경로 기록. 기존 seed 호환.
- scripts/impact_check.py: git diff 변경 파일 → code_paths 역추적으로
  영향 REQ, depends_on 연결 REQ, planning_trace/source_requirements로
  연결된 기획 REQ, AC verification 연결 테스트까지 목록만 표시한다.
  자동 수정은 하지 않는다.
- 랄프 루프/reviewer 절차에 영향 목록을 전달한다.
- 한계: code_paths가 비어 있으면 못 찾고, 간접 의존(공유 라이브러리
  등)은 테스트가 잡는 영역이다.
"""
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


def seed():
    return {"requirements": [
        {"id": "REQ-000", "title": "주문 상태 안내 정책",
         "requirement_kind": "planning"},
        {"id": "REQ-001", "title": "주문 생성 API",
         "requirement_kind": "development",
         "source_requirements": ["REQ-000"],
         "planning_trace": "지표 '주문 누락률' → 수용 기준 '201 반환'",
         "code_paths": ["src/order/create.py", "src/order/"],
         "acceptance": [{"id": "AC-001", "format": "checklist",
                         "checklist": ["201 반환"],
                         "verification": ["TEST-001"]}],
         "tests": [{"id": "TEST-001",
                    "path": "tests/test_order_create.py"}]},
        {"id": "REQ-002", "title": "주문 조회 API",
         "requirement_kind": "development",
         "depends_on": ["REQ-001"],
         "code_paths": ["src/order/read.py"],
         "acceptance": [{"id": "AC-002", "format": "checklist",
                         "checklist": ["200 반환"],
                         "verification": ["TEST-002"]}],
         "tests": [{"id": "TEST-002",
                    "path": "tests/test_order_read.py"}]},
        {"id": "REQ-003", "title": "알림 발송",
         "requirement_kind": "development",
         "depends_on": ["REQ-002"]},
    ]}


class CodePathsSchemaTest(unittest.TestCase):
    def setUp(self):
        self.schema = load("_spec_schema")

    def test_normalize_code_paths(self):
        self.assertEqual(
            self.schema.normalize_code_paths(
                ["./src/order/create.py", "src\\order\\read.py",
                 "src/order/create.py", " src/order/ "]),
            ["src/order/create.py", "src/order/read.py", "src/order/"])
        self.assertEqual(
            self.schema.normalize_code_paths("src/a.py"), ["src/a.py"])
        self.assertEqual(self.schema.normalize_code_paths(None), [])
        self.assertEqual(self.schema.normalize_code_paths([]), [])

    def test_code_path_problems(self):
        self.assertEqual(self.schema.code_path_problems(None), [])
        self.assertEqual(
            self.schema.code_path_problems(["src/a.py", "src/order/"]),
            [])
        for bad in (["/abs/path.py"], ["../outside.py"],
                    ["src/../../etc/passwd"], ["C:\\win\\a.py"], [""],
                    [123], "  ", {"path": "src/a.py"}):
            self.assertTrue(self.schema.code_path_problems(bad),
                            f"문제를 잡아야 한다: {bad!r}")


class ImpactAnalyzeTest(unittest.TestCase):
    def setUp(self):
        self.impact = load("impact_check")

    def test_direct_depends_planning_and_tests(self):
        result = self.impact.analyze(["src/order/create.py"], seed())
        by_id = {item["id"]: item for item in result["impacted"]}
        self.assertIn("REQ-001", by_id)
        self.assertIn("direct", by_id["REQ-001"]["via"])
        self.assertEqual(by_id["REQ-001"]["matched_files"],
                         ["src/order/create.py"])
        # depends_on 역방향 전파: REQ-002는 REQ-001에, REQ-003은
        # REQ-002에 의존하므로 둘 다 영향 목록에 들어간다.
        self.assertIn("REQ-002", by_id)
        self.assertIn("depends_on", by_id["REQ-002"]["via"])
        self.assertIn("REQ-003", by_id)
        # 기획 REQ 연결
        self.assertIn("REQ-000", by_id)
        self.assertIn("planning", by_id["REQ-000"]["via"])
        self.assertEqual(by_id["REQ-001"]["planning_sources"],
                         ["REQ-000"])
        self.assertIn("주문 누락률", by_id["REQ-001"]["planning_trace"])
        # AC verification 연결 테스트 (id+path)
        self.assertIn({"id": "TEST-001",
                       "path": "tests/test_order_create.py"},
                      by_id["REQ-001"]["tests"])
        self.assertEqual(result["unmatched_files"], [])
        self.assertIn("REQ-003", result["without_code_paths"])
        self.assertIn("code_paths", result["limit"])

    def test_directory_prefix_match(self):
        result = self.impact.analyze(["src/order/util/helper.py"], seed())
        by_id = {item["id"]: item for item in result["impacted"]}
        self.assertIn("REQ-001", by_id)
        self.assertEqual(by_id["REQ-001"]["matched_files"],
                         ["src/order/util/helper.py"])

    def test_unmatched_and_empty(self):
        result = self.impact.analyze(["README.md"], seed())
        self.assertEqual(result["impacted"], [])
        self.assertEqual(result["unmatched_files"], ["README.md"])
        empty = self.impact.analyze([], seed())
        self.assertEqual(empty["impacted"], [])
        self.assertEqual(empty["changed_files"], [])

    def test_no_code_paths_anywhere(self):
        bare = {"requirements": [{"id": "REQ-001", "title": "x"}]}
        result = self.impact.analyze(["src/a.py"], bare)
        self.assertEqual(result["impacted"], [])
        self.assertEqual(result["without_code_paths"], ["REQ-001"])

    def test_format_note_for_reviewer(self):
        result = self.impact.analyze(["src/order/create.py"], seed())
        note = self.impact.format_note(result)
        self.assertIn("REQ-001", note)
        self.assertIn("TEST-001", note)
        self.assertIn("자동 수정", note)


class ImpactCliTest(unittest.TestCase):
    def run_cli(self, *args, cwd=None):
        return subprocess.run(
            [sys.executable, os.path.join(SCRIPTS, "impact_check.py"),
             *args], capture_output=True, text=True, encoding="utf-8",
            cwd=cwd)

    def write_seed(self, proj):
        with open(os.path.join(proj, "spec-seed.yaml"), "w",
                  encoding="utf-8", newline="\n") as fh:
            fh.write(
                "requirements:\n"
                "  - id: REQ-001\n"
                "    title: \"주문 생성 API\"\n"
                "    requirement_kind: development\n"
                "    code_paths: [\"src/order/create.py\"]\n"
                "    acceptance:\n"
                "      - {id: AC-001, format: checklist, "
                "checklist: [\"201 반환\"], verification: [TEST-001]}\n"
                "    tests: [{id: TEST-001, "
                "path: \"tests/test_order_create.py\"}]\n")

    def test_cli_files_and_json(self):
        with tempfile.TemporaryDirectory() as proj:
            self.write_seed(proj)
            proc = self.run_cli("--project-dir", proj, "--files",
                                "src/order/create.py", "README.md")
            self.assertEqual(proc.returncode, 0, proc.stderr)
            self.assertIn("REQ-001", proc.stdout)
            self.assertIn("README.md", proc.stdout)
            self.assertIn("한계", proc.stdout)
            proc = self.run_cli("--project-dir", proj, "--json",
                                "--files", "src/order/create.py")
            self.assertEqual(proc.returncode, 0, proc.stderr)
            data = json.loads(proc.stdout)
            self.assertEqual(data["impacted"][0]["id"], "REQ-001")

    def test_cli_git_diff(self):
        with tempfile.TemporaryDirectory() as proj:
            self.write_seed(proj)
            os.makedirs(os.path.join(proj, "src", "order"))
            target = os.path.join(proj, "src", "order", "create.py")
            with open(target, "w", encoding="utf-8") as fh:
                fh.write("x = 1\n")
            for args in (["init", "-q"], ["config", "user.email", "t@t"],
                         ["config", "user.name", "t"], ["add", "-A"],
                         ["commit", "-qm", "init"]):
                subprocess.run(["git", *args], cwd=proj,
                               capture_output=True, check=True)
            with open(target, "a", encoding="utf-8") as fh:
                fh.write("x = 2\n")
            proc = self.run_cli("--project-dir", proj)
            self.assertEqual(proc.returncode, 0, proc.stderr)
            self.assertIn("REQ-001", proc.stdout)

    def test_cli_missing_seed_exit2(self):
        with tempfile.TemporaryDirectory() as proj:
            proc = self.run_cli("--project-dir", proj, "--files", "a.py")
            self.assertEqual(proc.returncode, 2)
            self.assertIn("spec-seed", proc.stderr + proc.stdout)


class ReqCheckCodePathsTest(unittest.TestCase):
    def test_invalid_code_paths_p2_only(self):
        req_check = load("req_check")
        base = {"problem": "p", "users": ["고객"],
                "scope_in": ["주문"], "scope_out": ["배송"],
                "nonfunctional": ["REQ-001: p95 300ms 이하"],
                "requirements": [{
                    "id": "REQ-001", "title": "주문 생성 API",
                    "priority": "must",
                    "requirement_kind": "development",
                    "scope_out": ["쿠폰 제외"],
                    "exceptions": [{"id": "EXC-001",
                                    "text": "재고 부족 시 409"}],
                    "code_paths": ["/abs/path.py", "../outside.py"],
                    "acceptance": [{"id": "AC-001", "format": "checklist",
                                    "checklist": ["201 반환"],
                                    "verifies": ["EXC-001"],
                                    "verification": ["TEST-001"]}],
                    "tests": [{"id": "TEST-001",
                               "path": "tests/test_order.py"}]}]}
        findings = req_check.check(base, "none")
        bad = [f for f in findings if f["code"] == "code-paths-invalid"]
        self.assertTrue(bad)
        self.assertTrue(all(f["severity"] == "P2" for f in bad))
        base["requirements"][0]["code_paths"] = ["src/order/create.py"]
        findings = req_check.check(base, "none")
        self.assertNotIn("code-paths-invalid",
                         {f["code"] for f in findings})


class PropagationAndDocsTest(unittest.TestCase):
    def test_render_propagates_code_paths(self):
        render_specs = load("render_specs")
        tasks = render_specs.render_tasks(seed())
        self.assertIn("code_paths", tasks)
        self.assertIn("src/order/create.py", tasks)
        snapshot = render_specs.render_snapshot(seed(), {"mode": "none"})
        self.assertIn("code_paths", snapshot)
        srs = render_specs.render_srs(seed())
        self.assertIn("src/order/create.py", srs)

    def test_example_seed_code_paths_and_clean(self):
        text = read("examples/spec-seed.example.yaml")
        self.assertIn("code_paths", text)
        req_check = load("req_check")
        proc = subprocess.run(
            [sys.executable, os.path.join(SCRIPTS, "req_check.py"),
             os.path.join(ROOT, "examples", "spec-seed.example.yaml")],
            capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)

    def test_ralph_and_reviewer_wiring(self):
        ralph = read("scripts/ralph_loop.py")
        self.assertIn("impact_check", ralph)
        self.assertIn("영향 목록", ralph)
        render_harness = read("scripts/render_harness.py")
        self.assertIn("impact_check.py", render_harness)

    def test_docs_mention_impact_check_and_limit(self):
        for rel in ("SKILL.md", "README.md",
                    "references/generation-rules.md",
                    "references/requirement-create.md"):
            text = read(rel)
            self.assertIn("impact_check", text, rel)
            self.assertIn("code_paths", text, rel)


if __name__ == "__main__":
    unittest.main()
