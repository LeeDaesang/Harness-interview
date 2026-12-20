"""v1.6.1: 대시보드 그래프 뷰 탭 (REQ·마일스톤·담당자·파생 관계).

인라인 SVG, 외부 참조 0, 결정적 레이아웃, 고아(연결 없는 REQ) 구분,
드래그/확대축소/검색/타입 필터/호버 강조/선택 상세, 노드 상한,
디자인 규칙(무채색+강조색 1개, tabular-nums, 빈 상태·말줄임)을 고정한다.
derived_from은 자유 텍스트 출처이므로 실제 REQ ID와 일치할 때만
REQ-REQ 엣지로 연결하고, 아니면 노드를 만들지 않는다.
"""
import json
import os
import re
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def read(rel):
    with open(os.path.join(ROOT, rel), encoding="utf-8") as f:
        return f.read()


SPEC = """project: 샘플 프로젝트
pm:
  mode: basic
requirements:
  - id: REQ-001
    title: "주문 생성 API"
    priority: must
    owner: alice
    due: "2026-12-10"
    milestone: M1
    status: done
    links: {doc: "docs/adr/0001-order.md", pr: "https://github.com/example-org/example-repo/pull/12"}
  - id: REQ-002
    title: "주문 조회 API — 아주 긴 제목이라 말줄임이 필요한 요구사항 이름입니다"
    priority: should
    owner: alice
    due: "2026-12-18"
    milestone: M1
    status: in-progress
    derived_from: "REQ-001"
  - id: REQ-003
    title: "결제 연동"
    priority: must
    owner: bob
    due: "2026-12-20"
    milestone: M2
    status: blocked
    derived_from: ["보안 관점 확장 제안: 개인정보 포함", "REQ-001에서 파생"]
  - id: REQ-004
    title: "고아 요구사항"
    priority: could
    status: todo
  - id: REQ-005
    title: "취소 처리"
    priority: could
    owner: bob
    milestone: M2
    status: todo
    links: {doc: "javascript:alert(1)"}
"""


