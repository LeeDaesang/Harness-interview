"""파일럿 전 보안 묶음(F-1~F-5·F-10) + 프리셋 디자인 선택 접기 회귀 테스트.

F-1 비용 확인 상한 없음, F-2 상태 파일 경로 정규화, F-3 변수 경유
git grep, F-4 rev/pickaxe/git log -p, F-5 find/xargs 경유 git grep,
F-10 cd fallback 공허 verify. 차단/허용 쌍을 함께 단언한다.
"""
import copy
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
import _gate  # noqa: E402
import ralph_loop  # noqa: E402
import render_harness as rh  # noqa: E402


def load_seed():
    path = os.path.join(ROOT, "examples", "harness-seed.example.yaml")
    return rh.load_seed(path)


class HookCase(unittest.TestCase):
    def setUp(self):
        self.seed = load_seed()
        self._td = tempfile.TemporaryDirectory()
        self.td = self._td.name
        self.hook = os.path.join(self.td, "protect_paths.py")
        with open(self.hook, "w", encoding="utf-8", newline="\n") as f:
            f.write(rh.render_protect_paths(self.seed))
        os.makedirs(os.path.join(self.td, "src"))
        with open(os.path.join(self.td, "src", "app.py"), "w",
                  encoding="utf-8") as f:
            f.write("SECRET = 'x'\n")
        with open(os.path.join(self.td, ".env"), "w",
                  encoding="utf-8") as f:
            f.write("DUMMY_SECRET=dummy\n")
        self.git("init", "-q")
        self.git("config", "user.email", "test@example.com")
        self.git("config", "user.name", "test")
        self.git("add", "-f", "src/app.py", ".env")
        self.git("commit", "-qm", "init")

    def git(self, *args):
        proc = subprocess.run(["git", *args], cwd=self.td,
                              capture_output=True, text=True,
                              encoding="utf-8")
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        return proc

    def tearDown(self):
        self._td.cleanup()

    def bash(self, cmd):
        proc = subprocess.run(
            [sys.executable, self.hook],
            input=json.dumps({"tool_name": "Bash",
                              "tool_input": {"command": cmd}}),
            capture_output=True, text=True, encoding="utf-8",
            cwd=self.td)
        return proc.returncode, proc.stderr

    def tool(self, name, target):
        proc = subprocess.run(
            [sys.executable, self.hook],
            input=json.dumps({"tool_name": name,
                              "tool_input": {"file_path": target}}),
            capture_output=True, text=True, encoding="utf-8",
            cwd=self.td)
        return proc.returncode, proc.stderr

    def assertBlocked(self, cmd):
        code, err = self.bash(cmd)
        self.assertEqual(code, 2, cmd + " / " + err)

    def assertAllowed(self, cmd):
        code, err = self.bash(cmd)
        self.assertEqual(code, 0, cmd + " / " + err)


class StatePathNormalizationTest(HookCase):
    """F-2: ./·//·..·백슬래시 정규화 우회 차단, 읽기·하위 verify 허용."""

    def test_dot_segment_writes_blocked(self):
        for cmd in ("cat x > .claude/./settings.json",
                    "cat x > .claude//settings.json",
                    "tee .claude/./settings.json",
                    "sed -i s/a/b/ .claude/./settings.json",
                    "cp /tmp/x .claude/./settings.json",
                    "cat x > .harness/./policy.json",
                    "cat x > .harness//manifest.yaml",
                    "cat x > src/../.claude/settings.json",
                    "cat x > .claude/hooks/./protect_paths.py",
                    "cat x > ./.claude/./settings.local.json",
                    "mv /tmp/x .codex/./hooks.json",
                    "rm .claude/./settings.json"):
            self.assertBlocked(cmd)

    def test_tool_writes_blocked(self):
        for name, target in (("Edit", ".claude/./settings.json"),
                             ("Write", ".claude//settings.json"),
                             ("Edit", "src/../.harness/policy.json"),
                             ("Write", ".claude/hooks/./x.py")):
            code, err = self.tool(name, target)
            self.assertEqual(code, 2, f"{name} {target} / {err}")

    def test_reads_and_nested_verify_allowed(self):
        for cmd in ("cat .claude/./settings.json",
                    "cat .harness//policy.json",
                    "cp .claude/./settings.json /tmp/bak.json",
                    "chmod +x services/x/verify.sh",
                    "cat x > services/x/verify.sh",
                    "cat x > services/./x/verify.sh"):
            self.assertAllowed(cmd)
        code, err = self.tool("Read", ".claude/./settings.json")
        self.assertEqual(code, 0, err)


