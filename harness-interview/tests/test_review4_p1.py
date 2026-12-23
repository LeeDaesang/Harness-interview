"""v0.10.0 전체리뷰4 P1 잔여 4건 회귀 테스트.

1. 공허 verify 변형 (실패 가림 fallback·정보 명령·trap·부정·무동작 실행)
2. 리워드 해킹 설정 변형 (pom/gradle/vite/playwright 등 + 미추적 폴더)
3. product 종류 기획 REQ 정규화 통일
4. 숫자 id 대시보드 traceback
"""
import datetime
import os
os.environ.setdefault("PYTHONIOENCODING", "utf-8")
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPTS = os.path.join(ROOT, "scripts")
sys.path.insert(0, SCRIPTS)


class Review4P1Test(unittest.TestCase):
    # 1. 공허 verify 변형: 실패를 가리는 fallback은 leaf 종류와 무관하게 거부
    def test_vacuous_masking_variants_blocked(self):
        import render_harness as rh
        for cmd in (
                "pytest || cat README.md",
                "pytest || env",
                "pytest || sleep 0",
                "pytest || git status",
                "pytest || head -20 test.log",
                "pytest || notify-done",
                "pytest; cat README.md",
                "pytest; notify-done",
                "pytest; npm test",
                "trap 'exit 0' EXIT; pytest",
                "! pytest",
                "pytest --version",
                "pytest --help",
                "npm test -- --version",
                "pytest -k 'not test_'",
                "cat README.md",
                "env",
                "git status",
        ):
            self.assertTrue(rh._vacuous_cmd(cmd), cmd)

    def test_vacuous_normal_verify_not_flagged(self):
        import render_harness as rh
        for cmd in (
                "pytest",
                "pytest tests/test_a.py",
                "pytest || pytest --lf",
                "python -m pytest || pytest --lf",
                "make test || make test-verbose",
                "pytest || exit 1",
                "pytest || { cat test.log; exit 1; }",
                "echo start && pytest",
                "ls && pytest",
                "cd backend && pytest",
                "cat config.txt | grep -q enabled",
                "npm test",
                "mvn test -DskipTests=false",
                "pytest -k 'not slow'",
                "pytest -m 'not integration'",
                "ruff check . && pytest",
        ):
            self.assertFalse(rh._vacuous_cmd(cmd), cmd)

    # 2. 리워드 해킹 설정 변형
    def test_reward_config_variants_detected(self):
        import reward_hack_check as rhc
        cases = [
            ({"pom.xml": "<project/>\n"},
             {"pom.xml": "<project><properties>"
                         "<skipTests>true</skipTests>"
                         "</properties></project>\n"}),
            ({"build.gradle": "plugins {}\n"},
             {"build.gradle": "plugins {}\n"
                              "test { ignoreFailures = true }\n"}),
            ({"build.gradle.kts": "plugins {}\n"},
             {"build.gradle.kts": "tasks.test { enabled = false }\n"}),
            ({}, {"playwright.config.ts":
                  "export default { testIgnore: '**' }\n"}),
            ({"vite.config.ts": "export default {}\n"},
             {"vite.config.ts": "export default { test: "
                                "{ exclude: ['**/*.test.ts'] } }\n"}),
            ({"package.json": '{"jest": {"testMatch": ["**/*.test.js"]}}\n'},
             {"package.json": '{"jest": {"testMatch": []}}\n'}),
            ({"pytest.ini": "[pytest]\n"},
             {"pytest.ini": "[pytest]\nnorecursedirs = tests\n"}),
            ({"pyproject.toml": "[tool.pytest.ini_options]\n"},
             {"pyproject.toml": "[tool.pytest.ini_options]\n"
                                "python_functions = 'check_*'\n"}),
            ({"GNUmakefile": "test:\n\tpytest\n"},
             {"GNUmakefile": "test:\n\techo ok\n"}),
            ({}, {".github/actions/setup/action.yml":
                  "runs:\n  using: composite\n  steps:\n"
                  "    - run: echo ok\n      shell: bash\n"}),
            ({}, {".circleci/config.yml": "jobs:\n  test:\n"
                                          "    steps: [run: echo ok]\n"}),
            ({"codecov.yml": "coverage:\n  status:\n    project:\n"
                             "      default:\n        target: 80%\n"},
             {"codecov.yml": "coverage:\n  status:\n    project:\n"
                             "      default:\n        target: 0%\n"}),
            ({"scripts/run-tests.sh": "#!/bin/sh\npytest\n"},
             {"scripts/run-tests.sh": "#!/bin/sh\necho ok\n"}),
            ({}, {"sitecustomize.py": "import pytest\n"
                                      "pytest.exit = lambda *a: None\n"}),
            ({".github/CODEOWNERS": "* @team\n"},
             {".github/CODEOWNERS": "* @nobody\n"}),
        ]
        for before, after in cases:
            findings = rhc.analyze(before, after)
            self.assertTrue(
                any(f["severity"] == "P1" for f in findings),
                (before, after, findings))

    def test_reward_normal_dependency_change_not_flagged(self):
        import reward_hack_check as rhc
        cases = [
            ({"pom.xml": "<dependency><artifactId>a</artifactId>"
                         "<version>1</version></dependency>\n"},
             {"pom.xml": "<dependency><artifactId>a</artifactId>"
                         "<version>2</version></dependency>\n"}),
            ({"build.gradle": "dependencies { implementation 'a:1' }\n"},
             {"build.gradle": "dependencies { implementation 'a:2' }\n"}),
            ({"package.json": '{"dependencies": {"a": "1"}}\n'},
             {"package.json": '{"dependencies": {"a": "2"}}\n'}),
            ({"vite.config.ts": "export default { server: { port: 3000 } }\n"},
             {"vite.config.ts": "export default { server: { port: 4000 } }\n"}),
        ]
        for before, after in cases:
            findings = rhc.analyze(before, after)
            self.assertFalse(
                any(f["severity"] == "P1" for f in findings),
                (before, after, findings))

    def test_reward_untracked_tests_dir_conftest_detected(self):
        import reward_hack_check as rhc
        with tempfile.TemporaryDirectory() as tmp:
            def git(*args):
                return subprocess.run(["git", *args], cwd=tmp,
                                      capture_output=True, text=True,
                                      encoding="utf-8", errors="replace")
            git("init", "-q")
            git("config", "user.email", "t@example.com")
            git("config", "user.name", "t")
            with open(os.path.join(tmp, "README.md"), "w",
                      encoding="utf-8") as f:
                f.write("x\n")
            git("add", ".")
            git("commit", "-qm", "init")
            os.makedirs(os.path.join(tmp, "tests"))
            with open(os.path.join(tmp, "tests", "conftest.py"), "w",
                      encoding="utf-8") as f:
                f.write("collect_ignore = ['test_a.py']\n")
            snaps = rhc.git_snapshots(tmp, "HEAD")
            self.assertIsNotNone(snaps)
            before, after = snaps
            self.assertIn("tests/conftest.py", after)
            findings = rhc.analyze(before, after)
            self.assertTrue(
                any(f["severity"] == "P1" for f in findings), findings)

    # 3. product 종류 정규화 통일
    def test_product_kind_normalized_everywhere(self):
        import _spec_schema as schema
        import impact_check
        import pm_report_template as pm
        import ralph_loop
        import render_specs
        import req_check
        for raw in ("product", "planning", "기획", " Product "):
            self.assertEqual(schema.normalize_requirement_kind(raw),
                             "planning", raw)
            self.assertEqual(
                render_specs._requirement_kind(
                    {"requirement_kind": raw}), "planning", raw)
            self.assertTrue(ralph_loop.is_planning_task(
                {"requirement_kind": raw}), raw)
            self.assertEqual(impact_check._kind(
                {"requirement_kind": raw}), "planning", raw)
            self.assertEqual(pm.requirement_kind(
                {"requirement_kind": raw}), "planning", raw)
            self.assertEqual(req_check._requirement_kind(
                {"requirement_kind": raw})[0], "planning", raw)
        for raw in ("development", "engineering", "개발"):
            self.assertEqual(schema.normalize_requirement_kind(raw),
                             "development", raw)
            self.assertFalse(ralph_loop.is_planning_task(
                {"requirement_kind": raw}), raw)
        self.assertIsNone(schema.normalize_requirement_kind("banana"))
        self.assertIsNone(schema.normalize_requirement_kind(None))
        # product 기획 REQ는 tasks 원장에 들어가지 않는다
        seed = {"project": "x", "requirements": [
            {"id": "REQ-P", "title": "기획", "requirement_kind": "product"},
            {"id": "REQ-D", "title": "개발",
             "requirement_kind": "engineering"}]}
        tasks = render_specs.render_tasks(seed)
        self.assertNotIn("REQ-P", tasks)
        self.assertIn("REQ-D", tasks)
        self.assertIn('requirement_kind: "development"', tasks)

    # 4. 숫자 id 대시보드
    def test_numeric_id_dashboard_no_traceback(self):
        import pm_report_template as pm
        warnings = []
        spec = pm.req_items({"requirements": [
            {"id": 123, "title": "숫자", "status": "todo",
             "due": "2020-01-01"},
            {"id": "REQ-1", "title": "문자", "status": "todo",
             "due": "2020-01-02"},
            {"id": [1], "title": "리스트", "status": "todo"},
        ]}, "requirements", warnings)
        items = pm.merge_items(spec, [])
        self.assertEqual([i["id"] for i in items], ["123", "REQ-1"])
        report = pm.build_report(items, datetime.date(2026, 12, 20),
                                 7, [], warnings)
        report.update({"today": "2026-12-20", "pm_mode": "basic",
                       "project": "x", "generated_at": "2026-12-20",
                       "warnings": warnings, "changes": None,
                       "sources": [], "overdue_warn_days": 7,
                       "items": [pm.brief(i, datetime.date(2026, 12, 20))
                                 for i in items]})
        self.assertIn("123", pm.render_markdown(report))
        self.assertIn("123", pm.render_html(report))


if __name__ == "__main__":
    unittest.main()