class GraphV161Test(unittest.TestCase):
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

    def tearDown(self):
        self.tmp.cleanup()

    def write(self, rel, text):
        path = os.path.join(self.proj, rel)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8", newline="\n") as f:
            f.write(text)

    def pm(self, *extra):
        return subprocess.run(
            [sys.executable, self.script, "--project-dir", self.proj,
             "--today", "2026-12-16", *extra],
            capture_output=True, text=True, encoding="utf-8", cwd=self.proj)

    def dashboard(self, spec=SPEC):
        if spec is not None:
            self.write("spec-seed.yaml", spec)
        r = self.pm("--html")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        with open(os.path.join(self.proj, "docs", "pm-dashboard.html"),
                  encoding="utf-8") as f:
            return f.read()

    def graph_panel(self, body):
        return body.split('id="panel-graph"', 1)[1]

    def test_graph_tab_structure(self):
        body = self.dashboard()
        self.assertIn(">그래프<", body)
        self.assertEqual(body.count('class="tab" role="tab"'), 7)
        self.assertEqual(body.count('role="tabpanel" aria-labelledby'), 7)
        self.assertIn('id="panel-graph" role="tabpanel" '
                      'aria-labelledby="tab-graph" hidden', body)
        # 기본 개요 유지, 키보드 이동 유지
        self.assertIn('id="panel-overview" role="tabpanel" '
                      'aria-labelledby="tab-overview">', body)
        for marker in ("ArrowRight", "ArrowLeft", "Home", "End"):
            self.assertIn(marker, body, marker)

    def test_nodes_and_edges(self):
        g = self.graph_panel(self.dashboard())
        # 노드: REQ 5 + 마일스톤 2 + 담당자 2
        self.assertEqual(g.count('data-node-id="'), 9)
        for node_id in ("req:REQ-001", "req:REQ-004", "milestone:M1",
                        "milestone:M2", "owner:alice", "owner:bob"):
            self.assertIn(f'data-node-id="{node_id}"', g, node_id)
        for node_type in ("req", "milestone", "owner"):
            self.assertIn(f'data-node-type="{node_type}"', g)
        # 엣지: 마일스톤 4(REQ-004 없음) + 담당자 4 + 파생 2(REQ-002, REQ-003)
        self.assertEqual(g.count('data-edge-kind="milestone"'), 4)
        self.assertEqual(g.count('data-edge-kind="owner"'), 4)
        self.assertEqual(g.count('data-edge-kind="derived"'), 2)
        self.assertIn('data-source="req:REQ-002" data-target="req:REQ-001"', g)
        # 자유 텍스트 출처는 노드를 만들지 않는다 (상세 표시에만 쓴다)
        self.assertNotIn('data-node-id="req:보안', g)
        self.assertIn("보안 관점 확장 제안", g)
        # 인라인 SVG, 외부 참조 0
        self.assertIn("<svg", g)
        for marker in ("src=", "<link", "@import", "url("):
            self.assertNotIn(marker, g, marker)

    def test_orphan_req_marked(self):
        g = self.graph_panel(self.dashboard())
        # REQ-004: 담당·마일스톤·파생 연결 없음 → 고아로 구분 표시
        node = g.split('data-node-id="req:REQ-004"', 1)[1].split("</g>", 1)[0]
        self.assertIn("orphan", g.split('data-node-id="req:REQ-004"', 1)[0]
                      .rsplit('class="graph-node', 1)[1])
        self.assertIn("추적 끊김", g)
        self.assertRegex(g, r"연결 없는 REQ 1건")
        # 연결 있는 REQ는 고아가 아니다
        before = g.split('data-node-id="req:REQ-001"', 1)[0]
        self.assertNotIn("orphan", before.rsplit('class="graph-node', 1)[1])

    def test_interactions_present(self):
        g = self.graph_panel(self.dashboard())
        body = self.dashboard()
        # 검색, 타입 필터, 확대/축소, 상세 패널, 범례
        self.assertIn('id="graph-search"', g)
        for value in ("req", "milestone", "owner"):
            self.assertIn(f'data-graph-filter="{value}"', g)
        for btn in ("graph-zoom-in", "graph-zoom-out", "graph-zoom-reset"):
            self.assertIn(f'id="{btn}"', g)
        self.assertIn('id="graph-detail"', g)
        self.assertIn("범례", g)
        # 드래그/호버/선택/팬/휠 줌 JS
        for marker in ("pointerdown", "pointermove", "mouseenter",
                       "graph-node", "wheel"):
            self.assertIn(marker, body, marker)
        # 노드 키보드 접근
        self.assertIn('tabindex="0"', g)
        # JS 꺼짐 안내
        self.assertIn("<noscript>", g)

    def test_escape_and_dangerous_link(self):
        spec = """project: x
requirements:
  - id: REQ-001
    title: "<script>alert(1)</script>"
    owner: "<b>eve</b>"
    milestone: "<i>M</i>"
    status: todo
    links: {doc: "javascript:alert(2)"}
"""
        body = self.dashboard(spec)
        g = self.graph_panel(body)
        self.assertIn("&lt;script&gt;alert(1)&lt;/script&gt;", g)
        self.assertNotIn("<script>alert", body)
        self.assertNotIn("javascript:", body)
        self.assertIn("&lt;b&gt;eve&lt;/b&gt;", g)

    def test_empty_graph_state(self):
        body = self.dashboard(spec=None)
        g = self.graph_panel(body)
        self.assertIn("empty-state", g)
        self.assertIn("그래프로 표시할 요구사항이 없습니다", g)
        self.assertNotIn('data-node-id="', g)

    def test_node_cap_and_warning(self):
        reqs = "\n".join(
            f"  - id: REQ-{i:04d}\n    title: 요구사항 {i}\n"
            f"    owner: owner{i % 5}\n    milestone: M{i % 3}\n"
            f"    status: todo" for i in range(450))
        body = self.dashboard("project: x\nrequirements:\n" + reqs + "\n")
        g = self.graph_panel(body)
        self.assertLessEqual(g.count('data-node-id="'), 400)
        self.assertIn("상한", g)
        self.assertRegex(g, r"전체 노드 \d+개 중 \d+개만 표시")

    def test_deterministic_layout(self):
        first = self.graph_panel(self.dashboard())
        second = self.graph_panel(self.dashboard())
        svg1 = first.split("<svg", 1)[1].split("</svg>", 1)[0]
        svg2 = second.split("<svg", 1)[1].split("</svg>", 1)[0]
        self.assertEqual(svg1, svg2)

    def test_design_rules_graph(self):
        body = self.dashboard()
        g = self.graph_panel(body)
        self.assertNotIn("gradient", body)
        self.assertNotIn("box-shadow", body)
        for radius in re.findall(r"border-radius:(\d+)px", body):
            self.assertLessEqual(int(radius), 8)
        self.assertIsNone(re.search(r"[\U0001F300-\U0001FAFF☀-➿]", body))
        self.assertIn("tabular-nums", body)
        # 긴 제목 말줄임 (SVG 라벨 + title 툴팁)
        self.assertIn("…", g)
        self.assertIn("<title>", g)

    def test_json_graph_field(self):
        self.write("spec-seed.yaml", SPEC)
        r = self.pm("--json")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        report = json.loads(r.stdout)
        graph = report["graph"]
        self.assertEqual(len(graph["nodes"]), 9)
        kinds = {}
        for e in graph["edges"]:
            kinds[e["kind"]] = kinds.get(e["kind"], 0) + 1
        self.assertEqual(kinds, {"milestone": 4, "owner": 4, "derived": 2})
        self.assertEqual(graph["orphan_req_ids"], ["REQ-004"])
        self.assertFalse(graph["truncated"])
        items = {i["id"]: i for i in report["items"]}
        self.assertEqual(items["REQ-002"]["derived_from"], "REQ-001")

    def test_version_161_docs(self):
        self.assertIn("0.10.0", read("README.md"))
        self.assertIn("버전: 0.10.0", read("SKILL.md"))
        self.assertIn('SKILL_VERSION = "0.10.0"',
                      read("scripts/render_harness.py"))
        self.assertIn("## 1.7.0", read("CHANGELOG.md"))
        self.assertIn("그래프", read("README.md"))


if __name__ == "__main__":
    unittest.main()
