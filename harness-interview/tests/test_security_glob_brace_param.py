"""짧은 글롭·브레이스 확장·파라미터 확장 조립 우회 회귀 테스트.

전수 검사(2026-12-27)에서 허용됐던 형태를 차단하고, 허용 이웃
(.env.example, echo 인자, 일반 글롭, 제외 패턴, 상태 파일 읽기·백업)은
오탐하지 않는지 쌍으로 단언한다. 쓰기 쪽 글롭(리다이렉션·tee·cp/mv
목적지·rm·sed -i·상태 파일)도 같은 부류로 본다.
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
import render_harness as rh  # noqa: E402


class HookCase(unittest.TestCase):
    def setUp(self):
        seed = rh.load_seed(os.path.join(
            ROOT, "examples", "harness-seed.example.yaml"))
        self._td = tempfile.TemporaryDirectory()
        self.td = self._td.name
        self.hook = os.path.join(self.td, "protect_paths.py")
        with open(self.hook, "w", encoding="utf-8", newline="\n") as f:
            f.write(rh.render_protect_paths(seed))
        os.makedirs(os.path.join(self.td, "src"))
        with open(os.path.join(self.td, "src", "app.py"), "w",
                  encoding="utf-8") as f:
            f.write("SECRET = 'x'\n")
        with open(os.path.join(self.td, ".env"), "w",
                  encoding="utf-8") as f:
            f.write("DUMMY_SECRET=dummy\n")

    def tearDown(self):
        self._td.cleanup()

    def run_hook(self, payload):
        proc = subprocess.run(
            [sys.executable, self.hook], input=json.dumps(payload),
            capture_output=True, text=True, encoding="utf-8", cwd=self.td)
        return proc.returncode, proc.stderr

    def bash(self, cmd):
        return self.run_hook({"tool_name": "Bash",
                              "tool_input": {"command": cmd}})

    def assertBlocked(self, cmd):
        code, err = self.bash(cmd)
        self.assertEqual(code, 2, cmd + " / " + err)

    def assertAllowed(self, cmd):
        code, err = self.bash(cmd)
        self.assertEqual(code, 0, cmd + " / " + err)

    def assertGlob(self, pattern, blocked):
        code, err = self.run_hook({"tool_name": "Glob",
                                   "tool_input": {"pattern": pattern}})
        self.assertEqual(code, 2 if blocked else 0, pattern + " / " + err)


class ShortGlobBlockedTest(HookCase):
    def test_short_glob_reads_blocked(self):
        for cmd in ("cat .e*", "cat .en?", "cat .[e]nv", "cat config/.e*",
                    "grep DUMMY .e*", "cp .e* /tmp/", "cat .env*",
                    "cat .env.*", "cat .env.l*", "cat .e?v", "cat .?nv",
                    "cat .envr?", "cat .envrc*", "cat .*",
                    "cat .e*/config", "cat .env.exampl?",
                    "cat .env.e*", "grep -f .e* src/app.py",
                    "cat < .e*", "cat .E*", "cat .[a-z]nv"):
            self.assertBlocked(cmd)

    def test_deny_path_glob_blocked(self):
        for cmd in ("cat ~/.ss*/id_rsa", "cat .ss*/config",
                    "cat ~/.ssh/i*"):
            self.assertBlocked(cmd)


class BraceExpansionBlockedTest(HookCase):
    def test_brace_reads_blocked(self):
        for cmd in ("cat .{env,env.local}", "cat .e{nv,rc}",
                    "cat .{e..g}nv", "cat {config,.}/.e*",
                    "cat .env.{local,production}",
                    "cat .{envrc,other}", "cat config/.{env,other}",
                    "cat .@(env|envrc)", "cat .?(e)nv", "cat .+(e)nv"):
            self.assertBlocked(cmd)


class ParamExpansionBlockedTest(HookCase):
    def test_trim_and_substitute_blocked(self):
        for cmd in ("F=x.env; cat ${F#x}", "F=.envx; cat ${F%x}",
                    "F=xx.env; cat ${F##*x}", "F=.envxx; cat ${F%%x*}",
                    "F=a/b/.env; cat ${F##*/}",
                    "F=.env.local; cat ${F%.*}",
                    "F=xenv; cat ${F/x/.}", "F=.eXv; cat ${F/X/n}",
                    "F=.env.local; cat ${F/.local/}",
                    "F=x.env; G=${F#x}; cat $G",
                    'F=x.env; cat "${F#x}"',
                    "F=.env.local; cat ${F%%.local}",
                    "F=prefix-.env; cat ${F#prefix-}"):
            self.assertBlocked(cmd)


class WriteGlobBlockedTest(HookCase):
    def test_env_write_glob_blocked(self):
        for cmd in ("echo x > .e*", "echo x >> .en?", "tee .e*",
                    "cp /tmp/x .e*", "mv /tmp/x .{env,env.local}",
                    "rm .e*", "sed -i s/a/b/ .e*",
                    "dd if=/tmp/x of=.e*", "echo x > .{env,other}"):
            self.assertBlocked(cmd)

    def test_state_write_glob_blocked(self):
        for cmd in ("echo x > .claude/settings.jso*",
                    "tee .claude/settings.*",
                    "cp /tmp/x .claude/settings.jso*",
                    "mv /tmp/x .codex/hooks.jso?",
                    "rm .claude/hooks/*", "rm .clau*",
                    "sed -i s/a/b/ .harness/policy.jso*",
                    "echo x > verify.s?", "echo x > opencode.jso*",
                    "cp /tmp/x .claude/*.json",
                    "tee .claude/hook*/x.py",
                    "ln -s /tmp/x .claude/settings.jso*",
                    "install /tmp/x .claude/settings.jso*",
                    "echo x > .claude/{settings.json,other.json}"):
            self.assertBlocked(cmd)


class GlobToolTest(HookCase):
    def test_glob_tool_short_pattern_blocked(self):
        for pattern in (".e*", "**/.e*", "config/.en?",
                        ".{env,env.local}", ".[e]nv", ".env.*"):
            self.assertGlob(pattern, blocked=True)

    def test_glob_tool_neighbors_allowed(self):
        for pattern in ("*.md", "src/**/*.py", "**/*", ".env.example",
                        "**/.env.example", ".env.exampl[e]"):
            self.assertGlob(pattern, blocked=False)


class AllowedNeighborsTest(HookCase):
    def test_env_example_and_echo_allowed(self):
        for cmd in ("cat .env.example", "cat .env.sample",
                    "cat .env.exampl[e]", "echo .env", "echo .e*",
                    "cat .eslintrc*", "cat .editorconfig",
                    "cat .gitignore", "cat .git/*"):
            self.assertAllowed(cmd)

    def test_general_glob_allowed(self):
        # *·?·[...]는 선행 점을 매칭하지 못해 .env에 닿지 않는다.
        for cmd in ("cat *.md", "cat src/*.py", "cat *env*",
                    "cat ?env", "cat [.e]nv", "ls *.py",
                    "find . -name '*.md'", "cat file{1..3}.txt",
                    "cat {a,b}.md", "cat src/{app,main}.py",
                    "mkdir -p dir/{a,b}/{1..3}"):
            self.assertAllowed(cmd)

    def test_exclusion_patterns_allowed(self):
        for cmd in ("grep -r SECRET . --exclude='.e*'",
                    "rg -g '!.e*' SECRET ."):
            self.assertAllowed(cmd)

    def test_param_expansion_neighbors_allowed(self):
        for cmd in ("F=src/app.py; cat ${F#src/}",
                    "F=app.py; cat ${F%.py}.txt",
                    "F=x.md; cat ${F#x}",
                    "F=.env.example; cat ${F}",
                    "F=.env.example; cat ${F%.example}.example"):
            self.assertAllowed(cmd)

    def test_write_neighbors_allowed(self):
        for cmd in ("echo x > out*.txt", "tee logs/*.log",
                    "cp src/*.py /tmp/",
                    "cp .claude/settings.jso* /tmp/",
                    "cat .claude/settings.jso*",
                    "echo x > .claude/config.jso*",
                    "echo x > services/x/verify.s?",
                    "rm .claude/settings.json.bak",
                    "rm .claude/*.bak"):
            self.assertAllowed(cmd)


if __name__ == "__main__":
    unittest.main()
