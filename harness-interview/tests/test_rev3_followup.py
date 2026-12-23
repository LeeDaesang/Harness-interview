"""rev3 검토 선권고(M-1~M-5) 회귀 테스트.

M-1 git 전역 옵션 경유 git grep, M-2 공허 verify cd 표준 경로,
M-3 정확 제외(스캔 완전할 때만 대표 이름 검사 제외),
M-4 cp/install/ln/dd 목적지 기준·chmod 허용, M-5 하위 verify.sh.
차단/허용 쌍을 함께 단언한다.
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


def load_seed():
    import render_harness as rh
    path = os.path.join(ROOT, "examples", "harness-seed.example.yaml")
    return rh, rh.load_seed(path)


class HookCase(unittest.TestCase):
    def setUp(self):
        self.rh, self.seed = load_seed()
        self._td = tempfile.TemporaryDirectory()
        self.td = self._td.name
        self.hook = os.path.join(self.td, "protect_paths.py")
        with open(self.hook, "w", encoding="utf-8", newline="\n") as f:
            f.write(self.rh.render_protect_paths(self.seed))
        os.makedirs(os.path.join(self.td, "src"))
        with open(os.path.join(self.td, "src", "app.py"), "w",
                  encoding="utf-8") as f:
            f.write("SECRET = 'x'\n")
        with open(os.path.join(self.td, ".env"), "w",
                  encoding="utf-8") as f:
            f.write("DUMMY_SECRET=1234\n")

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


class GitGlobalOptionGrepTest(HookCase):
    def test_global_options_blocked(self):
        for cmd in ("git grep -n SECRET",
                    "git -C . grep -n SECRET",
                    "git --no-pager grep -n SECRET",
                    "git --git-dir=.git grep -n SECRET",
                    "git --git-dir .git grep -n SECRET",
                    "git -c core.pager=cat grep -n SECRET",
                    "git -p grep -n SECRET",
                    "git --bare grep -n SECRET",
                    "bash -c 'git -C . grep -n SECRET'",
                    "git -C src -C .. grep -n SECRET"):
            self.assertBlocked(cmd)

    def test_chdir_scope_allowed(self):
        for cmd in ("git -C src grep -n SECRET",
                    "git -C src grep -n SECRET -- app.py",
                    "git --no-pager grep -n SECRET -- src",
                    "git -C . grep -n SECRET -- src",
                    "git -c core.pager=cat grep -n SECRET -- src"):
            self.assertAllowed(cmd)

    def test_global_option_commit_message_allowed(self):
        self.assertAllowed("git -C . commit -m 'fix grep handling'")


class VacuousCdTest(unittest.TestCase):
    def test_standard_paths_blocked(self):
        rh, _seed = load_seed()
        for cmd in ("pytest || cd /etc", "pytest || cd /usr",
                    "pytest || cd /var", "pytest || cd /bin",
                    "pytest || cd /home", "pytest || cd /etc/",
                    "pytest || cd /usr/bin"):
            self.assertTrue(rh._vacuous_cmd(cmd), cmd)

    def test_normal_cd_allowed(self):
        rh, _seed = load_seed()
        for cmd in ("cd /etc && pytest", "pytest && cd /etc",
                    "pytest || cd /nonexistent-dir-xyz",
                    "cd backend && pytest"):
            self.assertFalse(rh._vacuous_cmd(cmd), cmd)


class ExactExclusionTest(HookCase):
    def test_exact_exclude_allowed_when_scan_complete(self):
        # .env만 있으면 정확 제외로 충분하다.
        self.assertAllowed("grep -rn SECRET . --exclude=.env")
        self.assertAllowed("git grep -n SECRET -- ':!.env'")
        self.assertAllowed("ag --ignore=.env SECRET")

    def test_exact_exclude_blocked_when_env_local_present(self):
        with open(os.path.join(self.td, ".env.local"), "w",
                  encoding="utf-8") as f:
            f.write("DUMMY_SECRET=5678\n")
        self.assertBlocked("grep -rn SECRET . --exclude=.env")
        self.assertBlocked("git grep -n SECRET -- ':!.env'")
        self.assertBlocked("ag --ignore=.env SECRET")
        # 둘 다 제외하면 허용
        self.assertAllowed(
            "grep -rn SECRET . --exclude=.env --exclude=.env.local")
        self.assertAllowed("grep -rn SECRET . --exclude='.env*'")


class CopyDestinationTest(HookCase):
    def test_read_side_allowed(self):
        for cmd in ("cp .claude/settings.json /tmp/bak.json",
                    "cp verify.sh /tmp/verify.bak",
                    "install -m 644 .claude/settings.json /tmp/bak.json",
                    "ln -s .claude/settings.json /tmp/link.json",
                    "dd if=.claude/settings.json of=/tmp/bak.json",
                    "cp -t /tmp .claude/settings.json",
                    "chmod +x verify.sh",
                    "chmod 755 verify.sh"):
            self.assertAllowed(cmd)

    def test_write_side_blocked(self):
        for cmd in ("cp src/app.py .claude/settings.json",
                    "cp /tmp/x verify.sh",
                    "cp /tmp/x .claude/hooks/",
                    "cp -t .claude/hooks /tmp/x.py",
                    "install -m 644 /tmp/x .mcp.json",
                    "ln -s /tmp/x .claude/settings.json",
                    "dd if=/tmp/x of=.harness/policy.json",
                    "mv .claude/settings.json /tmp/bak.json",
                    "rm verify.sh",
                    "tee .mcp.json < /tmp/x"):
            self.assertBlocked(cmd)


class SubpathVerifyTest(HookCase):
    def test_relative_subpath_allowed(self):
        self.assertAllowed("sed -i 's/a/b/' services/x/verify.sh")
        self.assertAllowed("cp /tmp/x services/x/verify.sh")
        code, err = self.tool("Edit", "services/x/verify.sh")
        self.assertEqual(code, 0, err)

    def test_root_and_absolute_blocked(self):
        self.assertBlocked("sed -i 's/a/b/' verify.sh")
        self.assertBlocked("sed -i 's/a/b/' ./verify.sh")
        self.assertBlocked("sed -i 's/a/b/' ../verify.sh")
        code, err = self.tool("Edit", "verify.sh")
        self.assertEqual(code, 2, err)
        code, err = self.tool("Edit", "/home/u/proj/verify.sh")
        self.assertEqual(code, 2, err)
        # 하위 서비스 생성물(settings)은 접미사 보호 유지
        code, err = self.tool("Edit", "services/x/.claude/settings.json")
        self.assertEqual(code, 2, err)


if __name__ == "__main__":
    unittest.main()
