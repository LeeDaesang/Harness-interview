"""v0.10.0 추가: 오케스트레이션 지금 반영분.

- 스펙 확정 게이트에서 오케스트레이션 방식(sequential 선권고/external/off)을
  묻고 seed implementation.orchestration + orchestration_confirmed에 기록.
- references/orchestration.md 가이드: 작업 패킷 필드, 병렬 가능 판정,
  lane manifest, fan-in 순차 통합, bounded verify-fix, 외부 연동 계약.
- 순차 랄프 빈틈 3건: depends_on ready-set 스케줄링(+priority 정렬),
  blocked 시 독립 작업 계속, 실패 피드백 다음 시도 주입.
- 병렬 레인·worktree 직접 구현, 스웜, best-of-N 상시, 자동 merge는 없음.
"""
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


class TestNormalizeOrchestration(unittest.TestCase):
    def test_default_sequential_unconfirmed(self):
        from _gate import normalize_implementation, orchestration_confirmed
        impl = normalize_implementation({})
        self.assertEqual(impl["orchestration"], "sequential")
        self.assertFalse(impl["orchestration_confirmed"])
        self.assertFalse(orchestration_confirmed({}))

    def test_explicit_value_without_flag_is_confirmed(self):
        from _gate import normalize_implementation, orchestration_confirmed
        seed = {"implementation": {"orchestration": "external"}}
        self.assertTrue(orchestration_confirmed(seed))
        self.assertEqual(
            normalize_implementation(seed)["orchestration"], "external")

    def test_flag_false_is_unconfirmed(self):
        from _gate import orchestration_confirmed
        self.assertFalse(orchestration_confirmed(
            {"implementation": {"orchestration": "sequential",
                                "orchestration_confirmed": False}}))
        self.assertTrue(orchestration_confirmed(
            {"implementation": {"orchestration": "off",
                                "orchestration_confirmed": True}}))

    def test_invalid_value_defensive_default_and_validation(self):
        from _gate import normalize_implementation, validate_seed_structure
        impl = normalize_implementation(
            {"implementation": {"orchestration": "swarm"}})
        self.assertEqual(impl["orchestration"], "sequential")
        seed = {"project": {"name": "x"}, "topology": {"kind": "single"},
                "autonomy": {"level": "ask"},
                "implementation": {"orchestration": "swarm",
                                   "orchestration_confirmed": "yes"}}
        errors, _ = validate_seed_structure(seed)
        self.assertTrue([e for e in errors if "orchestration" in e])


class TestOrchestrationGuide(unittest.TestCase):
    def test_guide_exists_with_required_sections(self):
        guide = read("references/orchestration.md")
        for needle in ("owned_paths", "interface_contract", "merge_order",
                       "병렬 가능 판정", "lane manifest", "fan-in",
                       "bounded verify-fix", "spec-seed", "tasks.yaml",
                       "토큰", "자동 merge"):
            self.assertIn(needle, guide)

    def test_skill_and_schema_document_gate_choice(self):
        for rel in ("SKILL.md", "references/harness-seed-schema.md",
                    "references/spec-interview.md"):
            body = read(rel)
            self.assertIn("orchestration", body, rel)
            self.assertIn("sequential", body, rel)

    def test_init_seed_has_orchestration_default(self):
        body = read("scripts/init_seed.py")
        self.assertIn("orchestration: sequential", body)
        self.assertIn("orchestration_confirmed: false", body)


class TestRenderOrchestration(unittest.TestCase):
    def _render(self, extra):
        tmp = tempfile.mkdtemp()
        text = read("examples/harness-seed.example.yaml")
        lines = [ln for ln in text.splitlines()
                 if "orchestration" not in ln]
        out = []
        for ln in lines:
            out.append(ln)
            if ln.startswith("  cross_review_confirmed:"):
                out.extend(extra.rstrip("\n").splitlines())
        seed = os.path.join(tmp, "harness-seed.yaml")
        with open(seed, "w", encoding="utf-8") as f:
            f.write("\n".join(out) + "\n")
        proj = os.path.join(tmp, "proj")
        os.makedirs(proj)
        r = run("render_harness.py", seed, "--project-dir", proj)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        docs = {}
        for rel in ("CLAUDE.md", "AGENTS.md",
                    os.path.join(".harness", "policy.json")):
            with open(os.path.join(proj, rel), encoding="utf-8") as f:
                docs[rel] = f.read()
        return docs

    def test_unconfirmed_asks_at_gate_with_token_notice(self):
        docs = self._render(
            "  orchestration: sequential\n"
            "  orchestration_confirmed: false\n")
        self.assertIn("오케스트레이션 방식 선택", docs["CLAUDE.md"])
        self.assertIn("토큰", docs["CLAUDE.md"])
        self.assertIn('"orchestration": "sequential"',
                      docs[os.path.join(".harness", "policy.json")])

    def test_confirmed_external_no_ask_notice(self):
        docs = self._render(
            "  orchestration: external\n"
            "  orchestration_confirmed: true\n")
        self.assertNotIn("오케스트레이션 방식 선택", docs["CLAUDE.md"])
        self.assertIn("외부 오케스트레이터", docs["CLAUDE.md"])
        self.assertIn("spec-seed", docs["CLAUDE.md"])