class GitVariableBaseTest(HookCase):
    """F-3: -C/--work-tree 변수·치환 경유는 fail-closed."""

    def test_variable_base_blocked(self):
        for cmd in ('git -C "$PWD" grep -n SECRET',
                     "git -C $(pwd) grep -n SECRET",
                     "git -C $HOME grep -n SECRET",
                     "git -C ${PWD} grep -n SECRET",
                     'git --work-tree="$PWD" grep -n SECRET',
                     'git -C "$HOME/proj" grep -n SECRET',
                     'git -c core.worktree="$PWD" grep -n SECRET',
                     'git -C "$PWD" log -p',
                     'git -C "$PWD" show HEAD'):
            self.assertBlocked(cmd)

    def test_literal_base_allowed(self):
        for cmd in ("git -C src grep -n SECRET",
                    "D=src; git -C \"$D\" grep -n SECRET",
                    "git -C src log -p -- .",
                    "git -C . grep -n SECRET -- src"):
            self.assertAllowed(cmd)


class GitHistoryLeakTest(HookCase):
    """F-4: rev 인자·pickaxe·log -p·show·diff 패치 누출 차단."""

    def test_rev_grep_blocked(self):
        for cmd in ("git grep -n SECRET HEAD",
                    "git grep -n SECRET main",
                    "git grep -n SECRET HEAD~0",
                    "git grep -n SECRET HEAD -- src",
                    "git grep -e SECRET HEAD"):
            self.assertBlocked(cmd)

    def test_history_patch_blocked(self):
        for cmd in ("git log -p",
                    "git log -p HEAD",
                    "git log --patch",
                    "git log -u",
                    "git log -G SECRET -p",
                    "git log -S DUMMY_SECRET -p",
                    "git log -S DUMMY_SECRET --oneline",
                    "git log -GSECRET -p",
                    "git show HEAD",
                    "git show",
                    "git diff",
                    "git diff HEAD",
                    "git diff --cached"):
            self.assertBlocked(cmd)

    def test_scoped_history_allowed(self):
        for cmd in ("git grep -n SECRET -- src",
                    "git grep -n SECRET -- ':!.env*'",
                    "git log --oneline",
                    "git log -p -- src",
                    "git log --stat",
                    "git log -p --stat -- src",
                    "git show --stat HEAD",
                    "git show HEAD:src/app.py",
                    "git diff -- src",
                    "git diff --stat",
                    "git diff --name-only"):
            self.assertAllowed(cmd)


class FindXargsGitTest(HookCase):
    """F-5: find/xargs 하위 git 검색도 범위 판정한다."""

    def test_wrapped_git_grep_blocked(self):
        for cmd in ("find . -exec git grep -n SECRET {} +",
                    "find . -exec git -C . grep -n SECRET {} +",
                    "find . -exec git log -p {} +",
                    "ls -a | xargs -I{} git grep -n SECRET {}",
                    "ls -a | xargs git grep -n SECRET",
                    "ls -a | xargs -I{} git log -p {}"):
            self.assertBlocked(cmd)

    def test_scoped_wrapped_allowed(self):
        for cmd in ("find src -exec git grep -n SECRET {} +",
                    "find src -name '*.py' -exec grep -n SECRET {} +",
                    "ls src | xargs echo"):
            self.assertAllowed(cmd)



