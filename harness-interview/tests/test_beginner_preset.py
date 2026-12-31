"""초보자 프리셋(B안) 회귀 테스트."""
import os
os.environ.setdefault("PYTHONIOENCODING", "utf-8")
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
import _gate  # noqa: E402
import ralph_loop  # noqa: E402


def read(rel):
    with open(os.path.join(ROOT, rel), encoding="utf-8") as fh:
        return " ".join(fh.read().split())


def read_outside(name):
    # 패키지 안(가이드 동봉)을 먼저 보고, 없으면 바깥 산출물을 본다.
    path = os.path.join(ROOT, name)
    if not os.path.exists(path):
        path = os.path.normpath(os.path.join(ROOT, "..", "..", name))
    if not os.path.exists(path):
        return None
    with open(path, encoding="utf-8") as fh:
        return " ".join(fh.read().split())


def beginner_seed():
    return {
        "version": 1,
        "targets": ["claude-code", "codex"],
        "project": {"name": "beginner-demo", "type": "new",
                    "goal": "동네 가게 예약", "risk": "normal"},
        "topology": {"kind": "single", "services": []},
        "stack": {"languages": ["python"], "test_cmd": "python3 -m unittest"},
        "autonomy": {"level": "gated", "bypass_permissions": "forbidden"},
        "permission": {"sandbox": True, "sandbox_auto_allow": False,
                       "deny_paths": [".env", "~/.ssh/**"],
                       "deny_commands": ["rm -rf", "curl"],
                       "network": "ask"},
        "verification": {"verify_script": True, "ci_gate": True,
                         "reviewer": True, "tdd": "recommended",
                         "tdd_confirmed": False},
        "implementation": {"mode": "interactive", "mode_confirmed": False,
                           "ralph_max_iterations": 5,
                           "ralph_max_attempts": 2,
                           "cross_review": "off",
                           "cross_review_confirmed": False,
                           "orchestration": "sequential",
                           "orchestration_confirmed": False},
        "traceability": {"enabled": True},
        "team": {"size": 1, "sharing": "personal"},
        "cost": {"model_policy": "inherit",
                 "verification_model_tier": "inherit",
                 "max_turns": 30,
                 "require_cost_confirmation": True},
        "mcp": {"allowlist": []},
        "memory": {"enabled": True},
        "pr": {"automation": "draft"},
        "pm": {"mode": "basic", "nag_on_start": "summary"},
        "interview": {
            "mode": "easy", "preset": "beginner",
            "interviewer": "에이전트", "approver": "사용자",
            "approved_at": "2026-12-23",
            "approval_evidence": {"type": "git-commit", "ref": "abc1234"},
            "decisions": [
                {"dimension": "permission",
                 "decision": "초보자 프리셋 안전 기본값 승인",
                 "rationale": "비밀 파일과 외부 전송을 승인 없이 허용하지 않는다"},
                {"dimension": "verification",
                 "decision": "완료 검사와 리뷰 유지",
                 "rationale": "초보자 프리셋이어도 완료 기준은 낮추지 않는다"},
            ],
            "risk_acceptance": [], "open_questions": [],
        },
    }