class RalphProject(unittest.TestCase):
    def make(self, tasks_yaml, verify_body="#!/bin/bash\nexit 0\n",
             agent_body="print('done')\n"):
        tmp = tempfile.mkdtemp()
        proj = os.path.join(tmp, "proj")
        os.makedirs(proj)
        with open(os.path.join(proj, "verify.sh"), "w",
                  encoding="utf-8") as f:
            f.write(verify_body)
        with open(os.path.join(proj, "tasks.yaml"), "w",
                  encoding="utf-8") as f:
            f.write(tasks_yaml)
        with open(os.path.join(proj, "fake_agent.py"), "w",
                  encoding="utf-8") as f:
            f.write(agent_body)
        return proj

    def ralph(self, proj, *extra):
        return run("ralph_loop.py", "--project-dir", proj,
                   "--agent-cmd", f"{sys.executable} fake_agent.py",
                   *extra)

    def tasks_text(self, proj):
        with open(os.path.join(proj, "tasks.yaml"), encoding="utf-8") as f:
            return f.read()


class TestRalphReadySet(RalphProject):
    def test_depends_on_order_and_priority(self):
        # REQ-002가 먼저 적혀 있어도 선행 REQ-001이 먼저, ready 중에서는
        # priority must가 could보다 먼저 실행된다
        proj = self.make(
            "tasks:\n"
            "  - id: REQ-002\n    title: \"후행\"\n    status: todo\n"
            "    priority: must\n    depends_on: [REQ-001]\n"
            "    attempts: 0\n"
            "  - id: REQ-003\n    title: \"낮은 우선순위\"\n"
            "    status: todo\n    priority: could\n    attempts: 0\n"
            "  - id: REQ-001\n    title: \"선행\"\n    status: todo\n"
            "    priority: must\n    attempts: 0\n")
        r = self.ralph(proj, "--max-iterations", "1")
        self.assertIn("반복 1: REQ-001", r.stdout)

    def test_waiting_on_unfinished_dependency_ends(self):
        proj = self.make(
            "tasks:\n"
            "  - id: REQ-001\n    title: \"진행 중\"\n"
            "    status: in-progress\n    attempts: 0\n"
            "  - id: REQ-002\n    title: \"후행\"\n    status: todo\n"
            "    depends_on: [REQ-001]\n    attempts: 0\n")
        r = self.ralph(proj)
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertIn("REQ-002", r.stdout)
        self.assertIn("status: todo", self.tasks_text(proj))


class TestRalphBlockedContinues(RalphProject):
    def test_blocked_task_does_not_stop_independent(self):
        # verify는 REQ-001 시도에서만 실패하게: 에이전트가 표식을 남기면
        # verify가 그 표식을 보고 실패한다. REQ-002는 표식 없이 통과.
        proj = self.make(
            "tasks:\n"
            "  - id: REQ-001\n    title: \"막히는 작업\"\n"
            "    status: todo\n    priority: must\n    attempts: 0\n"
            "  - id: REQ-002\n    title: \"독립 작업\"\n"
            "    status: todo\n    priority: must\n    attempts: 0\n",
            verify_body=("#!/bin/bash\n"
                         "if [ -f fail-marker ]; then exit 1; fi\n"
                         "exit 0\n"),
            agent_body=(
                "import sys\n"
                "prompt = sys.stdin.read()\n"
                "if 'REQ-001' in prompt:\n"
                "    open('fail-marker', 'w', encoding='utf-8').write('x')\n"
                "else:\n"
                "    import os\n"
                "    if os.path.exists('fail-marker'):\n"
                "        os.unlink('fail-marker')\n"
                "print('done')\n"))
        r = self.ralph(proj, "--max-attempts", "1")
        text = self.tasks_text(proj)
        self.assertIn('status: "blocked"', text)
        self.assertIn('status: "done"', text)  # REQ-002 완료
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)


class TestRalphFailureFeedback(RalphProject):
    def test_failure_feedback_injected_next_attempt(self):
        proj = self.make(
            "tasks:\n"
            "  - id: REQ-001\n    title: \"재시도 작업\"\n"
            "    status: todo\n    attempts: 0\n",
            verify_body=("#!/bin/bash\n"
                         "if [ -f verify-count ]; then exit 0; fi\n"
                         "touch verify-count\n"
                         "echo 'VERIFY-FAIL-MARKER assertion broke'\n"
                         "exit 1\n"),
            agent_body=(
                "import sys\n"
                "prompt = sys.stdin.read()\n"
                "with open('prompts.log', 'a', encoding='utf-8') as f:\n"
                "    f.write(prompt + '\\n---PROMPT-END---\\n')\n"
                "print('done')\n"))
        r = self.ralph(proj, "--max-attempts", "3")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        with open(os.path.join(proj, "prompts.log"), encoding="utf-8") as f:
            prompts = f.read().split("---PROMPT-END---")
        self.assertGreaterEqual(len(prompts), 2)
        self.assertNotIn("이전 시도 실패 피드백", prompts[0])
        self.assertIn("이전 시도 실패 피드백", prompts[1])
        self.assertIn("VERIFY-FAIL-MARKER", prompts[1])


if __name__ == "__main__":
    unittest.main()
