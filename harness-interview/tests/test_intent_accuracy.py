import os, sys, unittest
ROOT = os.path.join(os.path.dirname(__file__), "..")
sys.path.insert(0, os.path.join(ROOT, "scripts"))
import req_check

def read(rel):
    with open(os.path.join(ROOT, rel), encoding="utf-8") as f:
        return f.read()

class IntentAccuracyTest(unittest.TestCase):
    def test_three_line_recheck_wording(self):
        for rel in ("SKILL.md", "references/spec-interview.md",
                    "references/easy-mode.md"):
            text = read(rel)
            self.assertIn("3줄 되묻기", text, rel)
            self.assertIn("다른 곳만 짚어", text, rel)
    def test_clarity_evidence_missing_finding(self):
        seed = {"interview": {"clarity": {"problem": 0.9, "scope": 0.9}},
                "requirements": []}
        codes = [f["code"] for f in req_check.check(seed, "basic")]
        self.assertIn("clarity-evidence-missing", codes)
    def test_clarity_evidence_present_no_finding(self):
        seed = {"interview": {"clarity": {"problem": 0.9, "scope": 0.9},
                "clarity_evidence": {"problem": "사용자: 주문이 누락돼요",
                                     "scope": "문서: 이번엔 조회만"}},
                "requirements": []}
        codes = [f["code"] for f in req_check.check(seed, "basic")]
        self.assertNotIn("clarity-evidence-missing", codes)

if __name__ == "__main__":
    unittest.main()