class R2FollowupTest(HookCase):
    """r2 EX-1·보안 잔여: 중첩 .env 제외 pathspec은 경로 기준,
    stash show -p·archive·format-patch도 패치 누출로 막는다."""

    def setUp(self):
        super().setUp()
        os.makedirs(os.path.join(self.td, "services", "order"))
        with open(os.path.join(self.td, "services", "order", ".env"),
                  "w", encoding="utf-8") as f:
            f.write("NESTED_SECRET=dummy\n")
        self.git("add", "-f", "services/order/.env")
        self.git("commit", "-qm", "nested env")

    def test_nested_env_exclude_pathspec(self):
        # ':!.env*'는 루트만 제외하므로 중첩 .env는 남는다
        for cmd in ("git log -p -- . ':!.env*'",
                    "git show HEAD -- . ':!.env*'",
                    "git diff HEAD -- . ':!.env*'",
                    "git grep -n SECRET -- . ':!.env*'",
                    "git archive HEAD -- . ':!.env*'"):
            self.assertBlocked(cmd)
        code, err = self.bash("git log -p")
        self.assertEqual(code, 2, err)
        self.assertIn("':!**/.env*'", err)
        # 루트·중첩을 모두 제외하면 허용
        for cmd in ("git log -p -- . ':!.env*' ':!**/.env*'",
                    "git show HEAD -- . ':!.env*' ':!**/.env*'",
                    "git grep -n SECRET -- . ':!.env*' ':!**/.env*'",
                    "git log -p -- src"):
            self.assertAllowed(cmd)

    def test_archive_and_format_patch_blocked(self):
        for cmd in ("git archive HEAD",
                    "git archive HEAD | tar -t",
                    "git format-patch -1",
                    "git format-patch HEAD~1",
                    "git format-patch --stdout -1"):
            self.assertBlocked(cmd)
        for cmd in ("git archive HEAD src",
                    "git archive --list",
                    "git format-patch -1 -- src"):
            self.assertAllowed(cmd)

    def test_stash_show_patch_blocked(self):
        with open(os.path.join(self.td, "src", "app.py"), "a",
                  encoding="utf-8") as f:
            f.write("y = 2\n")
        self.git("stash", "push", "-qm", "wip")
        for cmd in ("git stash show -p",
                    "git stash show --patch",
                    "git stash show -p 'stash@{0}'"):
            self.assertBlocked(cmd)
        for cmd in ("git stash show",
                    "git stash list"):
            self.assertAllowed(cmd)

    def test_docs_and_dead_code(self):
        with open(os.path.join(ROOT, "README.md"), encoding="utf-8") as f:
            readme = f.read()
        self.assertIn("easy-mode.md", readme)
        guide = os.path.join(
            ROOT, "harness-interview-가이드-v0.12.24.html")
        with open(guide, encoding="utf-8") as f:
            self.assertIn("easy-mode.md", f.read())
        with open(os.path.join(SCRIPTS, "doctor.py"),
                  encoding="utf-8") as f:
            self.assertNotIn("자동 열기이", f.read())
        import reward_hack_check
        self.assertFalse(hasattr(reward_hack_check, "resolve_base"))


class R3FollowupTest(HookCase):
    """r3 S-3·UX-2·N-3: stat 계열은 명시 패치를 덮지 않고,
    패치 억제 조합은 허용하며, 안내 예시와 생성 규칙을 맞춘다."""

    def make_stash(self):
        with open(os.path.join(self.td, ".env"), "a",
                  encoding="utf-8") as f:
            f.write("DUMMY_SECRET=changed\n")
        with open(os.path.join(self.td, "src", "app.py"), "a",
                  encoding="utf-8") as f:
            f.write("y = 2\n")
        self.git("stash", "push", "-qm", "wip")

    def test_stat_parallel_patch_blocked(self):
        for cmd in ("git show --stat -p HEAD",
                    "git show -p --stat HEAD",
                    "git show --stat --patch HEAD",
                    "git show --patch-with-stat HEAD",
                    "git show --summary -p HEAD",
                    "git show --raw -p HEAD",
                    "git show --numstat -p HEAD",
                    "git show --shortstat -p HEAD",
                    "git log --stat -p -1",
                    "git log --stat -u -1",
                    "git diff --stat -p HEAD",
                    "git diff --numstat --patch HEAD"):
            self.assertBlocked(cmd)
        self.make_stash()
        for cmd in ("git stash show --stat -p",
                    "git stash show -p --stat",
                    "git stash show --summary --patch"):
            self.assertBlocked(cmd)

    def test_patch_suppressed_combinations_allowed(self):
        for cmd in ("git show --stat HEAD",
                    "git show --name-only -p HEAD",
                    "git show -p --name-only HEAD",
                    "git show --name-status -p HEAD",
                    "git show --check -p HEAD",
                    "git log --name-only -p -1",
                    "git diff --name-only -p HEAD",
                    "git diff --check -p HEAD",
                    "git show --stat -p HEAD -- src",
                    "git log --stat -p -1 -- src"):
            self.assertAllowed(cmd)
        self.make_stash()
        for cmd in ("git stash show --stat",
                    "git stash show --name-only -p",
                    "git stash show -p --name-status",
                    "git stash show --check -p"):
            self.assertAllowed(cmd)

    def test_blocked_message_examples(self):
        code, err = self.bash("git archive HEAD")
        self.assertEqual(code, 2, err)
        self.assertIn("git archive HEAD -- src", err)
        self.assertNotIn("git archive -- <경로>", err)
        code, err = self.bash("git format-patch -1")
        self.assertEqual(code, 2, err)
        self.assertIn("git format-patch -1 -- src", err)
        self.assertNotIn("git format-patch -- <경로>", err)
        self.make_stash()
        code, err = self.bash("git stash show --stat -p")
        self.assertEqual(code, 2, err)
        self.assertIn(
            "git diff 'stash@{0}^' 'stash@{0}' -- src", err)
        self.assertNotIn("git stash -- <경로>", err)
        self.assertNotIn("git stash show -p -- src", err)

    def test_generation_rules_cover_generated_files(self):
        path = os.path.join(ROOT, "references", "generation-rules.md")
        with open(path, encoding="utf-8") as f:
            rules = f.read()
        for needle in (".claude/hooks/precompact_handoff.py",
                       "reports/.gitkeep",
                       "docs/adr/README.md"):
            self.assertIn(needle, rules)


