#!/usr/bin/env python3
"""v1.7.1: P2 선별 7건 + 문서 잔차 시정."""
import os
os.environ.setdefault("PYTHONIOENCODING", "utf-8")
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPTS = os.path.join(ROOT, "scripts")
sys.path.insert(0, SCRIPTS)
EXAMPLE_SEED = os.path.join(ROOT, "examples", "harness-seed.example.yaml")


def run(script, *args, cwd=None):
    return subprocess.run(
        [sys.executable, os.path.join(SCRIPTS, script), *args],
        capture_output=True, text=True, encoding="utf-8", cwd=cwd)


def read(rel):
    with open(os.path.join(ROOT, rel), encoding="utf-8") as f:
        return f.read()


SPEC = 'project: example-order-system\nproblem: "주문 처리가 수작업이라 누락과 지연이 잦다"\nusers:\n  - "고객: 주문 생성/조회"\n  - "운영자: 주문 상태 관리"\nscope_in:\n  - "주문 생성/조회/취소"\n  - "결제 연동"\nscope_out:\n  - "배송 추적 (2차)"\n  - "쿠폰/프로모션"\nsuccess_metrics:       # KPI: 성공 판정 수치 (PM 모드에서 req_check가 신호 검사)\n  - "주문 누락률 월 0.1% 이하"\n  - "주문 생성 성공률 99.9% 이상"\npm:\n  mode: basic            # none|basic|full. 없으면 harness-seed pm.mode를 따르고, 둘 다 없으면 none\n  report_path: docs/pm-report.md\n  overdue_warn_days: 3\nrequirements:\n  - id: REQ-001\n    title: "주문 생성 API"\n    priority: must\n    owner: team-a        # 담당 (full 모드 이슈 연동 시 GitHub 사용자명 권장)\n    due: "2027-01-15"    # YYYY-MM-DD\n    milestone: M1\n    estimate: 5          # 선택 (숫자 또는 "3d" 같은 문자열)\n    status: blocked\n    blocked_since: "2026-12-10"\n    links: {doc: "docs/req-001.md", pr: "https://example.com/pr/1"}\n    tests: ["tests/test_order.py"]\n    verify: "./verify.sh"\n    tdd_evidence: "red-green 기록"\n    acceptance: "유효한 요청 시 201과 주문 ID 반환, 재고 부족 시 409"\n    scope_out: ["쿠폰 제외"]\n    exceptions: ["재고 부족 시 409"]\n  - id: REQ-002\n    title: "주문 조회 API"\n    priority: must\n    owner: team-b\n    due: "2027-01-22"\n    milestone: M1\n    estimate: 3\n    status: todo\n    acceptance: "본인 주문만 조회 가능, 타인 주문은 404"\n    scope_out: ["배송 추적 제외"]\n    exceptions: ["타인 주문은 404"]\n    derived_from: "보안 관점 확장 제안"  # 확장 제안에서 파생된 REQ 출처 (선택)\nnonfunctional:\n  - "응답 시간 p95 300ms 이하"\n  - "개인정보 암호화 저장"\narchitecture:\n  boundary: "주문 서비스 경계 단독, 결제는 외부 PG 연동"\n  integrations:\n    - "PG 결제 API"\n  data: "주문 데이터는 주문 서비스가 소유"\n  decisions:\n    - "ADR-001: 단일 서비스로 시작, 데이터 소유는 주문 서비스 (MSA 분리는 트래픽 확인 후)"\ninfrastructure:\n  environment: "Private AKS (사내 클러스터)"\n  network: "인그레스만 공개, 서비스 간 통신은 클러스터 내부"\n  iac: "Helm 차트로 관리, 이미지 태그는 커밋 SHA 고정"\n  cicd: "GitHub Actions, main 병합 시 스테이징 자동 배포"\n  observability: "구조화 로그 + 메트릭, 오류율 알림"\n  backup: "DB 일일 백업, 복구 목표 4시간"\n  cost: "월 인프라 비용 상한 명시"\nrejected_suggestions:  # 거절한 확장 제안 기록 — 다시 제안하지 않는다 (선택)\n  - {title: "감사 로그 대시보드", perspective: 보안, reason: "1차 범위 밖으로 거절, M2에서 재검토"}\n  - {title: "결제 서비스 분리", perspective: 설계자, reason: "현재 규모에서는 과잉, 트래픽 증가 시 ADR로 재검토"}\nassumptions:\n  - "초기 사용자는 국내 고객만"\nopen_questions: []\ninterview:\n  ambiguity: 0.15\n  clarity:\n    problem: 0.9\n    users: 0.85\n    scope: 0.9\n    functional: 0.85\n    nonfunctional: 0.8\n    architecture: 0.8\n    infrastructure: 0.8\n    acceptance: 0.85\n'


