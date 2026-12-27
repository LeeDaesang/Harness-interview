#!/usr/bin/env python3
"""데이터베이스 설계 스펙 구조·검증·코드 연관성 테스트."""
import copy
import datetime
import os
import re
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts"))
import _spec_schema as schema  # noqa: E402
import impact_check  # noqa: E402
import pm_report_template as pm  # noqa: E402
import req_check  # noqa: E402


def base_seed():
    return {
        "project": "order",
        "problem": "주문 누락",
        "users": ["고객"],
        "scope_in": ["주문 생성"],
        "nonfunctional": ["개인정보 암호화 저장, 보안 인증, 데이터 보존"],
        "requirements": [
            {"id": "RFP-001", "title": "주문 정책",
             "requirement_kind": "planning", "priority": "must",
             "purpose": "주문 문의 비용을 줄인다",
             "success_metrics": [{"id": "MET-101",
                                  "text": "문의율 월 10% 이하",
                                  "baseline": "월 18%",
                                  "measure": {"owner": "기획",
                                              "when": "출시 후 4주",
                                              "source": "문의 로그"}}],
             "scope_out": ["배송 추적 제외"], "approver": "운영팀장",
             "policy_rules": [{"id": "POL-101", "text": "본인 주문만 조회"}],
             "acceptance": [{"id": "AC-101", "format": "checklist",
                             "checklist": ["문의율 월 10% 이하"],
                             "verifies": ["MET-101"],
                             "verification": ["TEST-101"]}],
             "tests": [{"id": "TEST-101", "path": "tests/test_policy.py"}]},
            {"id": "SRS-001", "title": "주문 생성 API",
             "requirement_kind": "development", "covers": ["RFP-001"],
             "modules": ["order"], "priority": "must", "owner": "team-a",
             "due": "2027-01-15", "status": "todo",
             "database_tables": ["DB-001"],
             "success_goal": "중복 없는 주문 생성을 보장한다",
             "success_criteria": [{"id": "SC-001",
                                   "text": "중복 주문 0건",
                                   "verification": ["TEST-001"],
                                   "origin": "user"}],
             "acceptance": [{"id": "AC-001", "format": "checklist",
                             "checklist": ["주문 1건 생성"],
                             "verifies": ["SC-001"],
                             "verification": ["TEST-001"]}],
             "tests": [{"id": "TEST-001", "path": "tests/test_order.py"}],
             "scope_out": ["결제 승인 제외"],
             "policy_rules": [{"id": "POL-001", "text": "멱등 키 1건만 생성"}],
             "exceptions": [{"id": "EXC-001", "text": "재고 부족 시 409"}],
             "code_paths": ["src/order/create.py"]},
        ],
        "database": {
            "decision": "required",
            "tables": [{
                "id": "DB-001", "name": "orders", "title": "주문",
                "purpose": "주문 원장 저장",
                "owner_module": "order", "srs": ["SRS-001"],
                "columns": [
                    {"name": "id", "type": "bigint", "primary_key": True,
                     "nullable": False},
                    {"name": "customer_id", "type": "bigint",
                     "nullable": False, "references": "customers.id"},
                    {"name": "idempotency_key", "type": "varchar(64)",
                     "nullable": False, "unique": True},
                    {"name": "created_at", "type": "timestamptz",
                     "nullable": False},
                ],
                "indexes": [{"name": "idx_orders_customer_created",
                             "columns": ["customer_id", "created_at"]}],
                "retention": "5년 보관 후 익명화",
                "code_paths": ["src/order/models.py"],
                "migrations": [{"id": "MIG-001",
                                "path": "db/migrations/0001_orders.sql",
                                "description": "orders 테이블 생성",
                                "rollback": "orders 테이블 삭제"}],
            }, {
                "id": "DB-002", "name": "customers", "title": "고객",
                "purpose": "고객 식별자 저장",
                "owner_module": "order", "srs": ["SRS-001"],
                "columns": [{"name": "id", "type": "bigint",
                             "primary_key": True, "nullable": False}],
                "retention": "탈퇴 후 30일 보관 후 삭제",
                "code_paths": ["src/order/models.py"],
                "migrations": [{"id": "MIG-002",
                                "path": "db/migrations/0000_customers.sql",
                                "description": "customers 테이블 생성",
                                "rollback": "customers 테이블 삭제"}],
            }],
        },
    }