class R4FollowupTest(HookCase):
    """r4 R-1: 패치 유발 옵션을 명령별로 분류한다.

    --binary는 stat·앞선 --no-patch를 덮는 명시 패치, --cc/-c/
    --remerge-diff는 log 단독에서만 패치를 켜는 약한 유발,
    stash show는 안전 목록 밖 옵션이 붙으면 암묵 패치가 켜진다.
    --name-only/--check 억제 조합과 경로 축소는 허용을 유지한다.
    """

    def make_stash(self):
        with open(os.path.join(self.td, ".env"), "a",
                  encoding="utf-8") as f:
            f.write("DUMMY_SECRET=changed\n")
        with open(os.path.join(self.td, "src", "app.py"), "a",
                  encoding="utf-8") as f:
            f.write("y = 2\n")
        self.git("stash", "push", "-qm", "wip")

    def test_binary_and_combined_patch_blocked(self):
        for cmd in ("git show --stat --binary HEAD",
                    "git show --summary --binary HEAD",
                    "git show --binary --stat HEAD",
                    "git show -s --binary HEAD",
                    "git log --binary -1",
                    "git log --stat --binary -1",
                    "git log --no-patch --binary -1",
                    "git log --cc -1",
                    "git log -c -1",
                    "git log --remerge-diff -1",
                    "git diff --stat --binary HEAD",
                    "find . -exec git log --binary -1 {} +"):
            self.assertBlocked(cmd)

    def test_weak_options_and_suppression_allowed(self):
        for cmd in ("git log --word-diff -1",
                    "git log -W -1",
                    "git log --color-words -1",
                    "git log -w -1",
                    "git log -m -1",
                    "git log --stat --cc -1",
                    "git log --name-only --cc -1",
                    "git log --check -c -1",
                    "git log --no-patch --cc -1",
                    "git log --cc --no-patch -1",
                    "git show --stat --cc HEAD",
                    "git show --name-only --binary HEAD",
                    "git show --check --binary HEAD",
                    "git show --binary --no-patch HEAD",
                    "git log --binary -1 -- src",
                    "git show --stat --binary HEAD -- src",
                    "git diff --quiet --binary HEAD",
                    "git diff --quiet -p HEAD"):
            self.assertAllowed(cmd)

    def test_stash_show_diff_options_blocked(self):
        self.make_stash()
        for cmd in ("git stash show --binary",
                    "git stash show --cc",
                    "git stash show -c",
                    "git stash show -m",
                    "git stash show --remerge-diff",
                    "git stash show -W",
                    "git stash show --word-diff",
                    "git stash show -w",
                    "git stash show -b",
                    "git stash show --color-words",
                    "git stash show --ignore-all-space",
                    "git stash show --ignore-space-change",
                    "git stash show --text",
                    "git stash show -a",
                    "git stash show --color=never",
                    "git stash show --diff-filter=M",
                    "git stash show -M",
                    "git stash show --oneline",
                    "git stash show --max-count=1",
                    "git stash show --output=out.txt",
                    "git stash show --exit-code",
                    "git stash show --stat --binary",
                    "git stash show --include-untracked --binary",
                    "git stash show --include-untracked "
                    "--output=out.txt"):
            self.assertBlocked(cmd)

    def test_stash_show_safe_options_allowed(self):
        self.make_stash()
        for cmd in ("git stash show",
                    "git stash show --stat",
                    "git stash show --stat --word-diff",
                    "git stash show --word-diff --stat",
                    "git stash show --name-only --binary",
                    "git stash show --check --binary",
                    "git stash show --binary --no-patch",
                    "git stash show --stat --cc",
                    "git stash show --stat --output=out.txt",
                    "git stash show --include-untracked",
                    "git stash show -u",
                    "git stash show --stat-width=80",
                    "git stash show --quiet -p",
                    "git stash show --quiet --binary"):
            self.assertAllowed(cmd)


