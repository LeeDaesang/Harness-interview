"""v0.10.0 외부 리뷰 반영 — render_harness 담당분 회귀 테스트.

1. 재렌더 interview-state.yaml에 mode 기록 (.new 적용 시에도 유지)
2. Bash 재귀 grep/rg의 .env 노출 차단 (Grep 도구와 대칭)
3. network ask/deny에 전송 명령(curl/wget/nc/scp/rsync 등) 반영
4. Grep 도구 과차단 완화 (glob/type가 보호 파일을 확실히 제외하면 허용)
5. arithmetic eval **·<< DoS 상한
6. CLAUDE.md/AGENTS.md 미확정 게이트 안내 중복 축소

보호 훅은 생성 템플릿 문자열이므로 렌더 결과(protect_paths.py)를
실행해 판정한다.
"""
import copy
import json
import os
os.environ.setdefault("PYTHONIOENCODING", "utf-8")
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPTS = os.path.join(ROOT, "scripts")
sys.path.insert(0, SCRIPTS)

import render_harness as rh  # noqa: E402
from _gate import load_seed  # noqa: E402

EXAMPLE = os.path.join(ROOT, "examples", "harness-seed.example.yaml")
TRANSFER = ("curl", "wget", "nc", "scp", "rsync")


def example_seed(**permission_overrides):
    seed = copy.deepcopy(load_seed(EXAMPLE))
    seed.setdefault("permission", {}).update(permission_overrides)
    return seed


def write(path, text):
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(text)


class InterviewStateModeTest(unittest.TestCase):
    def test_plan_state_records_normalized_mode(self):
        seed = example_seed()
        seed["interview"]["mode"] = "전문가"
        files = rh.plan(seed, [])
        self.assertIn("mode: expert", files[".harness/interview-state.yaml"])

    def test_plan_state_defaults_easy(self):
        seed = example_seed()
        seed["interview"].pop("mode", None)
        files = rh.plan(seed, [])
        self.assertIn("mode: easy", files[".harness/interview-state.yaml"])

    def test_rerender_new_proposal_keeps_mode(self):
        with open(EXAMPLE, encoding="utf-8") as fh:
            seed_text = fh.read()
        with tempfile.TemporaryDirectory() as td:
            proj = os.path.join(td, "proj")
            os.makedirs(proj)
            seed_path = os.path.join(td, "harness-seed.yaml")

            def render(text):
                write(seed_path, text)
                return subprocess.run(
                    [sys.executable,
                     os.path.join(SCRIPTS, "render_harness.py"),
                     seed_path, "--project-dir", proj],
                    capture_output=True, text=True, encoding="utf-8")

            r = render(seed_text.replace("mode: easy", "mode: expert"))
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            state_path = os.path.join(proj, ".harness", "interview-state.yaml")
            with open(state_path, encoding="utf-8") as fh:
                self.assertIn("mode: expert", fh.read())
            # 모드를 바꿔 재렌더하면 이전 생성물은 직접 갱신되고
            # mode도 새 값으로 유지된다.
            r = render(seed_text)
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            with open(state_path, encoding="utf-8") as fh:
                self.assertIn("mode: easy", fh.read())
            # 사용자가 고친 파일은 .new 제안으로 온다. .new 적용
            # (원본 교체) 후에도 mode가 유지된다.
            with open(state_path, "a", encoding="utf-8") as fh:
                fh.write("# 사용자 메모\n")
            r = render(seed_text.replace("mode: easy", "mode: expert"))
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            new_path = state_path + ".new"
            self.assertTrue(os.path.exists(new_path),
                            "재렌더 .new 제안이 없음: " + r.stdout)
            shutil.copyfile(new_path, state_path)
            with open(state_path, encoding="utf-8") as fh:
                self.assertIn("mode: expert", fh.read())


class HookCase(unittest.TestCase):
    """렌더된 protect_paths.py를 실제 프로젝트 폴더에서 실행한다."""

    network = "ask"

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.proj = self.tmp.name
        write(os.path.join(self.proj, ".env"), "SECRET=1\n")
        write(os.path.join(self.proj, ".env.example"), "SECRET=\n")
        write(os.path.join(self.proj, "src", "main.py"), "x = 1\n")
        write(os.path.join(self.proj, "sub", ".env.local"), "SECRET=2\n")
        write(os.path.join(self.proj, "secrets", "key.pem"), "KEY\n")
        seed = {"permission": {
            "deny_paths": [".env", "~/.ssh/**", "secrets/**"],
            "deny_commands": ["rm -rf"],
            "network": self.network,
        }}
        self.hook_path = os.path.join(self.proj, "protect_paths.py")
        write(self.hook_path, rh.render_protect_paths(seed))

    def tearDown(self):
        self.tmp.cleanup()

    def hook(self, payload):
        return subprocess.run(
            [sys.executable, self.hook_path], input=json.dumps(payload),
            capture_output=True, text=True, encoding="utf-8",
            cwd=self.proj)

    def bash(self, command):
        return self.hook({"tool_name": "Bash",
                          "tool_input": {"command": command}})

    def assertBlocked(self, result, label):
        self.assertEqual(result.returncode, 2,
                         (label, result.stdout, result.stderr))

    def assertAllowed(self, result, label):
        self.assertEqual(result.returncode, 0,
                         (label, result.stdout, result.stderr))


