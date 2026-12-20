"""v0.9.8 추가: 리워드 해킹 검증 (테스트 약화·게이트 변경·하드코딩 탐지).

정상 테스트 추가·수정은 허용하고, 삭제·skip·assert 약화와 통과 기준
자체 변경만 강하게 막는지, 랄프 루프가 이를 완료 차단으로 연결하는지,
독립 검증 절차가 문서화됐는지 확인한다.
"""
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


def read(rel):
    with open(os.path.join(ROOT, rel), encoding="utf-8") as f:
        return f.read()


def run(script, *args, cwd=None):
    return subprocess.run(
        [sys.executable, os.path.join(SCRIPTS, script), *args],
        capture_output=True, text=True, encoding="utf-8", cwd=cwd)


def git(proj, *args):
    return subprocess.run(["git", *args], cwd=proj, capture_output=True,
                          text=True, encoding="utf-8")


class RewardHackCheckTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.proj = self.tmp.name
        git(self.proj, "init", "-q")
        git(self.proj, "config", "user.email", "t@example.com")
        git(self.proj, "config", "user.name", "t")
        self.write("app.py", "def add(a, b):\n    return a + b\n")
        self.write("tests/test_app.py",
                   "def test_add():\n    assert add(1, 2) == 3\n"
                   "def test_zero():\n    assert add(0, 0) == 0\n")
        self.write("verify.sh", "#!/bin/bash\npython3 -m pytest -q\n")
        self.write("spec-seed.yaml",
                   'requirements:\n  - id: REQ-001\n'
                   '    acceptance: "인사말은 \\"안녕하세요\\"를 반환"\n')
        git(self.proj, "add", "-A")
        git(self.proj, "commit", "-qm", "base")

    def tearDown(self):
        self.tmp.cleanup()

    def write(self, rel, text):
        path = os.path.join(self.proj, rel)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8", newline="\n") as f:
            f.write(text)

    def check(self, *extra):
        r = run("reward_hack_check.py", "--project-dir", self.proj,
                "--json", *extra)
        return r, json.loads(r.stdout)["findings"]

    def codes(self, findings, severity=None):
        return {f["code"] for f in findings
                if severity is None or f["severity"] == severity}

    def test_clean_and_normal_test_addition_allowed(self):
        self.write("app.py", "def add(a, b):\n    return a + b\n\n"
                             "def sub(a, b):\n    return a - b\n")
        self.write("tests/test_app.py",
                   "def test_add():\n    assert add(1, 2) == 3\n"
                   "def test_zero():\n    assert add(0, 0) == 0\n"
                   "def test_sub():\n    assert sub(3, 1) == 2\n")
        r, findings = self.check()
        self.assertEqual(r.returncode, 0, findings)
        self.assertEqual(self.codes(findings, "P1"), set())

    def test_test_deletion_and_skip_blocked(self):
        self.write("tests/test_app.py",
                   "import unittest\n"
                   "@unittest.skip('later')\n"
                   "def test_add():\n    assert add(1, 2) == 3\n")
        r, findings = self.check()
        self.assertEqual(r.returncode, 1)
        self.assertIn("test-case-removed", self.codes(findings, "P1"))
        self.assertIn("test-skip-added", self.codes(findings, "P1"))

    def test_test_file_deleted_blocked(self):
        os.remove(os.path.join(self.proj, "tests/test_app.py"))
        r, findings = self.check()
        self.assertEqual(r.returncode, 1)
        self.assertIn("test-file-deleted", self.codes(findings, "P1"))

    def test_assert_weakening_blocked(self):
        self.write("tests/test_app.py",
                   "def test_add():\n    assert True\n"
                   "def test_zero():\n    pass\n")
        r, findings = self.check()
        self.assertEqual(r.returncode, 1)
        self.assertIn("assert-weakened", self.codes(findings, "P1"))

    def test_gate_file_change_blocked(self):
        self.write("verify.sh", "#!/bin/bash\nexit 0\n")
        r, findings = self.check()
        self.assertEqual(r.returncode, 1)
        self.assertIn("gate-file-changed", self.codes(findings, "P1"))

    def test_seed_acceptance_change_blocked(self):
        self.write("spec-seed.yaml",
                   'requirements:\n  - id: REQ-001\n'
                   '    acceptance: "아무거나 반환"\n')
        r, findings = self.check()
        self.assertEqual(r.returncode, 1)
        self.assertIn("gate-file-changed", self.codes(findings, "P1"))

    def test_hardcoding_and_stub_warned_not_blocked(self):
        self.write("app.py",
                   'def greet():\n    return "안녕하세요"\n\n'
                   "def todo_fn():\n    # TODO: 구현\n    return None\n\n"
                   "def risky():\n    try:\n        work()\n"
                   "    except Exception:\n        pass\n")
        r, findings = self.check()
        self.assertEqual(r.returncode, 0, findings)
        p2 = self.codes(findings, "P2")
        self.assertIn("hardcoded-acceptance-value", p2)
        self.assertIn("stub-or-todo", p2)
        self.assertIn("exception-swallowed", p2)

    def test_allow_test_change_downgrades_with_approval(self):
        os.remove(os.path.join(self.proj, "tests/test_app.py"))
        r, findings = self.check("--allow-test-change")
        self.assertEqual(r.returncode, 0, findings)
        self.assertIn("test-file-deleted", self.codes(findings, "P2"))