class GitHistoryUxTest(unittest.TestCase):
    """UX-1: 미추적 .env는 diff/show/log를 막지 않고, 추적·이력
    .env는 명령별 기준으로 막는다."""

    def setUp(self):
        self.seed = load_seed()
        self._td = tempfile.TemporaryDirectory()
        self.td = self._td.name
        self.hook = os.path.join(self.td, "protect_paths.py")
        with open(self.hook, "w", encoding="utf-8", newline="\n") as f:
            f.write(rh.render_protect_paths(self.seed))
        os.makedirs(os.path.join(self.td, "src"))
        with open(os.path.join(self.td, "src", "app.py"), "w",
                  encoding="utf-8") as f:
            f.write("x = 1\n")
        with open(os.path.join(self.td, ".env"), "w",
                  encoding="utf-8") as f:
            f.write("DUMMY_SECRET=dummy\n")
        with open(os.path.join(self.td, ".gitignore"), "w",
                  encoding="utf-8") as f:
            f.write(".env\n")
        self.git("init", "-q")
        self.git("config", "user.email", "test@example.com")
        self.git("config", "user.name", "test")
        self.git("add", "src/app.py", ".gitignore")
        self.git("commit", "-qm", "init")

    def tearDown(self):
        self._td.cleanup()

    def git(self, *args):
        proc = subprocess.run(["git", *args], cwd=self.td,
                              capture_output=True, text=True,
                              encoding="utf-8")
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        return proc

    def bash(self, cmd):
        proc = subprocess.run(
            [sys.executable, self.hook],
            input=json.dumps({"tool_name": "Bash",
                              "tool_input": {"command": cmd}}),
            capture_output=True, text=True, encoding="utf-8",
            cwd=self.td)
        return proc.returncode, proc.stderr

    def test_untracked_env_allowed(self):
        for cmd in ("git diff", "git diff --cached", "git diff HEAD",
                    "git show HEAD", "git show", "git log -p",
                    "git log -p -1", "git log -S DUMMY_SECRET -p",
                    "find . -exec git log -p {} +",
                    "ls -a | xargs -I{} git log -p {}"):
            code, err = self.bash(cmd)
            self.assertEqual(code, 0, cmd + " / " + err)

    def test_tracked_env_blocked_with_git_message(self):
        self.git("add", "-f", ".env")
        # staged 상태에서도 --cached/HEAD diff는 막는다
        for cmd in ("git diff --cached", "git diff HEAD"):
            code, err = self.bash(cmd)
            self.assertEqual(code, 2, cmd + " / " + err)
        self.git("commit", "-qm", "add env")
        for cmd in ("git diff", "git show HEAD", "git log -p"):
            code, err = self.bash(cmd)
            self.assertEqual(code, 2, cmd + " / " + err)
            self.assertIn("-- <경로>", err, cmd + " / " + err)
            self.assertNotIn("glob/include/exclude", err, cmd)
        # 경로를 좁히거나 확실히 제외하면 허용
        code, err = self.bash("git -C src diff -- ..")
        self.assertEqual(code, 2, err)
        for cmd in ("git diff -- src", "git log -p -- src",
                    "git diff -- . ':!.env*'", "git show HEAD -- src",
                    "git -C src diff -- ."):
            code, err = self.bash(cmd)
            self.assertEqual(code, 0, cmd + " / " + err)

    def test_history_only_env(self):
        self.git("add", "-f", ".env")
        self.git("commit", "-qm", "add env")
        self.git("rm", "-q", "--cached", ".env")
        self.git("commit", "-qm", "remove env")
        # 삭제 커밋 자체의 패치는 .env 삭제 내용을 보여주므로 차단
        code, err = self.bash("git show HEAD")
        self.assertEqual(code, 2, err)
        with open(os.path.join(self.td, "src", "app.py"), "a",
                  encoding="utf-8") as f:
            f.write("y = 2\n")
        self.git("add", "src/app.py")
        self.git("commit", "-qm", "touch src")
        # 현재 트리·HEAD 패치에는 없으니 diff/show HEAD는 허용,
        # 이력을 보는 log -p는 과거 커밋에 .env가 있어 차단 유지
        for cmd in ("git diff", "git diff --cached", "git show HEAD"):
            code, err = self.bash(cmd)
            self.assertEqual(code, 0, cmd + " / " + err)
        for cmd in ("git log -p", "git log -S DUMMY_SECRET -p",
                    "git show HEAD~1", "git show HEAD~2"):
            code, err = self.bash(cmd)
            self.assertEqual(code, 2, cmd + " / " + err)