class BeginnerPresetGateTest(unittest.TestCase):
    def test_valid_beginner_preset_passes(self):
        errors, _warnings = _gate.validate_seed_structure(beginner_seed())
        self.assertEqual([], [e for e in errors if "초보자 프리셋" in e])

    def test_beginner_preset_rejects_unsafe_values(self):
        cases = [
            (("interview", "mode"), "expert"),
            (("autonomy", "level"), "auto"),
            (("autonomy", "bypass_permissions"), "disposable-only"),
            (("permission", "sandbox"), False),
            (("permission", "sandbox_auto_allow"), True),
            (("permission", "network"), "allow"),
            (("permission", "deny_paths"), []),
            (("pr", "automation"), "auto-merge"),
            (("pr", "automation"), "ready"),
            (("pm", "mode"), "full"),
            (("cost", "model_policy"), "tiered"),
            (("cost", "verification_model_tier"), "deep"),
            (("cost", "max_turns"), 31),
            (("cost", "require_cost_confirmation"), False),
            (("implementation", "ralph_max_iterations"), 6),
            (("implementation", "ralph_max_attempts"), 3),
            (("implementation", "orchestration"), "external"),
        ]
        for (section, key), value in cases:
            with self.subTest(section=section, key=key, value=value):
                seed = beginner_seed()
                seed[section][key] = value
                errors, _ = _gate.validate_seed_structure(seed)
                self.assertTrue(
                    any("초보자 프리셋" in e for e in errors), errors)

    def test_beginner_preset_requires_caps_present(self):
        for section, key in (("implementation", "ralph_max_iterations"),
                             ("implementation", "ralph_max_attempts"),
                             ("cost", "max_turns"),
                             ("cost", "require_cost_confirmation")):
            seed = beginner_seed()
            del seed[section][key]
            errors, _ = _gate.validate_seed_structure(seed)
            self.assertTrue(any("초보자 프리셋" in e for e in errors),
                            (section, key, errors))

    def test_invalid_preset_value_rejected(self):
        seed = beginner_seed()
        seed["interview"]["preset"] = "pro"
        errors, _ = _gate.validate_seed_structure(seed)
        self.assertTrue(any("interview.preset" in e for e in errors), errors)

    def test_normalize_preset_alias_and_default(self):
        self.assertEqual("none", _gate.normalize_interview_preset({}))
        seed = beginner_seed()
        seed["interview"]["preset"] = "초보자"
        self.assertEqual("beginner",
                         _gate.normalize_interview_preset(seed))

    def test_non_beginner_seed_unaffected(self):
        seed = beginner_seed()
        seed["interview"]["preset"] = "none"
        seed["interview"]["mode"] = "expert"
        seed["pr"]["automation"] = "ready"
        seed["implementation"]["ralph_max_iterations"] = 20
        errors, _ = _gate.validate_seed_structure(seed)
        self.assertEqual([], [e for e in errors if "초보자 프리셋" in e])


class BeginnerCostCapTest(unittest.TestCase):
    def _project(self, tmp):
        with open(os.path.join(tmp, "verify.sh"), "w",
                  encoding="utf-8", newline="\n") as fh:
            fh.write("#!/bin/sh\nexit 0\n")
        with open(os.path.join(tmp, "tasks.yaml"), "w",
                  encoding="utf-8", newline="\n") as fh:
            fh.write("tasks:\n  - {id: T-1, title: 첫 작업, "
                     "status: todo, attempts: 0}\n")
        with open(os.path.join(tmp, "harness-seed.yaml"), "w",
                  encoding="utf-8", newline="\n") as fh:
            fh.write(
                "version: 1\n"
                "interview: {mode: easy, preset: beginner}\n"
                "implementation: {ralph_max_iterations: 5, "
                "ralph_max_attempts: 2}\n"
                "cost: {require_cost_confirmation: true, max_turns: 30}\n")

    def test_ralph_caps_from_seed(self):
        with tempfile.TemporaryDirectory() as tmp:
            self._project(tmp)
            caps = ralph_loop.cost_caps(tmp)
            self.assertEqual(5, caps["max_iterations"])
            self.assertEqual(2, caps["max_attempts"])
            self.assertTrue(caps["require_confirmation"])
            self.assertTrue(caps["beginner"])

    def test_ralph_requires_cost_confirmation_before_agent(self):
        with tempfile.TemporaryDirectory() as tmp:
            self._project(tmp)
            result = subprocess.run(
                [sys.executable,
                 os.path.join(ROOT, "scripts", "ralph_loop.py"),
                 "--project-dir", tmp,
                 "--agent-cmd", sys.executable + " -c pass",
                 "--max-iterations", "20", "--max-attempts", "3"],
                capture_output=True, text=True, encoding="utf-8")
            self.assertEqual(2, result.returncode, result.stdout)
            self.assertIn("비용 확인", result.stdout + result.stderr)
            self.assertIn("--confirm-cost", result.stdout + result.stderr)
            self.assertIn("최대 5회", result.stdout + result.stderr)

    def test_ralph_dry_run_shows_cap_without_confirmation(self):
        with tempfile.TemporaryDirectory() as tmp:
            self._project(tmp)
            result = subprocess.run(
                [sys.executable,
                 os.path.join(ROOT, "scripts", "ralph_loop.py"),
                 "--project-dir", tmp,
                 "--agent-cmd", sys.executable + " -c pass",
                 "--max-iterations", "20", "--max-attempts", "3",
                 "--dry-run"],
                capture_output=True, text=True, encoding="utf-8")
            self.assertEqual(0, result.returncode,
                             result.stdout + result.stderr)
            self.assertIn("비용 상한", result.stdout)
            self.assertIn("최대 5회", result.stdout)