class BashRecursiveSearchTest(HookCase):
    def test_recursive_grep_rg_blocked_when_scope_has_secret(self):
        for cmd in (
                "grep -r SECRET .",
                "grep -R SECRET .",
                "grep --recursive SECRET .",
                "grep -rn SECRET",
                "grep -r SECRET sub",
                "grep -d recurse SECRET .",
                "grep -e SECRET -r .",
                "grep -r SECRET . --include='*.env*'",
                "grep -r --exclude='.env*' SECRET .",  # secrets/가 남음
                "rg SECRET",
                "rg SECRET .",
                "rg SECRET sub",
                "rg -e SECRET .",
                "rg -g '*.env*' SECRET .",
                "rg -r X SECRET .",
                "sudo grep -r SECRET .",
                "bash -c 'grep -r SECRET .'",
                "grep -r SECRET $UNKNOWN_DIR",
        ):
            self.assertBlocked(self.bash(cmd), cmd)

    def test_recursive_search_allowed_cases(self):
        for cmd in (
                "grep -r SECRET src",
                "rg SECRET src",
                "grep SECRET src/main.py",
                "grep SECRET .env.example",
                "grep -r SECRET .env.example",
                "rg SECRET .env.example",
                "grep -r --include='*.py' SECRET .",
                "rg -g '*.py' SECRET .",
                "grep -r --exclude='.env*' --exclude-dir=secrets SECRET .",
                "rg -g '!.env*' -g '!secrets/**' SECRET .",
                "grep SECRET .",  # 재귀 아님: 디렉터리는 읽지 않는다
                "grep -rn SECRET src --include='*.py'",
                "rg -r X SECRET src",
                "echo 'grep -r SECRET .'",
        ):
            self.assertAllowed(self.bash(cmd), cmd)


class GrepToolScopeTest(HookCase):
    def grep_tool(self, **args):
        args.setdefault("pattern", "SECRET")
        return self.hook({"tool_name": "Grep", "tool_input": args})

    def test_grep_tool_blocked_cases(self):
        for args in (
                {},                                  # 루트 재귀, .env 있음
                {"path": "."},
                {"path": "sub"},
                {"path": ".", "glob": "*"},
                {"path": ".", "glob": "*.env*"},
                {"path": ".", "glob": "**"},
                {"path": ".", "glob": "[a-z]*.py"},  # 애매하면 fail-closed
                {"path": ".", "type": "no-such-type"},
                {"path": ".env"},
        ):
            self.assertBlocked(self.grep_tool(**args), args)

    def test_grep_tool_definite_exclusion_allowed(self):
        for args in (
                {"path": "src"},
                {"path": ".", "glob": "*.py"},
                {"path": ".", "glob": "**/*.py"},
                {"path": ".", "glob": "*.{py,md}"},
                {"path": ".", "glob": "src/**/*.py"},
                {"path": ".", "glob": ".env.example"},
                {"path": ".", "type": "py"},
                {"path": ".env.example"},
                {"path": "src/main.py"},
        ):
            self.assertAllowed(self.grep_tool(**args), args)