class VacuousCdFallbackTest(unittest.TestCase):
    """F-10: || 뒤 cd fallback은 목적지와 무관하게 공허다."""

    def test_cd_fallback_vacuous(self):
        for cmd in ("pytest || cd src",
                    "pytest || cd /nonexistent-dir-xyz",
                    "pytest || cd backend",
                    "pytest || { cd src; }",
                    "pytest || (cd src)"):
            self.assertTrue(rh._vacuous_cmd(cmd), cmd)

    def test_cd_normal_use_allowed(self):
        for cmd in ("cd src && pytest",
                    "cd backend && pytest",
                    "pytest && cd src",
                    "pytest || exit 1",
                    "pytest || pytest --lf"):
            self.assertFalse(rh._vacuous_cmd(cmd), cmd)


class CostConfirmationWithoutCapTest(unittest.TestCase):
    """F-1: 상한이 없어도 require_cost_confirmation은 강제된다."""

    def _project(self, td, seed_text):
        with open(os.path.join(td, "harness-seed.yaml"), "w",
                  encoding="utf-8") as f:
            f.write(seed_text)
        with open(os.path.join(td, "verify.sh"), "w",
                  encoding="utf-8") as f:
            f.write("#!/bin/sh\nexit 0\n")
        with open(os.path.join(td, "tasks.yaml"), "w",
                  encoding="utf-8") as f:
            f.write("tasks: []\n")

    def _ralph(self, td, *extra):
        return subprocess.run(
            [sys.executable, os.path.join(SCRIPTS, "ralph_loop.py"),
             "--project-dir", td, "--dry-run", *extra],
            capture_output=True, text=True, encoding="utf-8")

    def test_confirmation_required_without_caps(self):
        with tempfile.TemporaryDirectory() as td:
            self._project(td, "interview: {preset: none}\n"
                              "cost: {require_cost_confirmation: true}\n")
            # dry-run은 확인 없이 상한 안내만 한다
            dry = self._ralph(td)
            self.assertNotIn("비용 확인이 필요합니다",
                             dry.stdout + dry.stderr)
            # 실제 실행은 --confirm-cost 없이 차단된다 (에이전트 실행 전)
            proc = subprocess.run(
                [sys.executable, os.path.join(SCRIPTS, "ralph_loop.py"),
                 "--project-dir", td],
                capture_output=True, text=True, encoding="utf-8")
            self.assertEqual(proc.returncode, 2, proc.stdout + proc.stderr)
            self.assertIn("--confirm-cost", proc.stdout + proc.stderr)

    def test_policy_only_confirmation_required(self):
        # F-1 잔여: seed가 없어도 policy 기록만으로 강제한다.
        with tempfile.TemporaryDirectory() as td:
            os.makedirs(os.path.join(td, ".harness"))
            with open(os.path.join(td, ".harness", "policy.json"), "w",
                      encoding="utf-8") as f:
                json.dump({"cost": {"require_cost_confirmation": True},
                           "interview_preset": "none",
                           "implementation": {}}, f)
            with open(os.path.join(td, "verify.sh"), "w",
                      encoding="utf-8") as f:
                f.write("#!/bin/sh\nexit 0\n")
            with open(os.path.join(td, "tasks.yaml"), "w",
                      encoding="utf-8") as f:
                f.write("tasks: []\n")
            proc = subprocess.run(
                [sys.executable, os.path.join(SCRIPTS, "ralph_loop.py"),
                 "--project-dir", td],
                capture_output=True, text=True, encoding="utf-8")
            self.assertEqual(proc.returncode, 2, proc.stdout + proc.stderr)
            self.assertIn("--confirm-cost", proc.stdout + proc.stderr)

    def test_policy_beginner_caps_without_seed(self):
        with tempfile.TemporaryDirectory() as td:
            os.makedirs(os.path.join(td, ".harness"))
            with open(os.path.join(td, ".harness", "policy.json"), "w",
                      encoding="utf-8") as f:
                json.dump({"cost": {"require_cost_confirmation": False},
                           "interview_preset": "beginner",
                           "implementation": {
                               "ralph_max_iterations": 3,
                               "ralph_max_attempts": 1}}, f)
            caps = ralph_loop.cost_caps(td)
            self.assertTrue(caps["beginner"])
            self.assertTrue(caps["require_confirmation"])
            self.assertEqual(caps["max_iterations"], 3)
            self.assertEqual(caps["max_attempts"], 1)

    def test_no_confirmation_when_not_required(self):
        with tempfile.TemporaryDirectory() as td:
            self._project(td, "interview: {preset: none}\n"
                              "cost: {require_cost_confirmation: false}\n")
            proc = self._ralph(td)
            self.assertNotIn("비용 확인이 필요합니다",
                             proc.stdout + proc.stderr)


