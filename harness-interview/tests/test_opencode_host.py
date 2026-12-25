"""OpenCode 호스트(targets: opencode) 지원.

공식 문서 확인 범위만 생성한다:
- 지침 AGENTS.md, 설정 opencode.json(permission/mcp, V1 형식 — V2가 정규화)
- 스킬 .opencode/skills/<name>/SKILL.md, 에이전트 .opencode/agents/<name>.md
- 플러그인 .opencode/plugins/harness.js (V1 named export + V2 default export)
  tool 실행 전 보호 훅(protect_paths.py) 위임, session.created에서
  잔소리+대시보드 서버 자동 실행(--ensure-server), session.idle에서 Stop verify.
"""
import json
import os
import shutil
os.environ.setdefault("PYTHONIOENCODING", "utf-8")
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPTS = os.path.join(ROOT, "scripts")
EXAMPLE_SEED = os.path.join(ROOT, "examples", "harness-seed.example.yaml")


def find_node():
    """node/bun 실행 파일. 없으면 None (호출자가 skip한다)."""
    for cand in ("node", "bun"):
        found = shutil.which(cand)
        if found:
            return found
    return None


def run(script, *args, cwd=None, input_text=None):
    return subprocess.run(
        [sys.executable, os.path.join(SCRIPTS, script), *args],
        capture_output=True, text=True, encoding="utf-8", cwd=cwd,
        input=input_text)


class OpenCodeHostTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.proj = os.path.join(self.tmp.name, "proj")
        os.makedirs(self.proj)
        with open(EXAMPLE_SEED, encoding="utf-8") as f:
            self.seed_text = f.read()

    def tearDown(self):
        self.tmp.cleanup()

    def seed_with_targets(self, targets_line):
        lines = [l for l in self.seed_text.splitlines()
                 if not l.startswith("targets:")]
        if targets_line:
            lines.insert(1, targets_line)
        return "\n".join(lines) + "\n"

    def render(self, text, proj=None):
        proj = proj or self.proj
        os.makedirs(proj, exist_ok=True)
        seed = os.path.join(proj, "harness-seed.yaml")
        with open(seed, "w", encoding="utf-8", newline="\n") as f:
            f.write(text)
        return run("render_harness.py", seed, "--project-dir", proj)

    def exists(self, rel, proj=None):
        return os.path.exists(os.path.join(proj or self.proj, rel))

    def read_proj(self, rel, proj=None):
        with open(os.path.join(proj or self.proj, rel),
                  encoding="utf-8") as f:
            return f.read()

    def doctor(self, proj=None):
        return run("doctor.py", proj or self.proj)

    def test_opencode_only_render_and_doctor(self):
        r = self.render(self.seed_with_targets("targets: [opencode]"))
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        for rel in ("AGENTS.md", "opencode.json",
                    ".opencode/plugins/harness.js",
                    ".opencode/skills/traceability-check/SKILL.md",
                    ".opencode/agents/reviewer.md",
                    ".opencode/agents/contract-reviewer.md",
                    ".claude/hooks/protect_paths.py"):
            self.assertTrue(self.exists(rel), rel)
        # 다른 호스트 생성물은 만들지 않는다
        for rel in ("CLAUDE.md", ".claude/settings.json",
                    ".codex/config.toml", ".codex/hooks.json",
                    ".agents/skills/traceability-check/SKILL.md",
                    ".mcp.json"):
            self.assertFalse(self.exists(rel), rel)
        agents = self.read_proj("AGENTS.md")
        self.assertIn("OpenCode", agents)
        self.assertIn("opencode.json", agents)
        reviewer = self.read_proj(".opencode/agents/reviewer.md")
        self.assertIn("정의돼 있지 않으면", reviewer)
        self.assertIn(".opencode/skills/harness-interview", reviewer)
        policy = json.loads(self.read_proj(".harness/policy.json"))
        self.assertEqual(policy["targets"], ["opencode"])
        self.assertIsNone(policy["codex"])
        self.assertIsNotNone(policy["opencode"])
        d = self.doctor()
        self.assertEqual(d.returncode, 0, d.stdout + d.stderr)
        self.assertIn("opencode", d.stdout)

    def test_opencode_config_permission_and_mcp(self):
        r = self.render(self.seed_with_targets("targets: [opencode]"))
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        config = json.loads(self.read_proj("opencode.json"))
        self.assertEqual(config["$schema"],
                         "https://opencode.ai/config.json")
        perm = config["permission"]
        # 마지막 매칭 규칙 승리: 광범위 규칙이 먼저, deny가 뒤
        self.assertEqual(list(perm["read"])[0], "*")
        self.assertEqual(perm["read"][".env"], "deny")
        self.assertEqual(perm["edit"][".env"], "deny")
        # O-1: 리터럴 .env만으로는 .env.local·하위 .env가 안 걸린다.
        # OpenCode 패턴은 *가 /를 포함하므로 *.env·*.env.*로 넓힌다.
        for tool in ("read", "edit"):
            self.assertEqual(perm[tool]["*.env"], "deny", tool)
            self.assertEqual(perm[tool]["*.env.*"], "deny", tool)
            # 예시 파일은 보호 훅과 같이 허용하되 deny 뒤에 둔다
            self.assertEqual(perm[tool]["*.env.example"], "allow", tool)
            keys = list(perm[tool])
            self.assertLess(keys.index("*.env.*"),
                            keys.index("*.env.example"), tool)
        # 하네스 상태 파일 편집 차단
        self.assertEqual(perm["edit"]["opencode.json"], "deny")
        self.assertEqual(perm["edit"][".harness/policy.json"], "deny")
        # deny_commands + network=ask
        self.assertEqual(perm["bash"]["rm -rf *"], "deny")
        self.assertEqual(perm["bash"]["curl *"], "deny")
        self.assertEqual(perm["webfetch"], "ask")
        # MCP: context7 로컬 서버 + registry 반영
        mcp = config["mcp"]["context7"]
        self.assertEqual(mcp["type"], "local")
        self.assertEqual(mcp["command"][0], "npx")
        self.assertTrue(any("--registry=" in a for a in mcp["command"]))

    def test_opencode_combined_with_claude_and_codex(self):
        r = self.render(self.seed_with_targets(
            "targets: [claude-code, codex, opencode]"))
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        for rel in ("CLAUDE.md", "AGENTS.md", "opencode.json",
                    ".codex/config.toml", ".opencode/plugins/harness.js"):
            self.assertTrue(self.exists(rel), rel)
        agents = self.read_proj("AGENTS.md")
        self.assertIn("호스트 설정 — Codex", agents)
        self.assertIn("호스트 설정 — OpenCode", agents)
        d = self.doctor()
        self.assertEqual(d.returncode, 0, d.stdout + d.stderr)

    def test_opencode_plugin_hooks_and_server_autostart(self):
        r = self.render(self.seed_with_targets("targets: [opencode]"))
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        plugin = self.read_proj(".opencode/plugins/harness.js")
        # V1 named export + V2 default export(id/setup)
        self.assertIn("export const HarnessPlugin", plugin)
        self.assertIn("export default", plugin)
        self.assertIn("tool.execute.before", plugin)
        self.assertIn("execute.before", plugin)
        self.assertIn("protect_paths.py", plugin)
        # 세션 시작: 잔소리 + 대시보드 서버 자동 실행(주소 출력, 브라우저 없음)
        self.assertIn("session.created", plugin)
        self.assertIn("nag_on_start.py", plugin)
        self.assertIn("--ensure-server", plugin)
        self.assertNotIn("webbrowser", plugin)
        # idle 시 Stop verify
        self.assertIn("session.idle", plugin)
        self.assertIn("stop_verify.sh", plugin)

    def test_opencode_plugin_protect_delegation(self):
        # 플러그인이 실제로 protect_paths.py를 불러 .env 읽기를 막고
        # 일반 파일 읽기는 허용하는지 node로 실행해 확인한다.
        node = find_node()
        if node is None:
            self.skipTest("node/bun 없음 — 플러그인 실행 미검증")
        r = self.render(self.seed_with_targets("targets: [opencode]"))
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        driver = os.path.join(self.tmp.name, "drive.mjs")
        plugin_url = Path(self.proj, ".opencode", "plugins",
                          "harness.js").as_uri()
        with open(driver, "w", encoding="utf-8") as f:
            f.write(
                f"import plugin, {{ HarnessPlugin }} from "
                f"{json.dumps(plugin_url)};\n"
                f"const root = {json.dumps(self.proj)};\n"
                "const hooks = await HarnessPlugin({ directory: root });\n"
                "async function attempt(tool, args) {\n"
                "  try {\n"
                "    await hooks['tool.execute.before']"
                "({ tool }, { args });\n"
                "    return 'allow';\n"
                "  } catch (e) { return 'block:' + e.message; }\n"
                "}\n"
                "console.log(await attempt('read', "
                "{ filePath: '.env' }));\n"
                "console.log(await attempt('read', "
                "{ filePath: 'src/app.py' }));\n"
                "console.log(await attempt('bash', "
                "{ command: 'cat .env' }));\n"
                "console.log(await attempt('edit', "
                "{ filePath: 'opencode.json' }));\n"
                "console.log(typeof plugin.setup, plugin.id);\n")
        out = subprocess.run([node, driver], capture_output=True,
                             text=True, encoding="utf-8",
                             cwd=self.proj, timeout=60)
        self.assertEqual(out.returncode, 0, out.stdout + out.stderr)
        lines = out.stdout.strip().splitlines()
        self.assertTrue(lines[0].startswith("block"), lines)
        self.assertEqual(lines[1], "allow", lines)
        self.assertTrue(lines[2].startswith("block"), lines)
        self.assertTrue(lines[3].startswith("block"), lines)
        self.assertEqual(lines[4], "function harness", lines)

    def test_opencode_existing_config_not_overwritten(self):
        with open(os.path.join(self.proj, "opencode.json"), "w",
                  encoding="utf-8") as f:
            f.write('{"$schema": "https://opencode.ai/config.json",'
                    ' "model": "custom/model"}\n')
        r = self.render(self.seed_with_targets("targets: [opencode]"))
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("custom/model", self.read_proj("opencode.json"))
        self.assertTrue(self.exists("opencode.json.new"))
        self.assertIn("permission",
                      self.read_proj("opencode.json.new"))

    def test_opencode_invalid_target_rejected(self):
        r = self.render(self.seed_with_targets("targets: [opencode, "
                                              "opencode]"))
        self.assertNotEqual(r.returncode, 0, r.stdout + r.stderr)

    def test_opencode_doctor_tamper_and_residual(self):
        r = self.render(self.seed_with_targets("targets: [opencode]"))
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        config = json.loads(self.read_proj("opencode.json"))
        config["permission"]["read"][".env"] = "allow"
        with open(os.path.join(self.proj, "opencode.json"), "w",
                  encoding="utf-8") as f:
            json.dump(config, f)
        d = self.doctor()
        self.assertNotEqual(d.returncode, 0, d.stdout + d.stderr)
        self.assertIn("opencode.json", d.stdout + d.stderr)

    def test_opencode_docs_mentioned(self):
        skill = Path(ROOT, "SKILL.md").read_text(encoding="utf-8")
        self.assertIn("opencode", skill)
        self.assertIn(".opencode/plugins/harness.js", skill)
        schema = Path(ROOT, "references",
                      "harness-seed-schema.md").read_text(
                          encoding="utf-8")
        self.assertIn("opencode", schema)
        rules = Path(ROOT, "references",
                     "generation-rules.md").read_text(encoding="utf-8")
        self.assertIn("opencode.json", rules)



class FindNodeTest(unittest.TestCase):
    """T-1: node/bun이 없으면 error가 아니라 skip으로 이어져야 한다."""

    def test_missing_node_and_bun_returns_none(self):
        import unittest.mock as mock
        with mock.patch.object(shutil, "which", return_value=None):
            self.assertIsNone(find_node())

    def test_bun_only_is_found(self):
        import unittest.mock as mock
        with mock.patch.object(
                shutil, "which",
                side_effect=lambda c: "/usr/bin/bun" if c == "bun" else None):
            self.assertEqual(find_node(), "/usr/bin/bun")


if __name__ == "__main__":
    unittest.main()
