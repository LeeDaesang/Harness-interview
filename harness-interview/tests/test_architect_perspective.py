#!/usr/bin/env python3
"""v1.4.0 설계자 관점(여섯 번째) 테스트 (TDD: red 먼저 확인)."""
import json
import os
os.environ.setdefault("PYTHONIOENCODING", "utf-8")  # Windows 한국어 로케일(cp949) 자식 출력 고정
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPTS = os.path.join(ROOT, "scripts")
PERSPECTIVES = ("기획", "개발자", "인프라", "품질", "보안", "설계자")


def run(script, *args, cwd=None):
    return subprocess.run([sys.executable, os.path.join(SCRIPTS, script), *args],
                          capture_output=True, text=True, encoding="utf-8", cwd=cwd)


def read_pkg(rel):
    with open(os.path.join(ROOT, rel), encoding="utf-8") as f:
        return f.read()


class V140Test(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.proj = os.path.join(self.tmp.name, "proj")
        os.makedirs(self.proj)

    def tearDown(self):
        self.tmp.cleanup()

    def write_spec(self, text):
        path = os.path.join(self.proj, "spec-seed.yaml")
        with open(path, "w", encoding="utf-8") as f:
            f.write(text)
        return path

    def req_check_json(self, text):
        r = run("req_check.py", self.write_spec(text), "--json")
        return r, json.loads(r.stdout)["findings"] if r.stdout.strip() else []

    # 1. perspective-expansion.md에 설계자 관점(대표 질문·확장 규칙) 포함
    def test_architect_in_perspective_expansion(self):
        doc = read_pkg("references/perspective-expansion.md")
        for p in PERSPECTIVES:
            self.assertIn(p, doc)
        self.assertIn("여섯 관점", doc)
        self.assertIn("6~12", doc)
        # 설계자 대표 질문: 경계/데이터 소유, 계약 변경
        for needle in ("경계", "데이터 소유", "계약", "ADR", "장애 격리",
                       "일관성", "결합도"):
            self.assertIn(needle, doc, needle)
        # 확장 규칙 총 30개 이상(관점별 5개 x 6)
        self.assertGreaterEqual(doc.count("→"), 30)
        # 설계자 확장 신호
        for needle in ("다중 서비스", "공유 데이터", "트래픽 증가",
                       "외부 의존", "구조 변경"):
            self.assertIn(needle, doc, needle)

    # 2. 기존 절차 문서에 설계자 반영 + 여섯 관점 표기
    def test_procedures_include_architect(self):
        for rel in ("references/requirement-create.md",
                    "references/spec-interview.md",
                    "references/requirement-grill.md",
                    "SKILL.md", "README.md"):
            text = read_pkg(rel)
            self.assertIn("설계자", text, rel)
            self.assertIn("여섯 관점", text, rel)
        grill = read_pkg("references/requirement-grill.md")
        self.assertIn("독립 관점", grill)
        skill = read_pkg("SKILL.md")
        self.assertIn("0.12.31", skill)
        readme = read_pkg("README.md")
        self.assertIn("0.12.31", readme)

    # 3. '다섯 관점' 잔재 없음 (CHANGELOG의 과거 이력 표기는 제외)
    def test_no_five_perspectives_remnant(self):
        offenders = []
        for dirpath, dirnames, filenames in os.walk(ROOT):
            dirnames[:] = [d for d in dirnames if d != "__pycache__"]
            for name in filenames:
                if name in ("CHANGELOG.md", "test_architect_perspective.py"):
                    continue
                if not name.endswith((".md", ".py", ".yaml")):
                    continue
                path = os.path.join(dirpath, name)
                with open(path, encoding="utf-8") as f:
                    if "다섯 관점" in f.read():
                        offenders.append(os.path.relpath(path, ROOT))
        self.assertEqual(offenders, [], offenders)

    # 4. req_check 설계자 커버리지: 신호 없으면 P2 경고
    def test_req_check_architect_coverage_missing(self):
        text = (
            'project: demo\nproblem: "수작업이 많다"\n'
            'users: ["담당자"]\nscope_in: ["목록 화면"]\nscope_out: ["모바일"]\n'
            'requirements:\n  - id: REQ-001\n    title: "목록 화면"\n'
            '    priority: must\n    acceptance: "목록 20건 표시"\n')
        r, findings = self.req_check_json(text)
        arch = [f for f in findings
                if f["code"] == "perspective-architect-missing"]
        self.assertEqual(len(arch), 1, findings)
        self.assertEqual(arch[0]["severity"], "P2")

    # 5. 설계자 신호가 있으면 경고 없음 + 예제 seed 깨끗함
    def test_req_check_architect_coverage_present(self):
        text = (
            'project: demo\nproblem: "p"\nusers: ["u"]\n'
            'scope_in: ["a"]\nscope_out: ["b"]\n'
            'success_metrics: ["지표 1건"]\n'
            'nonfunctional: ["개인정보 암호화, 응답 p95 300ms 이하, 백업 일 1회, '
            '계약 버전 관리, 테스트 커버리지 80%"]\n'
            'architecture: {boundary: "주문 서비스 경계, 데이터 소유는 주문 서비스", '
            'decisions: ["ADR-001 계약 호환성 정책"]}\n'
            'infrastructure: {environment: "VM", observability: "로그", '
            'backup: "일 백업", cicd: "롤백 가능"}\n'
            'requirements:\n  - id: REQ-001\n    title: "주문 API"\n'
            '    priority: must\n    acceptance: "201 반환"\n')
        r, findings = self.req_check_json(text)
        self.assertNotIn("perspective-architect-missing",
                         {f["code"] for f in findings}, findings)
        example = os.path.join(ROOT, "examples", "spec-seed.example.yaml")
        r = run("req_check.py", example, "--json")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(json.loads(r.stdout)["findings"], [])

    # 6. rejected_suggestions perspective에 설계자 허용
    def test_rejected_suggestions_architect_perspective(self):
        text = (
            'project: demo\nproblem: "p"\nusers: ["u"]\n'
            'scope_in: ["a"]\nscope_out: ["b"]\n'
            'success_metrics: ["지표 1건"]\n'
            'nonfunctional: ["개인정보 암호화, 응답 p95 300ms 이하, 백업 일 1회, '
            '계약 버전 관리, 테스트 커버리지 80%"]\n'
            'architecture: {boundary: "서비스 경계와 데이터 소유 확정", '
            'decisions: ["ADR-001"]}\n'
            'infrastructure: {environment: "VM", observability: "로그", '
            'backup: "일 백업", cicd: "롤백 가능"}\n'
            'requirements:\n  - id: REQ-001\n    title: "주문 API"\n'
            '    priority: must\n    acceptance: "201 반환"\n'
            'rejected_suggestions:\n'
            '  - {title: "서비스 분리", perspective: 설계자, '
            'reason: "현재 규모에서는 과잉이라 거절"}\n')
        r, findings = self.req_check_json(text)
        self.assertNotIn("rejected-suggestions-format",
                         {f["code"] for f in findings}, findings)


if __name__ == "__main__":
    unittest.main()