def codes(findings, severity=None):
    return [f["code"] for f in findings
            if severity is None or f["severity"] == severity]


class DatabaseDesignTest(unittest.TestCase):
    def test_normalize_database(self):
        db = schema.normalize_database(base_seed())
        self.assertEqual(db["decision"], "required")
        self.assertEqual([t["id"] for t in db["tables"]],
                         ["DB-001", "DB-002"])
        table = db["tables"][0]
        self.assertEqual(table["name"], "orders")
        self.assertEqual(table["primary_key"], ["id"])
        self.assertEqual(table["columns"][1]["references"],
                         "customers.id")
        self.assertEqual(table["migrations"][0]["path"],
                         "db/migrations/0001_orders.sql")

    def test_valid_database_no_p1(self):
        findings = req_check.check(base_seed(), "none")
        db_codes = [c for c in codes(findings, "P1")
                    if c.startswith("database")]
        self.assertEqual(db_codes, [])

    def test_no_database_project_can_omit(self):
        seed = base_seed()
        seed["database"] = {"decision": "not_applicable",
                            "reason": "파일 입력만 처리하고 저장하지 않는다"}
        seed["requirements"][1].pop("database_tables")
        findings = req_check.check(seed, "none")
        self.assertNotIn("database-design-missing",
                         codes(findings, "P1"))

    def test_not_applicable_without_reason_p1(self):
        seed = base_seed()
        seed["database"] = {"decision": "not_applicable"}
        seed["requirements"][1].pop("database_tables")
        self.assertIn("database-decision-format",
                      codes(req_check.check(seed, "none"), "P1"))

    def test_duplicate_table_and_column_p1(self):
        seed = base_seed()
        dup = copy.deepcopy(seed["database"]["tables"][0])
        seed["database"]["tables"].append(dup)
        seed["database"]["tables"][0]["columns"].append(
            {"name": "id", "type": "bigint"})
        found = codes(req_check.check(seed, "none"), "P1")
        self.assertIn("database-table-duplicate", found)
        self.assertIn("database-column-duplicate", found)

    def test_dangling_fk_index_srs_p1(self):
        seed = base_seed()
        table = seed["database"]["tables"][0]
        table["columns"][1]["references"] = "members.id"
        table["indexes"][0]["columns"] = ["missing_col"]
        table["srs"] = ["SRS-999"]
        found = codes(req_check.check(seed, "none"), "P1")
        self.assertIn("database-reference-dangling", found)
        self.assertIn("database-index-dangling", found)
        self.assertIn("database-srs-dangling", found)

    def test_srs_database_table_dangling_p1(self):
        seed = base_seed()
        seed["requirements"][1]["database_tables"] = ["DB-999"]
        self.assertIn("database-table-dangling",
                      codes(req_check.check(seed, "none"), "P1"))

    def test_missing_pk_retention_migration_code_paths_p1(self):
        seed = base_seed()
        table = seed["database"]["tables"][0]
        for col in table["columns"]:
            col.pop("primary_key", None)
        table.pop("retention")
        table.pop("migrations")
        table.pop("code_paths")
        found = codes(req_check.check(seed, "none"), "P1")
        self.assertIn("database-format", found)
        self.assertIn("database-migration-missing", found)
        self.assertIn("database-code-paths-missing", found)

    def test_schema_change_without_new_migration_p1(self):
        seed = base_seed()
        snapshot = copy.deepcopy(seed)
        # 스냅샷 이후 컬럼 추가, 새 마이그레이션 없음
        seed["database"]["tables"][0]["columns"].append(
            {"name": "memo", "type": "text", "nullable": True})
        # 스냅샷 비교는 req_check 헬퍼로 직접 검증
        findings = req_check.database_findings(
            seed, {"RFP-001": seed["requirements"][0],
                   "SRS-001": seed["requirements"][1]},
            {"RFP-001": "planning", "SRS-001": "development"},
            snapshot_seed=snapshot)
        self.assertIn("database-schema-change-without-migration",
                      codes(findings, "P1"))
        # 새 마이그레이션을 추가하면 통과
        seed["database"]["tables"][0]["migrations"].append(
            {"id": "MIG-003", "path": "db/migrations/0002_memo.sql",
             "description": "memo 컬럼 추가", "rollback": "memo 컬럼 삭제"})
        findings = req_check.database_findings(
            seed, {"RFP-001": seed["requirements"][0],
                   "SRS-001": seed["requirements"][1]},
            {"RFP-001": "planning", "SRS-001": "development"},
            snapshot_seed=snapshot)
        self.assertNotIn("database-schema-change-without-migration",
                         codes(findings, "P1"))

    def test_impact_via_migration_and_model_code_paths(self):
        result = impact_check.analyze(
            ["db/migrations/0001_orders.sql"], base_seed())
        self.assertEqual([t["id"] for t in result["database_tables"]],
                         ["DB-001"])
        impacted = {i["id"]: i for i in result["impacted"]}
        self.assertIn("database", impacted["SRS-001"]["via"])
        self.assertIn("RFP-001", impacted)
        result2 = impact_check.analyze(
            ["src/order/models.py"], base_seed())
        self.assertEqual(
            sorted(t["id"] for t in result2["database_tables"]),
            ["DB-001", "DB-002"])

    def test_dashboard_erd_boxes_and_fk_edges(self):
        tables = pm.normalize_database_tables(base_seed()["database"])
        report = {"items": [], "structure": {
            "rfp": [], "interfaces": [], "database_tables": tables}}
        html = pm._database_panel(report)
        self.assertNotIn("ERD 구성", pm._structure_panel(report))
        self.assertIn('class="erd-details"', html)
        self.assertIn('data-erd-table="DB-001"', html)
        self.assertIn('data-erd-table="DB-002"', html)
        self.assertIn('data-erd-edge="DB-001.customer_id-&gt;DB-002.id"', html)
        self.assertIn(">PK<", html)
        self.assertIn(">FK<", html)
        self.assertIn("customer_id", html)
        self.assertIn("bigint", html)

    def test_dashboard_erd_many_tables_folded_and_escaped(self):
        tables = []
        for i in range(1, 11):
            tables.append({"id": f"DB-{i:03d}", "name": f"t{i}<x>",
                           "columns": [{"name": "id", "type": "bigint",
                                        "primary_key": True,
                                        "references": ""}],
                           "srs": [], "indexes": [], "code_paths": [],
                           "migrations": []})
        report = {"items": [], "structure": {
            "rfp": [], "interfaces": [], "database_tables": tables}}
        html = pm._database_panel(report)
        self.assertIn('<details class="erd-details">', html)
        self.assertNotIn('<details class="erd-details" open>', html)
        self.assertIn("t1&lt;x&gt;", html)
        self.assertNotIn("t1<x>", html)

    def _dashboard_html(self, tables):
        report = pm.build_report(
            [], datetime.date(2026, 12, 27), 3, [], [],
            database_tables=tables)
        report.update({"project": "샘플", "generated_at": "2026-12-27",
                       "items": [], "today": "2026-12-27",
                       "pm_mode": "basic", "overdue_warn_days": 3,
                       "sources": [], "warnings": [], "changes": None})
        return pm.render_html(report)

    def test_dashboard_database_tab_next_to_requirements(self):
        tables = pm.normalize_database_tables(base_seed()["database"])
        body = self._dashboard_html(tables)
        self.assertEqual(
            re.findall(r'id="tab-([a-z]+)"', body),
            ["overview", "requirements", "database"])
        self.assertIn(">데이터베이스<", body)
        requirements = body.split('id="panel-requirements"', 1)[1].split(
            'id="panel-database"', 1)[0]
        self.assertNotIn("ERD 구성", requirements)
        self.assertNotIn("데이터베이스 설계", requirements)
        database = body.split('id="panel-database"', 1)[1]
        self.assertIn("ERD 구성", database)
        self.assertIn("DB-001 orders", database)
        self.assertIn("마이그레이션", database)

    def test_dashboard_database_tab_hidden_without_tables(self):
        body = self._dashboard_html([])
        self.assertNotIn('id="tab-database"', body)
        self.assertNotIn('id="panel-database"', body)
        self.assertIn("데이터베이스", body.split(
            'id="hidden-tabs-hint"', 1)[1].split("</p>", 1)[0])

    def test_impact_database_arg(self):
        result = impact_check.analyze([], base_seed(),
                                      database_tables=["DB-001"])
        self.assertIn("SRS-001",
                      [i["id"] for i in result["impacted"]])


if __name__ == "__main__":
    unittest.main()
