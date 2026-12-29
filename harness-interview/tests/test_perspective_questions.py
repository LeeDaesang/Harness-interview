#!/usr/bin/env python3
"""v1.3.0 관점 대표 질문·확장 제안 테스트 (TDD: red 먼저 확인)."""
import json
import os
os.environ.setdefault("PYTHONIOENCODING", "utf-8")  # Windows 한국어 로케일(cp949) 자식 출력 고정
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPTS = os.path.join(ROOT, "scripts")
PERSPECTIVES = ("기획", "개발자", "인프라", "품질", "보안")


def run(script, *args, cwd=None):
    return subprocess.run([sys.executable, os.path.join(SCRIPTS, script), *args],
                          capture_output=True, text=True, encoding="utf-8", cwd=cwd)


def read_pkg(rel):
    with open(os.path.join(ROOT, rel), encoding="utf-8") as f:
        return f.read()


class V130Test(unittest.TestCase):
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

    # 1. perspective-expansion.md 존재와 핵심 내용
    def test_perspective_expansion_doc(self):
        doc = read_pkg("references/perspective-expansion.md")
        for p in PERSPECTIVES:
            self.assertIn(p, doc)
        for needle in ("대표 질문", "frontier", "확장 규칙", "선권고",
                       "승인/수정/거절", "derived_from", "rejected_suggestions",
                       "6~12", "제안 승인 1라운드", "가정", "0.7",
                       "다시 제안하지 않"):
            self.assertIn(needle, doc, needle)
        # 관점별 확장 규칙 최소 4개씩: 규칙 표 행 수로 근사 확인
        self.assertGreaterEqual(doc.count("→"), 30)

    # 2. 기존 절차 연결
    def test_existing_procedures_linked(self):
        create = read_pkg("references/requirement-create.md")
        self.assertIn("perspective-expansion.md", create)
        for p in PERSPECTIVES:
            self.assertIn(p, create)
        spec = read_pkg("references/spec-interview.md")
        self.assertIn("perspective-expansion.md", spec)
        self.assertIn("비어 있는 관점", spec)
        grill = read_pkg("references/requirement-grill.md")
        for p in PERSPECTIVES:
            self.assertIn(p, grill)
        self.assertIn("매핑", grill)
        skill = read_pkg("SKILL.md")
        self.assertIn("perspective-expansion.md", skill)
        self.assertIn("여섯 관점", skill)
        self.assertIn("0.12.20", skill)
        readme = read_pkg("README.md")
        self.assertIn("0.12.20", readme)
        self.assertIn("perspective-expansion", readme)

    # 3. req_check 관점 커버리지: 신호 없는 seed는 관점별 경고
    def test_req_check_perspective_coverage_missing(self):
        text = (
            'project: demo\nproblem: "수작업이 많다"\n'
            'users: ["담당자"]\nscope_in: ["목록 화면"]\nscope_out: ["모바일"]\n'
            'requirements:\n  - id: REQ-001\n    title: "목록 화면"\n'
            '    priority: must\n    acceptance: "목록 20건 표시"\n')
        r, findings = self.req_check_json(text)
        codes = {f["code"] for f in findings}
        for key in ("developer", "infrastructure", "security"):
            self.assertIn(f"perspective-{key}-missing", codes, codes)
        # 관점 신호 부재는 경고 수준(P2) 이하. 단 "목록 화면"은
        # 전면검토 P1-5 이후 디자인 신호라 기록 없음이 P1이다.
        for f in findings:
            if f["code"].startswith("perspective-") and \
                    f["code"] != "perspective-review-missing":
                self.assertEqual(f["severity"], "P2", f)
        self.assertIn("perspective-review-missing", codes)

    # 4. 예제 seed는 관점 커버리지 포함해 깨끗해야 함
    def test_req_check_example_clean_with_perspectives(self):
        example = os.path.join(ROOT, "examples", "spec-seed.example.yaml")
        r = run("req_check.py", example, "--json")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(json.loads(r.stdout)["findings"], [])
        with open(example, encoding="utf-8") as f:
            self.assertIn("derived_from", f.read())

    # 5. derived_from / rejected_suggestions 형식 검증
    def test_derived_from_validation(self):
        base = (
            'project: demo\nproblem: "p"\nusers: ["u"]\n'
            'scope_in: ["a"]\nscope_out: ["b"]\n'
            'success_metrics: ["지표 1건"]\n'
            'nonfunctional: ["개인정보 암호화, 응답 p95 300ms 이하, 백업 일 1회, '
            '계약 버전 관리, 테스트 커버리지 80%"]\n'
            'infrastructure: {environment: "VM", observability: "로그", '
            'backup: "일 백업", cicd: "롤백 가능"}\n'
            'requirements:\n  - id: REQ-001\n    title: "주문 API"\n'
            '    priority: must\n    acceptance: "201 반환"\n')
        # 정상 derived_from + rejected_suggestions 통과
        ok = base + ('    derived_from: "보안 관점 확장 제안: 개인정보 포함"\n'
                     'rejected_suggestions:\n'
                     '  - {title: "감사 로그 대시보드", perspective: 보안, '
                     'reason: "1차 범위 밖으로 거절"}\n')
        r, findings = self.req_check_json(ok)
        codes = {f["code"] for f in findings}
        self.assertNotIn("derived-from-format", codes, findings)
        self.assertNotIn("rejected-suggestions-format", codes, findings)
        # 잘못된 derived_from (숫자) 거부
        bad = base + "    derived_from: 123\n"
        r, findings = self.req_check_json(bad)
        self.assertIn("derived-from-format", {f["code"] for f in findings})
        # rejected_suggestions에 reason 없음 거부
        bad2 = base + ('rejected_suggestions:\n'
                       '  - {title: "x", perspective: 보안}\n')
        r, findings = self.req_check_json(bad2)
        self.assertIn("rejected-suggestions-format",
                      {f["code"] for f in findings})
        # 알 수 없는 perspective 거부
        bad3 = base + ('rejected_suggestions:\n'
                       '  - {title: "x", perspective: 마케팅, '
                       'reason: "범위 밖이라 거절함"}\n')
        r, findings = self.req_check_json(bad3)
        self.assertIn("rejected-suggestions-format",
                      {f["code"] for f in findings})


if __name__ == "__main__":
    unittest.main()