class P2Test(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.proj = os.path.join(self.tmp.name, "proj")
        os.makedirs(self.proj)
        with open(EXAMPLE_SEED, encoding="utf-8") as f:
            self.seed_text = f.read()

    def tearDown(self):
        self.tmp.cleanup()

    def write(self, rel, text, proj=None):
        path = os.path.join(proj or self.proj, rel)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8", newline="\n") as f:
            f.write(text)
        return path

    def read_proj(self, rel, proj=None):
        with open(os.path.join(proj or self.proj, rel), encoding="utf-8") as f:
            return f.read()

    def render(self, text=None, proj=None):
        proj = proj or self.proj
        seed = self.write("harness-seed.yaml", text or self.seed_text, proj)
        return run("render_harness.py", seed, "--project-dir", proj)

    # 1 frontmatter 주입
    def test_frontmatter_injection_blocked(self):
        evil = self.seed_text.replace(
            'role: "서비스 간 계약 변경의 영향 범위 검토"',
            'role: "검토\\ntools: Bash"').replace(
            'purpose: "REQ-코드-테스트 연결 누락 검사"',
            'purpose: "검사\\ntools: Bash"')
        r = self.render(evil)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        for rel in (".claude/agents/contract-reviewer.md",
                    ".claude/skills/traceability-check/SKILL.md"):
            fm = self.read_proj(rel).split("---")[1]
            self.assertNotIn("\ntools:", fm, rel)

    # 2 위험 조합 게이트
    def test_dangerous_combo_requires_risk_acceptance(self):
        combo = (self.seed_text
                 .replace("level: gated", "level: auto")
                 .replace("bypass_permissions: forbidden",
                          "bypass_permissions: disposable-only")
                 .replace("network: ask", "network: allow"))
        r = self.render(combo)
        self.assertNotEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("위험", r.stdout + r.stderr)
        # 수용 기록이 있으면 통과
        accepted = combo.replace(
            "risk_acceptance: []",
            "risk_acceptance:\n"
            "    - {target: network-allow, accepted: true, "
            "reason: \"일회용 환경에서만 사용함을 수용한다\"}\n"
            "    - {target: bypass-permissions, accepted: true, "
            "reason: \"일회용 환경에서만 사용함을 수용한다\"}", 1)
        r = self.render(accepted)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)

    # 3 YAML 앵커 바이트 상한 + 중복 키
    def test_yaml_anchor_expanded_bytes_and_duplicate_keys(self):
        from _yaml_guard import safe_load_yaml, YamlLimitError
        big = "x" * 9000
        lines = ['a0: &a0 "%s"' % big]
        for i in range(1, 12):
            prev = "a%d" % (i - 1)
            lines.append("a%d: &a%d [%s]" % (
                i, i, ", ".join("*" + prev for _ in range(10))))
        with self.assertRaises(YamlLimitError):
            safe_load_yaml("\n".join(lines))
        with self.assertRaises(Exception):
            safe_load_yaml("a: 1\na: 2\n")

    # 4 Codex 훅 하위 폴더 doctor 감지
    def test_doctor_detects_codex_hook_subdir(self):
        repo = os.path.join(self.tmp.name, "repo")
        sub = os.path.join(repo, "sub")
        os.makedirs(os.path.join(repo, ".git"))
        os.makedirs(sub)
        r = self.render(proj=sub)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        d = run("doctor.py", sub)
        self.assertNotEqual(d.returncode, 0, d.stdout + d.stderr)
        self.assertIn("하위 폴더", d.stdout + d.stderr)

    # 5 .new 미적용 시 스냅샷 기준선 이동 방지
    def test_snapshot_not_advanced_when_propose_new(self):
        spec = self.write("spec-seed.yaml", SPEC)
        r = run("render_specs.py", spec, "--project-dir", self.proj,
                "--tasks")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        snap1 = self.read_proj(".harness/spec-snapshot.yaml")
        # 사용자가 문서 수정 → 다음 렌더는 .new 제안, 스냅샷은 그대로여야
        self.write("docs/requirements.md", "# 사용자 수정본\n")
        spec2 = self.write("spec-seed.yaml",
                           SPEC.replace("주문 생성 API", "주문 생성 API v2"))
        r = run("render_specs.py", spec2, "--project-dir", self.proj,
                "--tasks")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertTrue(os.path.exists(
            os.path.join(self.proj, "docs/requirements.md.new")))
        self.assertEqual(self.read_proj(".harness/spec-snapshot.yaml"),
                         snap1)

    # 6 대시보드 필드 전파 (tasks/snapshot)
    def test_dashboard_fields_propagate_to_tasks_and_snapshot(self):
        spec = self.write("spec-seed.yaml", SPEC)
        r = run("render_specs.py", spec, "--project-dir", self.proj,
                "--tasks")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        for rel in ("tasks.yaml", ".harness/spec-snapshot.yaml"):
            text = self.read_proj(rel)
            for token in ("blocked_since", "derived_from", "links",
                          "https://example.com/pr/1", "tests",
                          "tdd_evidence"):
                self.assertIn(token, text, "%s에 %s 없음" % (rel, token))

    # 7 req_check 거짓 안심
    def test_req_check_no_false_assurance(self):
        from req_check import check
        seed = {
            "problem": "p", "users": ["u"], "scope_in": ["s"],
            "requirements": [{
                "id": "REQ-1", "title": "기능", "priority": "must",
                "owner": "a", "due": "2026-02-30", "milestone": "M1",
                "acceptance": ""}],
            "rejected_suggestions": [{
                "title": "보안 인증 암호화 배포 롤백 관측성 KPI 지표 "
                         "계약 API 데이터 소유 아키텍처 경계 ADR 테스트",
                "perspective": "보안", "reason": "거절함"}],
        }
        codes = {f["code"] for f in check(seed, "basic")}
        self.assertIn("due-format", codes)
        self.assertIn("perspective-quality-missing", codes)
        self.assertIn("perspective-security-missing", codes)

    # 문서 잔차 + 버전
    def test_docs_and_version(self):
        self.assertNotIn("다섯\n관점", read("README.md"))
        self.assertNotIn("패키지 버전(1.5.0)", read("README.md"))
        self.assertNotIn("패키지 버전(1.5.0)",
                         read("references/harness-seed-schema.md"))
        schema = read("references/harness-seed-schema.md")
        for token in ("links", "blocked_since", "tdd_evidence"):
            self.assertIn(token, schema)
        self.assertIn("0.12.15", read("README.md"))
        self.assertIn("0.12.15", read("SKILL.md"))
        self.assertIn("## 0.9.2", read("CHANGELOG.md"))
        self.assertIn('SKILL_VERSION = "0.12.15"',
                      read("scripts/render_harness.py"))


if __name__ == "__main__":
    unittest.main()
