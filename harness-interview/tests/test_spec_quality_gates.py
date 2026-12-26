"""스펙 품질 게이트: UX 답변 내용·제안 기준·측정 우회 차단.

- 간단/상세 UX를 골랐으면 화면 흐름·상태 화면·기기 대응(상세는
  접근성까지) 답변이 design 기록 ux_answers나 연결 요구사항에
  실제로 있어야 한다. 기록만 있고 내용 없으면 P1.
- 제안(origin: proposed) 성공 기준은 todo SRS에서는 P2지만,
  구현 중(in-progress/in-review/done) SRS에서는 P1이다.
- SRS- 번호인데 RFP 연결(covers)이 없으면 성공 목표·기준 누락 P1
  (구형 REQ- 미연결은 P2 호환 유지).
- 측정 불가 기준 문장은 자유 텍스트 verification으로 우회할 수 없다.
"""
import importlib.util
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPTS = os.path.join(ROOT, "scripts")
sys.path.insert(0, SCRIPTS)


def load(name):
    spec = importlib.util.spec_from_file_location(
        name, os.path.join(SCRIPTS, name + ".py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def read(rel):
    with open(os.path.join(ROOT, rel), encoding="utf-8") as fh:
        return fh.read()


def codes(findings, severity=None):
    return {f["code"] for f in findings
            if severity is None or f["severity"] == severity}


def srs(rid="SRS-001", **over):
    req = {"id": rid, "title": "주문 목록 화면", "priority": "must",
           "requirement_kind": "development", "owner": "alice",
           "status": "todo", "covers": ["RFP-001"],
           "modules": ["order"], "scope_out": ["배송 추적 제외"],
           "success_goal": "주문 상태를 한 화면에서 확인하게 한다",
           "success_criteria": [
               {"id": "SC-001", "text": "주문 목록 조회 성공률 99% 이상",
                "verification": ["TEST-001"], "origin": "user"}],
           "exceptions": [{"id": "EXC-001", "text": "없는 주문은 404"}],
           "tests": [{"id": "TEST-001", "path": "tests/test_order.py"}],
           "acceptance": [{"id": "AC-001", "format": "checklist",
                           "checklist": ["본인 주문 조회 시 200 반환"],
                           "verifies": ["EXC-001"],
                           "verification": ["TEST-001"]}]}
    req.update(over)
    return req


def rfp():
    return {"id": "RFP-001", "title": "주문 상태 안내",
            "requirement_kind": "planning", "priority": "must",
            "purpose": "주문 상태 문의로 인한 운영 비용을 줄인다",
            "success_metrics": [{"id": "MET-001",
                                 "text": "주문 상태 문의율 월 10% 이하",
                                 "baseline": "현재 월 18%",
                                 "measure": {"owner": "기획",
                                             "when": "출시 후 4주",
                                             "source": "문의 로그 집계"}}],
            "scope_out": ["배송 실시간 추적 제외"],
            "approver": "운영팀장",
            "acceptance": [{"id": "AC-101", "format": "checklist",
                            "checklist": ["문의율 월 10% 이하"],
                            "verifies": ["MET-001"],
                            "verification": ["TEST-101"]}],
            "tests": [{"id": "TEST-101", "path": "tests/test_rfp.py"}]}


def seed(reqs=None, design=None, depth="simple"):
    base = {"problem": "주문 문의가 많다", "users": ["고객"],
            "scope_in": ["주문 조회"], "scope_out": ["배송 추적"],
            "product_direction": {"form": "web",
                                  "architecture": "modular-monolith",
                                  "rationale": "브라우저 접점"},
            "decisions": [{"id": "DEC-001", "topic": "제품 방향",
                           "options": ["web", "api"], "decision": "web",
                           "rationale": "브라우저 접점",
                           "decided_by": "product-owner"}],
            "interview": {"ux_depth": depth},
            "requirements": reqs if reqs is not None else [rfp(), srs()]}
    if design is not None:
        base["perspective_reviews"] = [design]
    return base


ANSWERS = {"flow": "목록에서 주문을 눌러 상세로 이동하고 뒤로 가면 "
                   "목록 위치가 유지된다",
           "states": "빈 화면은 안내 문구, 오류는 재시도 버튼, "
                     "로딩은 스켈레톤, 권한 없음은 존재를 숨긴다",
           "device": "모바일 360px부터 데스크톱까지 반응형으로 "
                     "한 열/두 열 전환"}


class UxCoverageTest(unittest.TestCase):
    def setUp(self):
        self.req_check = load("req_check")

    def test_simple_ux_empty_content_is_p1(self):
        s = seed(design={"perspective": "design", "status": "reviewed",
                         "depth": "simple", "requirements": []})
        findings = self.req_check.check(s, "none")
        self.assertIn("ux-coverage-missing", codes(findings, "P1"))

    def test_ux_answers_satisfy_coverage(self):
        s = seed(design={"perspective": "design", "status": "reviewed",
                         "depth": "simple", "requirements": ["SRS-001"],
                         "ux_answers": ANSWERS})
        findings = self.req_check.check(s, "none")
        self.assertNotIn("ux-coverage-missing", codes(findings))
        self.assertNotIn("perspective-review-format", codes(findings))

    def test_linked_requirements_cover_topics(self):
        req = srs(title="주문 화면 흐름과 상태 화면",
                  acceptance=[{"id": "AC-001", "format": "checklist",
                               "checklist": [
                                   "목록에서 상세로 이동하는 화면 흐름",
                                   "빈 화면·오류·로딩 상태 화면 표시",
                                   "모바일 반응형 기기 대응"],
                               "verifies": ["EXC-001"],
                               "verification": ["TEST-001"]}])
        s = seed(reqs=[rfp(), req],
                 design={"perspective": "design", "status": "reviewed",
                         "depth": "simple", "requirements": ["SRS-001"]})
        self.assertNotIn("ux-coverage-missing",
                         codes(self.req_check.check(s, "none")))

    def test_detailed_requires_accessibility(self):
        s = seed(depth="detailed",
                 design={"perspective": "design", "status": "reviewed",
                         "depth": "detailed",
                         "requirements": ["SRS-001"],
                         "ux_answers": ANSWERS})
        self.assertIn("ux-coverage-missing",
                      codes(self.req_check.check(s, "none"), "P1"))
        answers = dict(ANSWERS,
                       accessibility="키보드만으로 전체 흐름 조작, "
                                     "명도 대비 4.5:1 이상")
        s["perspective_reviews"][0]["ux_answers"] = answers
        self.assertNotIn("ux-coverage-missing",
                         codes(self.req_check.check(s, "none")))

    def test_legacy_reviewed_without_depth_not_blocked(self):
        s = seed(depth="unset",
                 design={"perspective": "design", "status": "reviewed",
                         "requirements": ["SRS-001"]})
        findings = self.req_check.check(s, "none")
        self.assertNotIn("ux-coverage-missing", codes(findings, "P1"))


class ProposedCriteriaTest(unittest.TestCase):
    def setUp(self):
        self.req_check = load("req_check")

    def _seed(self, status):
        req = srs(status=status, success_criteria=[
            {"id": "SC-001", "text": "주문 생성 성공률 99.9% 이상",
             "verification": ["주문 로그 집계"], "origin": "proposed"}])
        return seed(reqs=[rfp(), req], depth="unset")

    def test_proposed_todo_is_p2(self):
        findings = self.req_check.check(self._seed("todo"), "none")
        self.assertIn("srs-success-criteria-proposed",
                      codes(findings, "P2"))
        self.assertNotIn("srs-success-criteria-proposed",
                         codes(findings, "P1"))

    def test_proposed_implementing_is_p1(self):
        for status in ("in-progress", "in-review", "done"):
            findings = self.req_check.check(self._seed(status), "none")
            self.assertIn("srs-success-criteria-proposed",
                          codes(findings, "P1"), status)


class UnconnectedSrsTest(unittest.TestCase):
    def setUp(self):
        self.req_check = load("req_check")

    def test_srs_numbered_unconnected_missing_goal_p1(self):
        req = srs()
        del req["success_goal"], req["success_criteria"], req["covers"]
        findings = self.req_check.check(
            seed(reqs=[req], depth="unset"), "none")
        self.assertIn("srs-success-goal-missing", codes(findings, "P1"))
        self.assertIn("srs-success-criteria-missing",
                      codes(findings, "P1"))

    def test_legacy_req_unconnected_missing_p2(self):
        req = srs(rid="REQ-001")
        del req["success_goal"], req["success_criteria"], req["covers"]
        findings = self.req_check.check(
            seed(reqs=[req], depth="unset"), "none")
        self.assertIn("srs-success-goal-missing", codes(findings, "P2"))
        self.assertNotIn("srs-success-goal-missing",
                         codes(findings, "P1"))


class MeasurableBypassTest(unittest.TestCase):
    def setUp(self):
        self.req_check = load("req_check")

    def _seed(self, criterion):
        return seed(reqs=[rfp(), srs(success_criteria=[criterion])],
                    depth="unset")

    def test_vague_text_free_verification_is_unmeasurable(self):
        s = self._seed({"id": "SC-001",
                        "text": "빠르고 정확하게 처리한다",
                        "verification": ["대충 확인"],
                        "origin": "user"})
        findings = self.req_check.check(s, "none")
        self.assertIn("srs-success-criteria-unmeasurable",
                      codes(findings, "P1"))

    def test_binary_criterion_with_test_verification_passes(self):
        s = self._seed({"id": "SC-001",
                        "text": "관리자만 주문 목록에 접근할 수 있다",
                        "verification": ["TEST-001"], "origin": "user"})
        findings = self.req_check.check(s, "none")
        self.assertNotIn("srs-success-criteria-unmeasurable",
                         codes(findings))


class DocsTest(unittest.TestCase):
    def test_candidate_list_includes_success_goal_criteria(self):
        text = read("references/requirement-create.md")
        self.assertIn("성공 목표·성공 기준", text)

    def test_ux_answers_documented(self):
        for rel in ("SKILL.md", "references/perspective-expansion.md"):
            self.assertIn("ux_answers", read(rel), rel)


if __name__ == "__main__":
    unittest.main()