def beginner_seed():
    seed = load_seed()
    seed = copy.deepcopy(seed)
    seed["interview"] = {
        "mode": "easy", "preset": "beginner",
        "product_kind": "data-management",
    }
    seed["autonomy"] = {"level": "gated",
                        "bypass_permissions": "forbidden"}
    seed["permission"] = {"sandbox": True, "sandbox_auto_allow": False,
                          "deny_paths": [".env"], "deny_commands": ["curl"],
                          "network": "ask"}
    seed["pr"] = {"automation": "draft"}
    seed["pm"] = {"mode": "basic"}
    seed["cost"] = {"model_policy": "inherit",
                    "verification_model_tier": "inherit",
                    "max_turns": 30, "require_cost_confirmation": True}
    seed["implementation"] = {"mode": "interactive",
                              "ralph_max_iterations": 5,
                              "ralph_max_attempts": 2,
                              "orchestration": "sequential"}
    return seed


class BeginnerPresetDesignFoldTest(unittest.TestCase):
    """프리셋: 종류 세부·UX 깊이·디자인 스킬 선택을 기본값으로 접는다."""

    def test_defaults_folded(self):
        seed = beginner_seed()
        self.assertEqual("simple", _gate.normalize_ux_depth(seed))
        self.assertEqual("auto",
                         _gate.normalize_ux_design_skill(seed)["mode"])
        self.assertEqual("auto",
                         _gate.normalize_frontend_design_skill(seed)["mode"])
        self.assertEqual([], _gate.beginner_preset_problems(seed))

    def test_non_default_rejected(self):
        cases = [("ux_depth", "detailed"),
                 ("ux_design_skill", "none"),
                 ("frontend_design_skill", "none"),
                 ("product_kind_detail", "주문")]
        for key, value in cases:
            with self.subTest(key=key):
                seed = beginner_seed()
                seed["interview"][key] = value
                problems = _gate.beginner_preset_problems(seed)
                self.assertTrue(
                    any("초보자 프리셋" in p for p in problems), problems)

    def test_not_applicable_and_custom_detail_allowed(self):
        seed = beginner_seed()
        seed["interview"]["ux_depth"] = "not_applicable"
        self.assertEqual("not_applicable", _gate.normalize_ux_depth(seed))
        self.assertEqual([], _gate.beginner_preset_problems(seed))
        seed = beginner_seed()
        seed["interview"]["product_kind"] = "custom"
        seed["interview"]["product_kind_detail"] = "반려동물 돌봄"
        self.assertEqual([], _gate.beginner_preset_problems(seed))

    def test_non_beginner_unaffected(self):
        seed = beginner_seed()
        seed["interview"]["preset"] = "none"
        self.assertEqual("unset", _gate.normalize_ux_depth(seed))
        self.assertEqual("unset",
                         _gate.normalize_ux_design_skill(seed)["mode"])
        seed["interview"]["ux_depth"] = "detailed"
        self.assertEqual([], _gate.beginner_preset_problems(seed))


if __name__ == "__main__":
    unittest.main()
