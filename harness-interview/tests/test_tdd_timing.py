"""v0.9.8: TDD 모드 선택 시점을 구현 착수 전으로 이동.

- 하네스 구성 인터뷰 verification 라운드에서 TDD를 묻지 않는다
- 기본값 recommended + tdd_confirmed: false 로 두고, 생성 문서에
  "스펙 확정 후 첫 구현 착수 전 선택 확정" 안내를 남긴다
- 기존 seed에 verification.tdd가 있고 tdd_confirmed가 없으면 확정된
  것으로 보고 다시 묻지 않는다 (안내 문구 없음)
- required의 reviewer FAIL·랄프 강제는 유지, doctor는 일관성만 점검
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


class TestTddConfirmedHelper(unittest.TestCase):
    def test_unconfirmed_when_flag_false(self):
        from _gate import tdd_confirmed
        self.assertFalse(tdd_confirmed(
            {"verification": {"tdd": "recommended", "tdd_confirmed": False}}))

    def test_existing_value_without_flag_is_confirmed(self):
        from _gate import tdd_confirmed
        self.assertTrue(tdd_confirmed({"verification": {"tdd": "required"}}))
        self.assertTrue(tdd_confirmed({"verification": {"tdd": "off"}}))

    def test_missing_tdd_is_unconfirmed(self):
        from _gate import tdd_confirmed
        self.assertFalse(tdd_confirmed({"verification": {}}))
        self.assertFalse(tdd_confirmed({}))

    def test_flag_true_is_confirmed(self):
        from _gate import tdd_confirmed
        self.assertTrue(tdd_confirmed(
            {"verification": {"tdd": "off", "tdd_confirmed": True}}))


class TestDocsTiming(unittest.TestCase):
    def test_skill_no_longer_asks_in_verification_round(self):
        skill = read("SKILL.md")
        self.assertNotIn("TDD 모드는 verification 라운드에서 묻는다", skill)
        self.assertIn("구현 착수 전", skill)
        self.assertIn("tdd_confirmed", skill)

    def test_interview_dimensions_no_tdd_question(self):
        dims = read("references/interview-dimensions.md")
        self.assertNotIn("TDD 모드는 어떻게 할 건가요?", dims)

    def test_init_seed_default_unconfirmed(self):
        init = read("scripts/init_seed.py")
        self.assertIn("tdd_confirmed: false", init)
        self.assertNotIn("인터뷰 verification 라운드에서 선택", init)


class TestRenderNotice(unittest.TestCase):
    def _render(self, seed_text):
        tmp = tempfile.mkdtemp()
        seed = os.path.join(tmp, "harness-seed.yaml")
        with open(seed, "w", encoding="utf-8") as f:
            f.write(seed_text)
        out = os.path.join(tmp, "proj")
        os.makedirs(out)
        r = run("render_harness.py", seed, "--project-dir", out)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        with open(os.path.join(out, "CLAUDE.md"), encoding="utf-8") as f:
            return f.read(), out, seed

    def _example(self):
        return read("examples/harness-seed.example.yaml")

    def test_unconfirmed_seed_renders_ask_notice(self):
        text = self._example()
        if "tdd_confirmed" not in text:
            text = text.replace("  tdd: recommended",
                                "  tdd: recommended\n  tdd_confirmed: false", 1)
        claude, _, _ = self._render(text)
        self.assertIn("구현 착수 전", claude)
        self.assertIn("TDD 모드", claude)
        self.assertIn("tdd_confirmed", claude)

    def test_confirmed_seed_no_ask_notice(self):
        text = self._example().replace(
            "  tdd: recommended", "  tdd: required", 1)
        # tdd_confirmed 줄이 있으면 제거해 구버전 seed 형태를 만든다
        lines = [ln for ln in text.splitlines() if "tdd_confirmed" not in ln]
        claude, _, _ = self._render("\n".join(lines) + "\n")
        self.assertNotIn("tdd_confirmed", claude)
        self.assertIn("TDD 필수", claude)


if __name__ == "__main__":
    unittest.main()


class TestPlanningClarityReqCheck(unittest.TestCase):
    """v0.9.8 추가: 기획 명확성 결정적 검사."""

    def _check(self, seed):
        sys.path.insert(0, SCRIPTS)
        import req_check
        return req_check.check(seed, "none")

    def _base(self, reqs):
        return {"problem": "주문 누락", "users": ["고객"],
                "scope_in": ["주문"], "nonfunctional": ["보안 인증, 데이터 백업"],
                "requirements": reqs}

    def test_planning_missing_required_fields_p1(self):
        findings = self._check(self._base([
            {"id": "REQ-000", "title": "주문 안내 정책",
             "requirement_kind": "planning",
             "acceptance": "문의율 월 10% 이하"},
            {"id": "REQ-001", "title": "주문 API",
             "requirement_kind": "development",
             "acceptance": "201 반환", "scope_out": ["배송 추적"],
             "source_requirements": ["REQ-000"]}]))
        codes = {(f["code"], f["severity"]) for f in findings}
        self.assertIn(("planning-purpose-missing", "P1"), codes)
        self.assertIn(("planning-success-metrics-missing", "P1"), codes)
        self.assertIn(("planning-scope-out-missing", "P1"), codes)

    def test_planning_complete_no_clarity_findings(self):
        findings = self._check(self._base([
            {"id": "REQ-000", "title": "주문 안내 정책",
             "requirement_kind": "planning", "priority": "must",
             "purpose": "주문 상태 문의로 인한 운영 비용을 줄인다",
             "success_metrics": [{"id": "MET-101",
                                  "text": "주문 상태 문의율 월 10% 이하",
                                  "baseline": "현재 월 18%",
                                  "measure": {"owner": "기획",
                                              "when": "출시 후 4주",
                                              "source": "문의 로그 집계"}}],
             "scope_out": ["배송 실시간 추적은 제외"],
             "journey": "주문 완료 → 상태 변경 알림 → 실패 시 재시도",
             "policy_rules": ["본인 주문만 조회"],
             "approver": "운영팀장",
             "acceptance": "문의율 월 10% 이하"},
            {"id": "REQ-001", "title": "주문 API",
             "requirement_kind": "development", "priority": "must",
             "acceptance": "201 반환", "scope_out": ["배송 추적"],
             "exceptions": ["재고 부족 시 409"],
             "source_requirements": ["REQ-000"]}]))
        codes = {f["code"] for f in findings}
        self.assertFalse({c for c in codes if c.startswith("planning-")
                          and c != "planning-without-development"}, codes)
        self.assertNotIn("development-scope-out-missing", codes)

    def test_development_scope_out_missing_p2(self):
        findings = self._check(self._base([
            {"id": "REQ-001", "title": "주문 API",
             "acceptance": "201 반환"}]))
        codes = {(f["code"], f["severity"]) for f in findings}
        self.assertIn(("development-scope-out-missing", "P2"), codes)

    def test_vague_expression_p2(self):
        findings = self._check(self._base([
            {"id": "REQ-000", "title": "주문 안내 정책",
             "requirement_kind": "planning",
             "purpose": "대략 고객 만족도를 높인다",
             "success_metrics": ["일반적으로 문의가 줄어든다"],
             "scope_out": ["배송 추적 제외"],
             "acceptance": "문의율 월 10% 이하"},
            {"id": "REQ-001", "title": "주문 API",
             "acceptance": "201 반환", "scope_out": ["배송"],
             "source_requirements": ["REQ-000"]}]))
        vague = [f for f in findings if f["code"] == "vague-expression"]
        self.assertTrue(vague)
        self.assertTrue(all(f["severity"] == "P2" for f in vague))

    def test_docs_planning_clarity_and_gate(self):
        create = read("references/requirement-create.md")
        for needle in ("기획 명확성 게이트", "purpose", "success_metrics",
                       "scope_out", "대략", "가정으로 넘기지",
                       "수용 기준·제외 범위·예외", "대응"):
            self.assertIn(needle, create)
        grill = read("references/requirement-grill.md")
        for needle in ("기획 명확성 판정", "한 문장", "측정 가능",
                       "제외 범위"):
            self.assertIn(needle, grill)
        skill = read("SKILL.md")
        self.assertIn("스펙 확정 게이트", skill)
