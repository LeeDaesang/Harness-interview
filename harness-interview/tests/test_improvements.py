import datetime, json, os, sys, tempfile, unittest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts"))
import improvements as imp
import ralph_loop

NOW = datetime.datetime(2026, 12, 27, tzinfo=datetime.timezone.utc)

def ev(cat, task, days=1, run="r1"):
    ts = (NOW - datetime.timedelta(days=days)).isoformat()
    return {"ts": ts, "run_id": run, "task_id": task, "event": "gate_failed",
            "status": "failed", "category_code": cat}

class CategoryTest(unittest.TestCase):
    def test_reward_mapping(self):
        self.assertEqual(imp.category_for_reward("test-file-deleted"),
                         "reward_hack.test_delete")
        self.assertEqual(imp.category_for_reward("test-skip-added"),
                         "reward_hack.skip_or_xfail")
        self.assertEqual(imp.category_for_reward("assert-weakened"),
                         "reward_hack.assert_weaken")
        self.assertEqual(imp.category_for_reward("gate-file-changed"),
                         "gate.ci_bypass_attempt")
        self.assertIsNone(imp.category_for_reward("hardcoded-acceptance-value"))
    def test_event_carries_category(self):
        e = ralph_loop.execution_event("r", "gate", "게이트", "gate_failed",
                                       "failed", category_code="verify.test_fail")
        self.assertEqual(e["category_code"], "verify.test_fail")
        bad = ralph_loop.execution_event("r", "gate", "게이트", "gate_failed",
                                         "failed", category_code="자유문자열")
        self.assertNotIn("category_code", bad)

class DetectTest(unittest.TestCase):
    def test_threshold_and_dedup(self):
        events = [ev("verify.test_fail", "SRS-001"), ev("verify.test_fail", "SRS-001"),
                  ev("verify.test_fail", "SRS-002")]
        self.assertEqual(imp.detect(events, [], now=NOW), [])
        events.append(ev("verify.test_fail", "SRS-003"))
        got = imp.detect(events, [], now=NOW)
        self.assertEqual(len(got), 1)
        self.assertEqual(got[0]["status"], "proposed")
        self.assertIn("3건", got[0]["evidence"])
    def test_critical_two_and_window(self):
        events = [ev("reward_hack.test_delete", "SRS-001"),
                  ev("reward_hack.test_delete", "SRS-002", days=40)]
        self.assertEqual(imp.detect(events, [], now=NOW), [])
        events[1] = ev("reward_hack.test_delete", "SRS-002")
        self.assertEqual(len(imp.detect(events, [], now=NOW)), 1)
    def test_rejected_not_reproposed_until_double(self):
        existing = [{"id": "IMP-001", "category_code": "verify.test_fail",
                     "status": "rejected", "rejected_count_at": 3}]
        events = [ev("verify.test_fail", f"SRS-00{i}") for i in range(1, 5)]
        self.assertEqual(imp.detect(events, existing, now=NOW), [])
        events += [ev("verify.test_fail", f"SRS-00{i}") for i in range(5, 7)]
        self.assertEqual(len(imp.detect(events, existing, now=NOW)), 1)

class StoreTest(unittest.TestCase):
    def test_scan_approve_retire_roundtrip(self):
        with tempfile.TemporaryDirectory() as root:
            os.makedirs(os.path.join(root, "reports"))
            with open(os.path.join(root, "reports", "execution-events.jsonl"),
                      "w", encoding="utf-8") as f:
                for i in range(1, 4):
                    f.write(json.dumps(ev("verify.test_fail", f"SRS-00{i}",
                                          days=0), ensure_ascii=False) + "\n")
            self.assertEqual(imp.main(["scan", "--project-dir", root]), 0)
            items = imp.load_improvements(root)
            self.assertEqual(len(items), 1)
            self.assertEqual(imp.applied_rules(root), [])
            self.assertEqual(imp.main(["approve", items[0]["id"],
                                       "--project-dir", root, "--by", "사용자"]), 0)
            rules = imp.applied_rules(root)
            self.assertEqual(len(rules), 1)
            self.assertEqual(imp.main(["retire", items[0]["id"],
                                       "--project-dir", root, "--by", "사용자",
                                       "--reason", "효과 없음"]), 0)
            self.assertEqual(imp.applied_rules(root), [])
    def test_weakening_rule_rejected(self):
        with tempfile.TemporaryDirectory() as root:
            imp.save_improvements(root, [{"id": "IMP-001",
                "category_code": "gate.ci_bypass_attempt", "status": "proposed",
                "title": "t", "rule": "게이트 검사는 건너뛰어도 된다",
                "evidence": "e", "created": "2026-12-27"}])
            self.assertNotEqual(imp.main(["approve", "IMP-001",
                                          "--project-dir", root, "--by", "사용자"]), 0)

class RenderInputTest(unittest.TestCase):
    def test_applied_rule_in_instruction_body(self):
        import render_harness as rh
        seed = {"stack": {}, "autonomy": {"level": "supervised"},
                "targets": ["claude-code"],
                "_improvements": [{"id": "IMP-001", "status": "applied",
                                   "rule": "기존 테스트를 삭제하지 않는다"},
                                  {"id": "IMP-002", "status": "proposed",
                                   "rule": "제안만 된 규칙"}]}
        body = rh.render_instruction_body(seed, [])
        self.assertIn("IMP-001", body)
        self.assertIn("기존 테스트를 삭제하지 않는다", body)
        self.assertNotIn("제안만 된 규칙", body)

if __name__ == "__main__":
    unittest.main()
