"""v0.9.7: 대시보드 세션 시작 자동실행 제거 + REQ 상세 패널.

- SessionStart 대시보드 자동 최신화/열기 제거 (잔소리·수동 --html 유지)
- 구버전 seed/policy의 dashboard_on_start(+consent)는 읽되 무시하고 경고
- 기존 dashboard_on_start.py/훅 배선 잔존은 재렌더/doctor가 감지해 안내
  (스크립트 자동 삭제 금지)
- REQ 행/그래프 노드 선택 시 상세 패널 (있는 필드만, 키보드/닫기 가능)
"""
import json
import os
os.environ.setdefault("PYTHONIOENCODING", "utf-8")
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPTS = os.path.join(ROOT, "scripts")
EXAMPLE_SEED = os.path.join(ROOT, "examples", "harness-seed.example.yaml")


def run(script, *args, cwd=None):
    return subprocess.run(
        [sys.executable, os.path.join(SCRIPTS, script), *args],
        capture_output=True, text=True, encoding="utf-8", cwd=cwd)


def read(rel):
    with open(os.path.join(ROOT, rel), encoding="utf-8") as f:
        return f.read()


SPEC = """project: 샘플
problem: "주문 상태 문의가 많다"
users: ["고객"]
scope_in: ["주문 상태 안내"]
scope_out: ["배송 추적"]
pm:
  mode: basic
requirements:
  - id: REQ-000
    requirement_kind: planning
    title: "주문 상태 안내 정책"
    priority: must
    owner: pm-lead
    due: "2027-01-10"
    milestone: M1
    status: in-progress
    purpose: "문의 비용 절감"
    success_metrics: ["문의율 10% 이하"]
    scope_out: ["배송 추적 제외"]
    approver: "운영팀장"
    acceptance: "주문 상태 문의율 월 10% 이하"
  - id: REQ-001
    requirement_kind: development
    title: "<b>주문 생성</b> API"
    priority: must
    owner: team-a
    due: "2027-01-15"
    milestone: M1
    estimate: 5
    status: blocked
    blocked_since: "2026-12-11"
    blocked_reason: "결제 PG 계약 대기 <script>alert(1)</script>"
    acceptance: "유효한 요청 시 201과 주문 ID 반환"
    scope_out: ["쿠폰 제외"]
    exceptions: ["재고 부족 시 409"]
    source_requirements: ["REQ-000"]
    success_goal: "중복 없는 주문 생성을 보장한다"
    success_criteria: [{id: SC-001, text: "중복 주문 0건", verification: ["주문 로그 집계"], origin: user}]
    derived_from: "REQ-000"
    links: {doc: "docs/adr/0001-order.md", pr: "https://example.com/pull/12"}
    tests: ["tests/test_order.py"]
    verify: "./verify.sh"
    tdd_evidence: "red 실패 로그 후 green 통과"
  - id: REQ-002
    title: "필드 없는 요구사항"
    status: todo
    priority: should
    acceptance: "조회 시 200 반환"
    scope_out: ["배송 제외"]
    exceptions: ["없는 주문은 404"]
    source_requirements: ["REQ-000"]
    success_goal: "본인 주문만 조회하게 한다"
    success_criteria: [{id: SC-002, text: "타인 주문 노출 0건", verification: ["조회 로그 집계"], origin: user}]
interview:
  ambiguity: 0.1
  clarity: {problem: 0.9, users: 0.9, scope: 0.9, functional: 0.9, nonfunctional: 0.9, architecture: 0.9, infrastructure: 0.9, acceptance: 0.9}
"""


class NoAutoRunTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.proj = os.path.join(self.tmp.name, "proj")
        os.makedirs(self.proj)
        with open(EXAMPLE_SEED, encoding="utf-8") as f:
            self.seed_text = f.read()

    def tearDown(self):
        self.tmp.cleanup()

    def seed_with_pm(self, mode="basic", legacy=None, nag="summary"):
        text = re.sub(r"(?m)^pm:\n(?:  .*\n)+", "", self.seed_text)
        block = ("pm:\n"
                 f"  mode: {mode}\n"
                 "  report_path: docs/pm-report.md\n"
                 "  overdue_warn_days: 3\n")
        if legacy:
            block += legacy
        if nag is not None:
            block += f"  nag_on_start: {nag}\n"
        return text.replace("agents:\n", block + "agents:\n", 1)

    def render(self, text):
        seed = os.path.join(self.proj, "harness-seed.yaml")
        with open(seed, "w", encoding="utf-8", newline="\n") as f:
            f.write(text)
        return run("render_harness.py", seed, "--project-dir", self.proj)

    def doctor(self):
        return run("doctor.py", self.proj)

    def hook_texts(self):
        out = {}
        for name, rel in (("claude", ".claude/settings.json"),
                          ("codex", ".codex/hooks.json")):
            path = os.path.join(self.proj, rel)
            out[name] = Path(path).read_text(encoding="utf-8") \
                if os.path.exists(path) else ""
        return out

    def policy_pm(self):
        with open(os.path.join(self.proj, ".harness", "policy.json"),
                  encoding="utf-8") as f:
            return json.load(f)["pm"]

    def test_fresh_render_no_dashboard_autorun_nag_kept(self):
        r = self.render(self.seed_with_pm())
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertFalse(os.path.exists(os.path.join(
            self.proj, "scripts", "dashboard_on_start.py")))
        for text in self.hook_texts().values():
            self.assertNotIn("dashboard_on_start.py", text)
            self.assertIn("nag_on_start.py", text)  # 잔소리 유지
        pm = self.policy_pm()
        self.assertNotIn("dashboard_on_start", pm)
        self.assertNotIn("dashboard_on_start_consent", pm)
        for rel in ("CLAUDE.md", "AGENTS.md"):
            body = Path(os.path.join(self.proj, rel)).read_text(encoding="utf-8")
            self.assertNotIn("dashboard_on_start", body, rel)
            self.assertIn("pm_report.py --html", body, rel)  # 수동 생성 유지
        d = self.doctor()
        self.assertEqual(d.returncode, 0, d.stdout)
        self.assertNotIn("dashboard_on_start", d.stdout)

    def test_legacy_seed_fields_ignored_with_warning(self):
        legacy = ("  dashboard_on_start: update-open\n"
                  "  dashboard_on_start_consent: explicit\n")
        seed_path = os.path.join(self.proj, "harness-seed.yaml")
        with open(seed_path, "w", encoding="utf-8", newline="\n") as f:
            f.write(self.seed_with_pm(legacy=legacy))
        v = run("validate_seed.py", seed_path)
        self.assertEqual(v.returncode, 0, v.stdout + v.stderr)
        self.assertIn("dashboard_on_start", v.stdout)
        self.assertIn("무시", v.stdout)
        r = self.render(self.seed_with_pm(legacy=legacy))
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("dashboard_on_start", r.stdout)
        self.assertIn("무시", r.stdout)
        self.assertFalse(os.path.exists(os.path.join(
            self.proj, "scripts", "dashboard_on_start.py")))
        for text in self.hook_texts().values():
            self.assertNotIn("dashboard_on_start.py", text)
        pm = self.policy_pm()
        self.assertNotIn("dashboard_on_start", pm)
        self.assertNotIn("dashboard_on_start_consent", pm)
        # doctor: 구버전 seed 필드는 WARN으로 정리 안내, FAIL 아님
        d = self.doctor()
        self.assertEqual(d.returncode, 0, d.stdout)
        self.assertIn("WARN", d.stdout)
        self.assertIn("dashboard_on_start", d.stdout)

    def test_legacy_policy_fields_warned_not_failed(self):
        r = self.render(self.seed_with_pm())
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        policy_path = os.path.join(self.proj, ".harness", "policy.json")
        with open(policy_path, encoding="utf-8") as f:
            policy = json.load(f)
        policy["pm"]["dashboard_on_start"] = "update-open"
        policy["pm"]["dashboard_on_start_consent"] = "explicit"
        with open(policy_path, "w", encoding="utf-8", newline="\n") as f:
            json.dump(policy, f, ensure_ascii=False, indent=2, sort_keys=True)
            f.write("\n")
        # 구버전 렌더본 흉내: manifest 해시도 그 policy 기준으로 맞춘다
        import hashlib
        digest = hashlib.sha256(
            Path(policy_path).read_bytes()).hexdigest()
        manifest_path = os.path.join(self.proj, ".harness", "manifest.yaml")
        lines = Path(manifest_path).read_text(encoding="utf-8").splitlines()
        for i, line in enumerate(lines):
            if line.strip() == "- path: .harness/policy.json":
                lines[i + 1] = f"    sha256: {digest}"
        with open(manifest_path, "w", encoding="utf-8", newline="\n") as f:
            f.write("\n".join(lines) + "\n")
        d = self.doctor()
        self.assertEqual(d.returncode, 0, d.stdout)
        self.assertIn("dashboard_on_start", d.stdout)
        self.assertIn("무시", d.stdout)

    def plant_residual(self):
        """구버전 프로젝트 흉내: 생성 스크립트 + 양쪽 SessionStart 배선."""
        r = self.render(self.seed_with_pm())
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        script = os.path.join(self.proj, "scripts", "dashboard_on_start.py")
        with open(script, "w", encoding="utf-8", newline="\n") as f:
            f.write('"""harness-interview가 프로젝트 '
                    'scripts/dashboard_on_start.py로 생성한다."""\n')
        for rel, key in ((".claude/settings.json", None),
                         (".codex/hooks.json", None)):
            path = os.path.join(self.proj, rel)
            with open(path, encoding="utf-8") as f:
                data = json.load(f)
            data.setdefault("hooks", {}).setdefault("SessionStart", []).append(
                {"hooks": [{"type": "command",
                            "command": "python3 scripts/dashboard_on_start.py",
                            "timeout": 10}]})
            with open(path, "w", encoding="utf-8", newline="\n") as f:
                json.dump(data, f, ensure_ascii=False, indent=2)
        return script

    def test_doctor_detects_residual_script_and_hooks(self):
        script = self.plant_residual()
        d = self.doctor()
        self.assertNotEqual(d.returncode, 0, d.stdout)
        self.assertIn("dashboard_on_start.py", d.stdout)
        self.assertIn("잔존", d.stdout)
        self.assertIn("자동 삭제하지 않", d.stdout)
        self.assertTrue(os.path.exists(script))  # doctor가 지우지 않음

    def test_rerender_detects_residual_without_deleting_script(self):
        script = self.plant_residual()
        r = self.render(self.seed_with_pm())
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("dashboard_on_start.py", r.stdout)
        self.assertIn("잔존", r.stdout)
        self.assertTrue(os.path.exists(script))  # 자동 삭제 금지
        # 하네스 훅 배선은 병합으로 제거돼 자동실행이 멈춘다
        for text in self.hook_texts().values():
            self.assertNotIn("dashboard_on_start.py", text)
            self.assertIn("nag_on_start.py", text)
        # 스크립트 잔존은 doctor FAIL로 계속 안내
        d = self.doctor()
        self.assertNotEqual(d.returncode, 0, d.stdout)
        os.remove(script)
        self.assertEqual(self.render(self.seed_with_pm()).returncode, 0)
        d = self.doctor()
        self.assertEqual(d.returncode, 0, d.stdout)

    def test_render_specs_no_dashboard_script_residual_warned(self):
        script = self.plant_residual()
        spec = os.path.join(self.proj, "spec-seed.yaml")
        with open(spec, "w", encoding="utf-8", newline="\n") as f:
            f.write(SPEC)
        r = run("render_specs.py", spec, "--project-dir", self.proj,
                "--tasks")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("dashboard_on_start.py", r.stdout)
        self.assertIn("잔존", r.stdout)
        self.assertTrue(os.path.exists(script))
        # blocked_reason은 원장(tasks)으로 전파돼 상세 패널이 읽을 수 있다
        tasks = Path(os.path.join(self.proj, "tasks.yaml")).read_text(encoding="utf-8")
        self.assertIn("blocked_reason", tasks)

    def test_template_removed_and_interview_choice_gone(self):
        self.assertFalse(os.path.exists(os.path.join(
            SCRIPTS, "dashboard_on_start_template.py")))
        for rel in ("SKILL.md", "references/interview-dimensions.md",
                    "examples/harness-seed.example.yaml",
                    "scripts/init_seed.py"):
            body = read(rel)
            self.assertNotIn("dashboard_on_start: update-open", body, rel)
            self.assertNotIn("대시보드 자동 실행도 함께 묻는다", body, rel)
            self.assertNotIn("update-open 선권고", body, rel)
        # init_seed 초기 seed에도 자동실행 필드가 없다
        init_dir = os.path.join(self.tmp.name, "init-proj")
        os.makedirs(init_dir)
        r = run("init_seed.py", init_dir, "init-proj")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        seeded = Path(os.path.join(init_dir, "harness-seed.yaml")).read_text(encoding="utf-8")
        self.assertNotIn("dashboard_on_start", seeded)

    def test_manual_dashboard_still_generated(self):
        r = self.render(self.seed_with_pm())
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        with open(os.path.join(self.proj, "spec-seed.yaml"), "w",
                  encoding="utf-8", newline="\n") as f:
            f.write(SPEC)
        script = os.path.join(self.proj, "scripts", "pm_report.py")
        r = subprocess.run(
            [sys.executable, script, "--project-dir", self.proj,
             "--today", "2026-12-17", "--html"],
            capture_output=True, text=True, encoding="utf-8", cwd=self.proj)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        dash = os.path.join(self.proj, "docs", "pm-dashboard.html")
        self.assertTrue(os.path.exists(dash))
        body = Path(dash).read_text(encoding="utf-8")
        # 요구사항만 있고 기록이 없으면 항상 표시 탭+그래프만 남는다
        for label in ("개요", "요구사항", "진척율", "그래프"):
            self.assertIn(f">{label}<", body, label)
        for label in ("검증", "변경이력", "에이전트"):
            self.assertNotIn(f">{label}<", body, label)


class ReqDetailPanelTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.proj = self.tmp.name
        template = read("scripts/pm_report_template.py")
        script = template.replace("__PM_MODE__", "basic").replace(
            "__PM_CONFIG_JSON__",
            json.dumps({"mode": "basic", "report_path": "docs/pm-report.md",
                        "overdue_warn_days": 3}))
        self.script = os.path.join(self.proj, "pm_report.py")
        with open(self.script, "w", encoding="utf-8", newline="\n") as f:
            f.write(script)
        with open(os.path.join(self.proj, "spec-seed.yaml"), "w",
                  encoding="utf-8", newline="\n") as f:
            f.write(SPEC)

    def tearDown(self):
        self.tmp.cleanup()

    def dashboard(self):
        r = subprocess.run(
            [sys.executable, self.script, "--project-dir", self.proj,
             "--today", "2026-12-17", "--html"],
            capture_output=True, text=True, encoding="utf-8", cwd=self.proj)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        with open(os.path.join(self.proj, "docs", "pm-dashboard.html"),
                  encoding="utf-8") as f:
            return f.read()

    def detail_block(self, body, rid):
        m = re.search(
            r'<article[^>]*data-req-detail="' + re.escape(rid) +
            r'"[^>]*>(.*?)</article>', body, re.S)
        self.assertIsNotNone(m, rid)
        return m.group(1)

    def test_detail_panel_fields_present_only(self):
        body = self.dashboard()
        self.assertIn('id="req-detail"', body)
        self.assertIn('id="req-detail-close"', body)
        block = self.detail_block(body, "REQ-001")
        for needle in ("주문 생성", "개발", "차단됨", "team-a", "2027-01-15",
                       "M1", "유효한 요청 시 201과 주문 ID 반환",
                       "REQ-000", "결제 PG 계약 대기", "2026-12-11",
                       "docs/adr/0001-order.md", "https://example.com/pull/12"):
            self.assertIn(needle, block, needle)
        # 기획 REQ에는 연결된 개발 REQ가 역방향으로 보인다
        planning = self.detail_block(body, "REQ-000")
        self.assertIn("기획", planning)
        self.assertIn("REQ-001", planning)
        # 없는 필드는 표시하지 않는다
        bare = self.detail_block(body, "REQ-002")
        for absent in ("담당", "기한", "마일스톤", "차단 사유",
                       "문서", "PR"):
            self.assertNotIn(absent, bare, absent)

    def test_detail_escaping_and_no_external_refs(self):
        body = self.dashboard()
        block = self.detail_block(body, "REQ-001")
        self.assertIn("&lt;b&gt;주문 생성&lt;/b&gt;", block)
        self.assertIn("&lt;script&gt;alert(1)&lt;/script&gt;", block)
        self.assertNotIn("<script>alert", body)
        for marker in ("<link", "@import", "url(http", "url(//",
                       "url('http", 'url("http', 'src="http', "src='http"):
            self.assertNotIn(marker, body, marker)
        # 캐릭터 이미지는 외부 자산이 아니라 상태별 내장 GIF data URI만 쓴다
        self.assertEqual(body.count("data:image/gif;base64,"), 4)
        self.assertNotIn("data:image/webp;base64,", body)

    def test_rows_and_nodes_keyboard_selectable_closeable(self):
        body = self.dashboard()
        # 행: ID 버튼(키보드 포커스 가능) + 행 data-req-id
        self.assertIn('data-req-id="REQ-001"', body)
        self.assertRegex(body, r'<button[^>]*class="req-detail-btn"[^>]*'
                               r'data-req-id="REQ-001"')
        # 그래프 노드도 같은 상세 패널을 연다
        self.assertRegex(body, r'class="graph-node graph-node-req"[^>]*'
                               r'data-req-id="REQ-001"')
        # 닫기: 버튼 + Esc, 열기/닫기 JS
        self.assertIn("req-detail-close", body)
        self.assertIn("Escape", body)
        self.assertIn("openReqDetail", body)
        self.assertIn("closeReqDetail", body)

    def test_all_tabs_share_detail_panel(self):
        # 변경이력 탭에도 REQ가 나오도록 스냅샷을 둔다 (추가/변경/삭제).
        # 검증 탭이 보이도록 verify 기록도 둔다.
        os.makedirs(os.path.join(self.proj, ".harness"), exist_ok=True)
        with open(os.path.join(self.proj, ".harness",
                               "last-verify.json"), "w",
                  encoding="utf-8", newline="\n") as f:
            f.write(json.dumps({
                "finished_at": "2026-12-16T10:00:00+09:00",
                "result": "passed"}))
        with open(os.path.join(self.proj, ".harness",
                               "spec-snapshot.yaml"), "w",
                  encoding="utf-8", newline="\n") as f:
            f.write("requirements:\n"
                    "  - {id: REQ-001, title: \"구 제목\", status: todo}\n"
                    "  - {id: REQ-009, title: \"삭제된 요구사항\", "
                    "status: todo, owner: carol}\n")
        body = self.dashboard()
        # 패널은 하나만 있고 모든 탭이 공유한다
        self.assertEqual(body.count('id="req-detail"'), 1)
        for key in ("overview", "requirements", "progress",
                    "verification", "changes", "graph"):
            m = re.search(r'<div id="panel-' + key + r'"[^>]*>(.*?)'
                          r'(?=<div id="panel-|<section class="panel"><h2>경고|</main>)',
                          body, re.S)
            self.assertIsNotNone(m, key)
            self.assertIn("data-req-id=", m.group(1),
                          f"{key} 탭에 선택 가능한 REQ가 없음")
        # 삭제된 REQ도 변경이력에서 상세를 볼 수 있다
        self.assertIn('data-req-id="REQ-009"', body)
        removed = self.detail_block(body, "REQ-009")
        self.assertIn("삭제된 요구사항", removed)
        self.assertIn("carol", removed)

    def test_version_and_docs_sync(self):
        self.assertIn('SKILL_VERSION = "0.11.1"',
                      read("scripts/render_harness.py"))
        self.assertIn("0.11.1", read("README.md"))
        self.assertIn("버전: 0.11.1", read("SKILL.md"))
        self.assertIn("## 0.11.1", read("CHANGELOG.md"))


if __name__ == "__main__":
    unittest.main()