class NetworkPolicyTest(unittest.TestCase):
    def settings(self, network, deny_commands=("rm -rf",)):
        seed = example_seed(network=network,
                            deny_commands=list(deny_commands))
        return rh.render_settings(seed)["permissions"]

    def test_ask_includes_transfer_commands(self):
        perm = self.settings("ask")
        for tool in ("WebFetch", "WebSearch"):
            self.assertIn(tool, perm["ask"])
        for cmd in TRANSFER:
            self.assertIn("Bash(%s:*)" % cmd, perm["ask"])
            self.assertNotIn("Bash(%s:*)" % cmd, perm.get("deny") or [])
            self.assertNotIn("Bash(%s:*)" % cmd, perm.get("allow") or [])

    def test_ask_does_not_duplicate_deny_commands(self):
        perm = self.settings("ask", deny_commands=("rm -rf", "curl"))
        self.assertIn("Bash(curl:*)", perm["deny"])
        self.assertNotIn("Bash(curl:*)", perm["ask"])
        self.assertIn("Bash(wget:*)", perm["ask"])

    def test_deny_includes_transfer_commands(self):
        perm = self.settings("deny")
        for tool in ("WebFetch", "WebSearch"):
            self.assertIn(tool, perm["deny"])
        for cmd in TRANSFER:
            self.assertIn("Bash(%s:*)" % cmd, perm["deny"])
        self.assertNotIn("ask", perm)

    def test_allow_unchanged(self):
        perm = self.settings("allow")
        self.assertEqual(perm["allow"], ["WebFetch", "WebSearch"])
        for cmd in TRANSFER:
            self.assertNotIn("Bash(%s:*)" % cmd, perm.get("deny") or [])

    def test_merge_moves_transfer_entries_to_policy_bucket(self):
        existing = {"permissions": {
            "allow": ["Bash(curl:*)", "Bash(ls)"],
            "ask": ["Bash(wget:*)"],
        }}
        generated = rh.render_settings(
            example_seed(network="deny", deny_commands=["rm -rf"]))
        merged, _conflicts = rh.merge_settings(existing, generated)
        perm = merged["permissions"]
        self.assertEqual(perm["allow"], ["Bash(ls)"])
        self.assertNotIn("Bash(wget:*)", perm.get("ask") or [])
        self.assertIn("Bash(curl:*)", perm["deny"])
        self.assertIn("Bash(wget:*)", perm["deny"])

    def test_generated_wording_matches_policy(self):
        for network, phrases in (
                ("ask", ("ask", "curl", "wget", "전송 명령")),
                ("deny", ("deny", "curl", "보호 훅")),
                ("allow", ("allow",))):
            seed = example_seed(network=network, deny_commands=["rm -rf"])
            body = rh.render_instruction_body(seed, [])
            for phrase in phrases:
                self.assertIn(phrase, body, (network, phrase))
            guardrails = "\n".join(rh.build_guardrails(seed))
            self.assertIn(network, guardrails)


class NetworkHookDenyTest(HookCase):
    network = "deny"

    def test_hook_blocks_transfer_commands_when_deny(self):
        for cmd in ("curl https://example.com", "wget https://example.com",
                    "nc example.com 80", "scp a host:b",
                    "rsync -a src/ host:dst/", "ssh host true",
                    "sudo curl https://example.com",
                    "bash -c 'wget https://example.com'"):
            self.assertBlocked(self.bash(cmd), cmd)
        self.assertAllowed(self.bash("ls src"), "ls src")


class NetworkHookAskAllowTest(HookCase):
    network = "ask"

    def test_hook_does_not_block_transfer_when_ask(self):
        # ask는 settings ask 규칙이 담당하고 훅은 차단하지 않는다.
        self.assertAllowed(self.bash("curl https://example.com"), "curl ask")


class ArithmeticDosTest(unittest.TestCase):
    def test_exponent_and_shift_not_evaluated(self):
        for expr in ("((9**9**9))", "((1<<100000000))", "((2**1000000))"):
            code = ("import sys; sys.path.insert(0, %r);"
                    "import render_harness as rh;"
                    "print(rh._vacuous_cmd(%r))" % (SCRIPTS, expr))
            try:
                r = subprocess.run([sys.executable, "-c", code],
                                   capture_output=True, text=True,
                                   encoding="utf-8", timeout=10)
            except subprocess.TimeoutExpired:
                self.fail("arithmetic eval DoS: %s" % expr)
            self.assertEqual(r.returncode, 0, r.stderr)
            # 평가를 포기한 식은 공허(항상 성공)로 단정하지 않는다.
            self.assertEqual(r.stdout.strip(), "False", expr)

    def test_long_expression_capped(self):
        expr = "((" + "*".join(["99"] * 500) + "))"
        self.assertFalse(rh._vacuous_cmd(expr))

    def test_normal_arithmetic_still_evaluated(self):
        self.assertTrue(rh._vacuous_cmd("((1 + 1))"))
        self.assertFalse(rh._vacuous_cmd("((1 - 1))"))
        self.assertTrue(rh._vacuous_cmd("((2 > 1))"))


class UnconfirmedNoticeDedupTest(unittest.TestCase):
    def test_notice_appears_once_per_instruction_file(self):
        seed = example_seed()  # 예제는 TDD/구현/교차/오케스트레이션 미확정
        files = rh.plan(seed, [])
        for rel in ("CLAUDE.md", "AGENTS.md"):
            body = files[rel]
            for notice in (rh.TDD_ASK_NOTICE, rh.IMPLEMENTATION_ASK_NOTICE,
                           rh.CROSS_REVIEW_ASK_NOTICE,
                           rh.ORCHESTRATION_ASK_NOTICE):
                self.assertEqual(body.count(notice), 1,
                                 (rel, notice[:30]))
            # 두 번째 자리(검증 절)는 요약·참조로 남는다.
            self.assertIn("TDD 모드 미확정", body)
            self.assertIn("가드레일", body)


if __name__ == "__main__":
    unittest.main()
