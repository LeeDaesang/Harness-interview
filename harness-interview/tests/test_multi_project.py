import json, os, subprocess, sys, tempfile, unittest
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
SCRIPTS = os.path.join(ROOT, "scripts")
sys.path.insert(0, SCRIPTS)
import init_seed, scan_repo


def write(base, rel, text="x\n"):
    path = os.path.join(base, rel)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)


def read(rel):
    with open(os.path.join(ROOT, rel), encoding="utf-8") as f:
        return f.read()


class MultiProjectScanTest(unittest.TestCase):
    def test_top_level_projects_scanned_individually(self):
        with tempfile.TemporaryDirectory() as td:
            write(td, "project-a/package.json", '{"dependencies":{"react":"1"}}')
            write(td, "project-a/README.md", "# A\n")
            write(td, "project-a/docs/requirements.md", "# 요구사항\n")
            write(td, "project-b/pyproject.toml", "[project]\nname='b'\n")
            write(td, "project-b/tests/test_b.py", "def test_b(): pass\n")
            r = scan_repo.scan(td)
            self.assertTrue(r["multi_project"], r)
            by = {p["path"]: p for p in r["projects"]}
            self.assertEqual(set(by), {"project-a", "project-b"})
            self.assertIn("javascript", by["project-a"]["languages"])
            self.assertEqual(by["project-a"]["test_cmd"], "npm test")
            self.assertIn("docs/requirements.md", by["project-a"]["spec_docs"])
            self.assertTrue(by["project-a"]["has_written"])
            self.assertEqual(by["project-a"]["route"], "read-existing")
            self.assertIn("python", by["project-b"]["languages"])
            self.assertEqual(by["project-b"]["test_cmd"], "pytest")
            self.assertEqual(by["project-b"]["route"], "read-existing")

    def test_service_bases_and_empty_project_route(self):
        with tempfile.TemporaryDirectory() as td:
            write(td, "services/order/go.mod", "module order\n")
            write(td, "services/pay/Cargo.toml", "[package]\nname='pay'\n")
            os.makedirs(os.path.join(td, "services", "empty"))
            r = scan_repo.scan(td)
            self.assertTrue(r["multi_project"], r)
            by = {p["path"]: p for p in r["projects"]}
            self.assertIn("go", by["services/order"]["languages"])
            self.assertIn("rust", by["services/pay"]["languages"])
            self.assertFalse(by["services/empty"]["has_written"])
            self.assertEqual(by["services/empty"]["route"], "intent-to-spec")

    def test_single_empty_and_written_routes(self):
        with tempfile.TemporaryDirectory() as td:
            r = scan_repo.scan(td)
            self.assertFalse(r["multi_project"])
            self.assertEqual(r["route"], "intent-to-spec")
            write(td, "README.md", "# 기존\n")
            r = scan_repo.scan(td)
            self.assertTrue(r["has_written"])
            self.assertEqual(r["route"], "read-existing")

    def test_non_project_dirs_not_candidates(self):
        with tempfile.TemporaryDirectory() as td:
            write(td, "package.json", "{}")
            write(td, "docs/guide.md", "# 문서\n")
            write(td, "tests/test_x.py", "def test_x(): pass\n")
            r = scan_repo.scan(td)
            self.assertFalse(r["multi_project"], r["projects"])


class MultiProjectInitTest(unittest.TestCase):
    def run_init(self, *args):
        return subprocess.run(
            [sys.executable, os.path.join(SCRIPTS, "init_seed.py"), *args],
            capture_output=True, text=True, encoding="utf-8")

    def test_init_multi_creates_per_project_seeds_only(self):
        with tempfile.TemporaryDirectory() as td:
            write(td, "project-a/package.json", "{}")
            write(td, "project-b/pyproject.toml", "[project]\nname='b'\n")
            write(td, "project-b/harness-seed.yaml", "# 기존 보존\n")
            r = self.run_init("--multi", td)
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            self.assertFalse(os.path.exists(os.path.join(td, "harness-seed.yaml")))
            with open(os.path.join(td, "project-a", "harness-seed.yaml"),
                      encoding="utf-8") as f:
                a = f.read()
            self.assertIn('"project-a"', a)
            self.assertIn("javascript", a)
            self.assertTrue(os.path.exists(
                os.path.join(td, "project-a", ".harness", "interview-state.yaml")))
            with open(os.path.join(td, "project-b", "harness-seed.yaml"),
                      encoding="utf-8") as f:
                b = f.read()
            self.assertEqual(b, "# 기존 보존\n")

    def test_init_multi_requires_two_projects(self):
        with tempfile.TemporaryDirectory() as td:
            write(td, "package.json", "{}")
            r = self.run_init("--multi", td)
            self.assertNotEqual(r.returncode, 0)
            self.assertNotIn("Traceback", r.stdout + r.stderr)


class MultiProjectDocsTest(unittest.TestCase):
    def test_docs_describe_per_project_flow(self):
        for rel in ("SKILL.md", "README.md"):
            text = read(rel)
            self.assertIn("멀티 프로젝트", text, rel)
            self.assertIn("프로젝트별", text, rel)
            self.assertIn("의도 파악부터 스펙 정의", text, rel)
        guide = read("harness-interview-가이드-v0.12.16.html")
        self.assertIn("멀티 프로젝트", guide)
        self.assertIn("의도 파악부터 스펙 정의", guide)


if __name__ == "__main__":
    unittest.main()


class RootMultiTopologyTest(unittest.TestCase):
    def test_root_projects_make_monorepo_seed(self):
        scan = {"topology_hint": "multi-project", "services": [],
                "projects": [{"path": "backend"}, {"path": "frontend"}]}
        seed = init_seed.build_seed("demo", scan)
        self.assertIn("kind: monorepo", seed)
        self.assertIn('path: "backend"', seed)
        self.assertIn('path: "frontend"', seed)


class MixedLayoutSeedTest(unittest.TestCase):
    def test_services_and_root_projects_union(self):
        scan = {"topology_hint": "multi-project",
                "services": ["services/order"],
                "projects": [{"path": "services/order"},
                             {"path": "frontend"}, {"path": "admin"}]}
        seed = init_seed.build_seed("demo", scan)
        for path in ("services/order", "frontend", "admin"):
            self.assertIn(f'path: "{path}"', seed)
        self.assertEqual(seed.count('path: "services/order"'), 1)

    def test_basename_collision_disambiguated(self):
        scan = {"topology_hint": "multi-project", "services": [],
                "projects": [{"path": "apps/foo"}, {"path": "packages/foo"}]}
        seed = init_seed.build_seed("demo", scan)
        self.assertIn('name: "apps-foo"', seed)
        self.assertIn('name: "packages-foo"', seed)
    def test_multi_seed_names_disambiguated(self):
        with tempfile.TemporaryDirectory() as td:
            write(td, "apps/foo/go.mod", "module x\n")
            write(td, "packages/foo/package.json", "{}")
            r = subprocess.run(
                [sys.executable, os.path.join(SCRIPTS, "init_seed.py"),
                 "--multi", td], capture_output=True, text=True,
                encoding="utf-8")
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            for rel, name in (("apps/foo", "apps-foo"),
                              ("packages/foo", "packages-foo")):
                with open(os.path.join(td, rel, "harness-seed.yaml"),
                          encoding="utf-8") as f:
                    self.assertIn(f'name: "{name}"', f.read())
        self.assertEqual(
            init_seed.unique_names(["a/x/foo", "b/x/foo"]),
            {"a/x/foo": "a-x-foo", "b/x/foo": "b-x-foo"})

