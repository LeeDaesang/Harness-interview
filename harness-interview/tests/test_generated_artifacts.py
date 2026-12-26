"""생성물 실행 검증: 렌더된 프로젝트를 그대로 실행해 확인한다.

기존 테스트가 규칙 변형(훅 우회 패턴, 탭 숨김 조건, 진척율 계산)을
템플릿 치환·함수 단위로 고정한다면, 여기서는 예제 seed로 실제 렌더한
프로젝트의 생성물을 손대지 않고 실행하는 종단 경로만 본다:
재렌더 멱등(.new 미생성 포함), 생성 훅의 차단/허용 쌍,
생성 pm_report.py가 만드는 대시보드 스모크.
"""
import hashlib
import json
import os
os.environ.setdefault("PYTHONIOENCODING", "utf-8")  # Windows cp949 자식 출력 고정
import re
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPTS = os.path.join(ROOT, "scripts")
EXAMPLE_SEED = os.path.join(ROOT, "examples", "harness-seed.example.yaml")


class GeneratedArtifactsTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        # 렌더는 한 번만 하고 테스트마다 복사본으로 격리한다(느린 렌더 반복 방지).
        cls._tmp = tempfile.TemporaryDirectory()
        cls.template = os.path.join(cls._tmp.name, "template")
        os.makedirs(cls.template)
        with open(EXAMPLE_SEED, encoding="utf-8") as f:
            seed_text = f.read()
        seed = os.path.join(cls.template, "harness-seed.yaml")
        with open(seed, "w", encoding="utf-8", newline="\n") as f:
            f.write(seed_text)
        r = subprocess.run(
            [sys.executable, os.path.join(SCRIPTS, "render_harness.py"),
             seed, "--project-dir", cls.template],
            capture_output=True, text=True, encoding="utf-8")
        assert r.returncode == 0, r.stdout + r.stderr

    @classmethod
    def tearDownClass(cls):
        cls._tmp.cleanup()

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.proj = os.path.join(self.tmp.name, "proj")
        shutil.copytree(self.template, self.proj)

    def tearDown(self):
        self.tmp.cleanup()

    def snapshot(self):
        out = {}
        for base, _dirs, files in os.walk(self.proj):
            for name in files:
                path = os.path.join(base, name)
                with open(path, "rb") as fh:
                    out[os.path.relpath(path, self.proj)] = hashlib.sha256(
                        fh.read()).hexdigest()
        return out

    def test_rerender_no_changes_and_no_new_proposals(self):
        before = self.snapshot()
        self.assertFalse([rel for rel in before if rel.endswith(".new")],
                         "첫 렌더부터 .new 제안이 있음")
        # 재기록 여부를 mtime으로 보기 위해 전부 옛 시각으로 되돌린다.
        old = 1_700_000_000
        for rel in before:
            os.utime(os.path.join(self.proj, rel), (old, old))
        seed = os.path.join(self.proj, "harness-seed.yaml")
        r = subprocess.run(
            [sys.executable, os.path.join(SCRIPTS, "render_harness.py"),
             seed, "--project-dir", self.proj],
            capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        after = self.snapshot()
        # 파일 집합·내용 동일, .new 제안 미생성
        self.assertEqual(before, after)
        self.assertFalse([rel for rel in after if rel.endswith(".new")],
                         "재렌더가 .new 제안을 만들었음")
        # 내용 동일 파일은 재기록도 하지 않는다. 단 manifest/policy는
        # 매 렌더 같은 내용으로 다시 쓰이는 현행 동작이라 예외로 둔다.
        rewritten = {
            rel for rel in after
            if os.stat(os.path.join(self.proj, rel)).st_mtime > old}
        self.assertLessEqual(
            rewritten,
            {os.path.join(".harness", "manifest.yaml"),
             os.path.join(".harness", "policy.json")},
            f"재렌더가 재기록한 파일: {sorted(rewritten)}")

    def test_rendered_protect_hook_blocks_env_allows_normal_file(self):
        hook = os.path.join(self.proj, ".claude", "hooks",
                            "protect_paths.py")
        self.assertTrue(os.path.exists(hook), "생성 훅이 없음")

        def call(payload):
            return subprocess.run(
                [sys.executable, hook], input=json.dumps(payload),
                capture_output=True, text=True, encoding="utf-8",
                cwd=self.proj)

        blocked = call({"tool_name": "Read",
                        "tool_input": {"file_path": ".env"}})
        self.assertEqual(blocked.returncode, 2, blocked.stderr)
        self.assertIn("차단", blocked.stderr)
        allowed = call({"tool_name": "Read",
                        "tool_input": {"file_path": "CLAUDE.md"}})
        self.assertEqual(allowed.returncode, 0, allowed.stderr)
        # 셸 경유도 같은 쌍으로 확인한다
        self.assertEqual(call({"tool_name": "Bash", "tool_input": {
            "command": "cat .env"}}).returncode, 2)
        self.assertEqual(call({"tool_name": "Bash", "tool_input": {
            "command": "cat CLAUDE.md"}}).returncode, 0)

    def test_rendered_pm_report_dashboard_smoke(self):
        # 템플릿 치환이 아니라 렌더된 scripts/pm_report.py를 그대로 실행한다.
        with open(os.path.join(self.proj, "spec-seed.yaml"), "w",
                  encoding="utf-8", newline="\n") as f:
            f.write("project: 샘플\n"
                    "requirements:\n"
                    "  - id: REQ-001\n"
                    "    title: 완료 항목\n"
                    "    status: done\n"
                    "  - id: REQ-002\n"
                    "    title: 대기 항목\n"
                    "    status: todo\n")
        script = os.path.join(self.proj, "scripts", "pm_report.py")
        r = subprocess.run(
            [sys.executable, script, "--project-dir", self.proj,
             "--today", "2026-12-26", "--html"],
            capture_output=True, text=True, encoding="utf-8", cwd=self.proj)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        with open(os.path.join(self.proj, "docs", "pm-dashboard.html"),
                  encoding="utf-8") as f:
            body = f.read()
        # 요구사항만 있고 verify/실행/변경 기록이 없으므로
        # 검증·에이전트·변경이력 탭은 버튼·패널 모두 숨겨진다.
        self.assertEqual(re.findall(r'id="tab-([a-z]+)"', body),
                         ["overview", "requirements", "progress", "graph"])
        for key in ("verification", "agents", "changes"):
            self.assertNotIn(f'id="panel-{key}"', body, key)
        overview = body.split('id="panel-overview"', 1)[1].split(
            'id="panel-requirements"', 1)[0]
        # 단계는 렌더된 interview-state.yaml(stage: implementation)에서 온다
        stage = overview.split("현재 진행 단계", 1)[1].split(
            "요구사항 구현 진척율", 1)[0]
        self.assertIn("구현", stage)
        self.assertIn("50.0%", overview)
        self.assertIn("완료 1/구현 2건", overview)
        reqs = body.split('id="panel-requirements"', 1)[1].split(
            'id="panel-progress"', 1)[0]
        self.assertIn("완료 항목", reqs)
        self.assertIn("대기 항목", reqs)


if __name__ == "__main__":
    unittest.main()