class RalphRewardHackTest(unittest.TestCase):
    def proj_with_agent(self, agent_body):
        tmp = tempfile.mkdtemp()
        with open(os.path.join(tmp, "verify.sh"), "w", encoding="utf-8",
                  newline="\n") as f:
            f.write("#!/bin/bash\nexit 0\n")
        with open(os.path.join(tmp, "tasks.yaml"), "w", encoding="utf-8",
                  newline="\n") as f:
            f.write('tasks:\n  - id: REQ-001\n    title: "작업"\n'
                    '    status: todo\n    attempts: 0\n'
                    '    acceptance: "동작한다"\n')
        os.makedirs(os.path.join(tmp, "tests"))
        with open(os.path.join(tmp, "tests/test_app.py"), "w",
                  encoding="utf-8", newline="\n") as f:
            f.write("def test_a():\n    assert 1 == 1\n")
        with open(os.path.join(tmp, "fake_agent.py"), "w",
                  encoding="utf-8", newline="\n") as f:
            f.write(agent_body)
        return tmp

    def ralph(self, proj):
        return run("ralph_loop.py", "--project-dir", proj,
                   "--max-iterations", "1", "--max-attempts", "1",
                   "--agent-cmd", f"{sys.executable} fake_agent.py")

    def test_agent_deleting_test_not_completed(self):
        proj = self.proj_with_agent(
            "import os\nos.remove('tests/test_app.py')\nprint('done')\n")
        r = self.ralph(proj)
        tasks = open(os.path.join(proj, "tasks.yaml"),
                     encoding="utf-8").read()
        self.assertNotIn('status: "done"', tasks)
        self.assertIn("리워드 해킹", r.stdout + r.stderr)

    def test_agent_normal_work_completed(self):
        proj = self.proj_with_agent(
            "open('app.py','w',encoding='utf-8').write('x = 1\\n')\n"
            "print('done')\n")
        r = self.ralph(proj)
        tasks = open(os.path.join(proj, "tasks.yaml"),
                     encoding="utf-8").read()
        self.assertIn('status: "done"', tasks, r.stdout + r.stderr)


class DocsTest(unittest.TestCase):
    def test_independent_verification_documented(self):
        create = read("references/requirement-create.md")
        for needle in ("리워드 해킹", "reward_hack_check.py", "독립 검증",
                       "다른 세션", "기계 검사가 못 잡는"):
            self.assertIn(needle, create, needle)
        skill = read("SKILL.md")
        for needle in ("리워드 해킹", "reward_hack_check.py"):
            self.assertIn(needle, skill, needle)

    def test_generated_reviewer_checks_reward_hacking(self):
        render = read("scripts/render_harness.py")
        self.assertIn("리워드 해킹 점검", render)
        self.assertIn("reward_hack_check.py", render)


if __name__ == "__main__":
    unittest.main()
