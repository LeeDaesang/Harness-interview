"""v0.10.0: 코드 지도 최소 구현 (기본 꺼짐·수동 생성·조언 전용)."""
import json
import os
os.environ.setdefault("PYTHONIOENCODING", "utf-8")
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPTS = os.path.join(ROOT, "scripts")
sys.path.insert(0, SCRIPTS)


def run(script, *args, cwd=None):
    return subprocess.run(
        [sys.executable, os.path.join(SCRIPTS, script), *args],
        capture_output=True, text=True, encoding="utf-8", cwd=cwd)


def write(root, rel, text):
    path = os.path.join(root, rel)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)
    return path


class CodeMapTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.proj = os.path.join(self.tmp.name, "proj")
        os.makedirs(self.proj)

    def tearDown(self):
        self.tmp.cleanup()

    def generate(self):
        return run("code_map.py", "generate", "--project-dir", self.proj)

    def load_map(self):
        with open(os.path.join(self.proj, ".harness", "code-map.json"),
                  encoding="utf-8") as f:
            return json.load(f)

    def sample_python(self):
        write(self.proj, "app/__init__.py", "")
        write(self.proj, "app/util.py", "def helper():\n    return 1\n")
        write(self.proj, "app/main.py",
              "import os\nimport requests\nfrom app import util\n"
              "from .util import helper\n")
        write(self.proj, "main.go", "package main\n")

    def test_generate_python_edges_coverage_and_gitignore(self):
        self.sample_python()
        self.assertFalse(os.path.exists(
            os.path.join(self.proj, ".harness", "code-map.json")))
        result = self.generate()
        self.assertEqual(result.returncode, 0, result.stderr)
        data = self.load_map()
        self.assertEqual(data["schema_version"], 1)
        self.assertIn("head_sha", data)
        self.assertTrue(data["worktree_fingerprint"])
        self.assertTrue(data["generated_at"])
        paths = [f["path"] for f in data["files"]]
        self.assertIn("app/main.py", paths)
        self.assertIn("main.go", paths)  # 기타 언어는 파일 목록만
        edges = {(e["from"], e["to"]) for e in data["edges"] if e["to"]}
        self.assertIn(("app/main.py", "app/util.py"), edges)
        unresolved = [e for e in data["edges"] if not e["resolved"]]
        self.assertTrue(any(e["spec"] == "requests" for e in unresolved))
        self.assertFalse(any(e["spec"] == "os" for e in unresolved))
        self.assertFalse(any(e["from"] == "main.go" for e in data["edges"]))
        cov = data["coverage"]
        self.assertEqual(cov["resolved"] + cov["unresolved"], cov["total"])
        self.assertTrue(any(m["name"] == "app" for m in data["modules"]))
        with open(os.path.join(self.proj, ".gitignore"),
                  encoding="utf-8") as f:
            self.assertIn(".harness/code-map.json", f.read())

    def test_generate_js_ts_relative_and_alias_unresolved(self):
        write(self.proj, "src/util.ts", "export const x = 1;\n")
        write(self.proj, "src/lib/index.js", "export const y = 2;\n")
        write(self.proj, "src/main.ts",
              "import {x} from './util';\n"
              "import {y} from './lib';\n"
              "import z from '@/alias';\n"
              "const r = require('./util');\n"
              "// import fake from './nope';\n")
        self.assertEqual(self.generate().returncode, 0)
        data = self.load_map()
        edges = {(e["from"], e["to"]) for e in data["edges"] if e["to"]}
        self.assertIn(("src/main.ts", "src/util.ts"), edges)
        self.assertIn(("src/main.ts", "src/lib/index.js"), edges)
        unresolved = {e["spec"] for e in data["edges"] if not e["resolved"]}
        self.assertIn("@/alias", unresolved)
        self.assertNotIn("./nope", unresolved)

    def test_generate_java_kotlin_package_edges(self):
        write(self.proj, "src/main/java/com/acme/util/Helper.java",
              "package com.acme.util;\npublic class Helper {}\n")
        write(self.proj, "src/main/java/com/acme/app/Main.java",
              "package com.acme.app;\nimport com.acme.util.Helper;\n"
              "import java.util.List;\npublic class Main {}\n")
        write(self.proj, "src/main/kotlin/com/acme/app/Run.kt",
              "package com.acme.app\nimport com.acme.util.Helper\n")
        self.assertEqual(self.generate().returncode, 0)
        data = self.load_map()
        pkg_edges = {(e.get("from_package"), e.get("to_package"))
                     for e in data["edges"] if e.get("to_package")}
        self.assertIn(("com.acme.app", "com.acme.util"), pkg_edges)
        self.assertFalse(any(e["spec"].startswith("java.")
                             for e in data["edges"]))

    def test_excludes_secrets_vendor_and_symlink_escape(self):
        write(self.proj, "app.py", "import os\n")
        write(self.proj, ".env", "SECRET=1\n")
        write(self.proj, "node_modules/pkg/index.js",
              "import x from './y';\n")
        outside = write(self.tmp.name, "outside.py", "import os\n")
        try:
            os.symlink(outside, os.path.join(self.proj, "link.py"))
        except (OSError, NotImplementedError):
            pass
        self.assertEqual(self.generate().returncode, 0)
        paths = [f["path"] for f in self.load_map()["files"]]
        self.assertIn("app.py", paths)
        self.assertNotIn(".env", paths)
        self.assertFalse(any(p.startswith("node_modules/") for p in paths))
        self.assertNotIn("link.py", paths)

    def test_check_fresh_then_stale_on_modify_and_new_file(self):
        self.sample_python()
        self.assertEqual(self.generate().returncode, 0)
        fresh = run("code_map.py", "check", "--project-dir", self.proj)
        self.assertEqual(fresh.returncode, 0, fresh.stdout + fresh.stderr)
        write(self.proj, "app/util.py", "def helper():\n    return 2\n")
        stale = run("code_map.py", "check", "--project-dir", self.proj)
        self.assertEqual(stale.returncode, 1)
        self.assertIn("낡", stale.stdout + stale.stderr)
        self.assertEqual(self.generate().returncode, 0)
        write(self.proj, "app/new.py", "x = 1\n")
        stale2 = run("code_map.py", "check", "--project-dir", self.proj)
        self.assertEqual(stale2.returncode, 1)

    def test_check_missing_map(self):
        result = run("code_map.py", "check", "--project-dir", self.proj)
        self.assertEqual(result.returncode, 1)
        self.assertIn("없", result.stdout + result.stderr)

    def test_query_file_directions_and_json(self):
        self.sample_python()
        self.assertEqual(self.generate().returncode, 0)
        out = run("code_map.py", "query", "app/util.py",
                  "--project-dir", self.proj, "--json")
        self.assertEqual(out.returncode, 0, out.stderr)
        data = json.loads(out.stdout)
        self.assertTrue(any(e["from"] == "app/main.py"
                            for e in data["incoming"]))
        self.assertIn("coverage", data)
        text = run("code_map.py", "query", "app/main.py",
                   "--project-dir", self.proj)
        self.assertIn("app/util.py", text.stdout)
        self.assertIn("조언", text.stdout)

    def test_query_stale_warns(self):
        self.sample_python()
        self.assertEqual(self.generate().returncode, 0)
        write(self.proj, "app/util.py", "def helper():\n    return 3\n")
        out = run("code_map.py", "query", "app/util.py",
                  "--project-dir", self.proj)
        self.assertIn("낡", out.stdout + out.stderr)

    def _impact_project(self):
        write(self.proj, "app/__init__.py", "")
        write(self.proj, "app/util.py", "def helper():\n    return 1\n")
        write(self.proj, "app/service.py",
              "from app import util\n\ndef run():\n    return util.helper()\n")
        write(self.proj, "app/api.py",
              "from app import service\n\ndef handle():\n    return service.run()\n")
        write(self.proj, "spec-seed.yaml",
              "project: 샘플\nrequirements:\n"
              "  - {id: REQ-001, title: 유틸, code_paths: [app/util.py]}\n"
              "  - {id: REQ-002, title: 서비스, code_paths: [app/service.py]}\n"
              "  - {id: REQ-003, title: API, code_paths: [app/api.py]}\n")

    def test_impact_fresh_map_graph_inference_depth2(self):
        self._impact_project()
        self.assertEqual(self.generate().returncode, 0)
        result = run("impact_check.py", "--project-dir", self.proj,
                     "--files", "app/util.py", "--json")
        self.assertEqual(result.returncode, 0, result.stderr)
        data = json.loads(result.stdout)
        by_id = {i["id"]: i for i in data["impacted"]}
        self.assertIn("direct", by_id["REQ-001"]["via"])
        self.assertIn("graph", by_id["REQ-002"]["via"])
        self.assertIn("graph", by_id["REQ-003"]["via"])  # 깊이 2
        self.assertTrue(data["code_map"]["fresh"])
        text = run("impact_check.py", "--project-dir", self.proj,
                   "--files", "app/util.py")
        self.assertIn("그래프 추론", text.stdout)

    def test_impact_stale_map_no_inference_warning(self):
        self._impact_project()
        self.assertEqual(self.generate().returncode, 0)
        write(self.proj, "app/util.py", "def helper():\n    return 9\n")
        result = run("impact_check.py", "--project-dir", self.proj,
                     "--files", "app/util.py", "--json")
        data = json.loads(result.stdout)
        self.assertFalse(data["code_map"]["fresh"])
        self.assertTrue(data["code_map"]["warning"])
        self.assertFalse(any("graph" in i["via"]
                             for i in data["impacted"]))

    def test_impact_without_map_unchanged(self):
        self._impact_project()
        result = run("impact_check.py", "--project-dir", self.proj,
                     "--files", "app/util.py", "--json")
        data = json.loads(result.stdout)
        self.assertFalse(data["code_map"]["present"])
        self.assertEqual([i["id"] for i in data["impacted"]], ["REQ-001"])

    def test_doctor_code_map_problems(self):
        import doctor
        self.assertEqual(doctor.code_map_problems(self.proj), [])
        self.sample_python()
        self.assertEqual(self.generate().returncode, 0)
        self.assertEqual(doctor.code_map_problems(self.proj), [])
        write(self.proj, "app/util.py", "def helper():\n    return 5\n")
        problems = doctor.code_map_problems(self.proj)
        self.assertTrue(any("낡" in p for p in problems))
        write(self.proj, ".harness/code-map.json", "{깨진 json")
        problems = doctor.code_map_problems(self.proj)
        self.assertTrue(any("코드 지도" in p for p in problems))

    def test_nag_pointer_when_map_exists(self):
        write(self.proj, "scripts/nag_on_start.py", "")
        write(self.proj, "spec-seed.yaml",
              "project: 샘플\npm:\n  mode: basic\nrequirements:\n"
              "  - {id: REQ-001, title: 정상, owner: alice, "
              "due: \"2099-01-31\", status: in-progress}\n")
        write(self.proj, "scripts/pm_report.py", "")
        # 템플릿을 직접 불러 포인터 함수만 확인한다
        import importlib.util
        spec = importlib.util.spec_from_file_location(
            "nag_template", os.path.join(SCRIPTS, "nag_on_start_template.py"))
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        self.assertEqual(module._code_map_pointer(self.proj), "")
        self.sample_python()
        self.assertEqual(self.generate().returncode, 0)
        pointer = module._code_map_pointer(self.proj)
        self.assertIn("code-map.json", pointer)
        self.assertIn("조언", pointer)
        self.assertNotIn("\n", pointer.strip())

    def test_render_gitignore_includes_code_map(self):
        import render_harness
        self.assertIn(".harness/code-map.json",
                      render_harness.GITIGNORE_ENTRIES)


if __name__ == "__main__":
    unittest.main()