class BeginnerDocsTest(unittest.TestCase):
    def test_skill_easy_questions_glossary_and_preset(self):
        skill = read("SKILL.md")
        # 쉬운 모드 전용 상세는 references/easy-mode.md로 분리됐다.
        # SKILL.md에는 프리셋 핵심과 easy-mode 연결만 남는다.
        for phrase in (
                "초보자 프리셋",
                "interview.preset: beginner",
                "references/easy-mode.md",
                "쉬운 모드/초보자 프리셋이면",
                "전문가 모드에서는 읽지 않아도 된다",
                "아직 정해지지 않은 부분이 있어요",
                "--confirm-cost",
        ):
            self.assertIn(phrase, skill)
        easy = read("references/easy-mode.md")
        for phrase in (
                "쉬운 질문 문안",
                "격리된 공간에서만 실행하게 할까요(샌드박스)",
                "완료 검사를 한 번에 실행하는 파일(verify.sh)",
                "설정 기록(seed)",
                "설정 파일 만들기(render)",
                "점검 도구(doctor)",
                "생성 파일 목록 기록(manifest)",
                "자동 검사 장치(hook)",
                "통과 기준(gate)",
                "추천안 승인 인정 조건",
                "침묵은 승인으로 보지 않는다",
                "위험 수용·자동 머지·승인 증거는 추천안 승인으로 대신할 수 없다",
                "경고 자동 수정 범위",
                "에이전트가 바로 고치는 것",
                "사람이 눌러야 하는 것",
                "--confirm-cost",
        ):
            self.assertIn(phrase, easy)

    def test_choice_folding_documented(self):
        # 디자인 스킬 참고 2종·종류 세부는 상세 UX/전문가 모드에서만
        # 묻고, 간단 UX·쉬운 모드에서는 기본값으로 기록한다.
        for rel in ("SKILL.md", "references/perspective-expansion.md"):
            text = read(rel)
            for phrase in (
                    "선택지 접기",
                    "상세 UX이거나 전문가 모드일 때만 묻는다",
                    "간단 UX이면서 쉬운 모드이면 묻지 않고",
                    "두 스킬 참고는 `auto`",
                    "종류 세부는 생략",
                    "코드 거부가 아니다",
                    "초보자 프리셋은 이보다 강하다",
            ):
                self.assertIn(phrase, text, f"{rel}: {phrase}")

    def test_dimensions_point_to_skill_glossary(self):
        dims = read("references/interview-dimensions.md")
        self.assertIn("쉬운 질문 문안", dims)
        self.assertIn("references/easy-mode.md", dims)
        self.assertIn("초보자 프리셋", dims)

    def test_guide_install_prompt_and_preset(self):
        guide = read_outside("harness-interview-가이드-v0.12.31.html")
        if guide is None:
            self.skipTest("가이드 파일이 패키지 밖에 없음")
        for phrase in ("설치해줘", "초보자 프리셋", "비용 상한",
                       "경고 자동 수정 범위", "추천안 승인"):
            self.assertIn(phrase, guide)



if __name__ == "__main__":
    unittest.main()
