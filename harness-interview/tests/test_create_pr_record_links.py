"""create_pr --record-links(0.12.30): links.pr/ci 자동 기록."""
import importlib.util
import os
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPTS = os.path.join(ROOT, "scripts")


def load_template():
    spec = importlib.util.spec_from_file_location(
        "create_pr_template",
        os.path.join(SCRIPTS, "create_pr_template.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


cpt = load_template()
PR = "https://github.com/example-org/example-repo/pull/12"
CI = PR + "/checks"

SEED = """project: demo
requirements:
  - id: SRS-001
    title: "주문 생성"
    status: done
    links: {doc: "docs/adr/0001.md"}
  - id: SRS-002
    title: "주문 조회"
    status: todo
    acceptance:
      - id: AC-001
        format: checklist
open_questions: []
"""


class ExtractUrlTest(unittest.TestCase):
    def test_extract_prefers_pull_url(self):
        out = "Creating pull request...\nhttps://example.com/help\n" + PR
        self.assertEqual(cpt.extract_pr_url(out), PR)

    def test_extract_gitlab_mr_and_derive_ci(self):
        mr = "https://gitlab.com/group/proj/-/merge_requests/7"
        self.assertEqual(cpt.extract_pr_url("MR: " + mr), mr)
        self.assertEqual(cpt.derive_ci_url(mr), mr + "/pipelines")
        self.assertEqual(cpt.derive_ci_url(PR), CI)
        self.assertEqual(cpt.derive_ci_url("https://example.com/x"), "")


class RecordLinksTextTest(unittest.TestCase):
    def test_done_targets_only_and_flow_links_preserved(self):
        out, ids = cpt.record_links_text(SEED, [], PR, CI)
        self.assertEqual(ids, ["SRS-001"])
        self.assertIn(
            'links: {doc: "docs/adr/0001.md", pr: "%s", ci: "%s"}'
            % (PR, CI), out)
        self.assertNotIn("SRS-002\n    title: \"주문 조회\"\n"
                         "    status: todo\n    links", out)

    def test_explicit_target_inserts_after_status(self):
        out, ids = cpt.record_links_text(SEED, ["SRS-002"], PR, CI)
        self.assertEqual(ids, ["SRS-002"])
        self.assertIn('status: todo\n    links: {pr: "%s", ci: "%s"}'
                      % (PR, CI), out)

    def test_block_links_replace_and_insert(self):
        seed = SEED.replace(
            '    links: {doc: "docs/adr/0001.md"}',
            '    links:\n      doc: "docs/adr/0001.md"\n'
            '      pr: "https://old.example/pull/1"')
        out, _ = cpt.record_links_text(seed, ["SRS-001"], PR, CI)
        self.assertIn('      pr: "%s"' % PR, out)
        self.assertIn('      ci: "%s"' % CI, out)
        self.assertIn('      doc: "docs/adr/0001.md"', out)
        self.assertNotIn("old.example", out)

    def test_pr_url_alias_updated(self):
        seed = SEED.replace(
            '    links: {doc: "docs/adr/0001.md"}',
            '    pr_url: "https://old.example/pull/1"')
        out, _ = cpt.record_links_text(seed, ["SRS-001"], PR, CI)
        self.assertIn('    pr_url: "%s"' % PR, out)
        self.assertIn('    ci_url: "%s"' % CI, out)

    def test_pr_only_without_ci(self):
        out, _ = cpt.record_links_text(SEED, ["SRS-001"], PR, "")
        self.assertIn('pr: "%s"}' % PR, out)
        self.assertNotIn("ci:", out.split("SRS-002")[0])

    def test_missing_target_rejected_without_partial(self):
        with self.assertRaises(ValueError):
            cpt.record_links_text(SEED, ["SRS-001", "SRS-999"], PR, CI)

    def test_no_done_rejected(self):
        seed = SEED.replace("status: done", "status: todo")
        with self.assertRaises(ValueError):
            cpt.record_links_text(seed, [], PR, CI)

    def test_scalar_links_rejected(self):
        seed = SEED.replace('links: {doc: "docs/adr/0001.md"}',
                            'links: "docs/adr/0001.md"')
        with self.assertRaises(ValueError):
            cpt.record_links_text(seed, ["SRS-001"], PR, CI)

    def test_bad_url_rejected(self):
        with self.assertRaises(ValueError):
            cpt.record_links_text(SEED, ["SRS-001"], "not-a-url", CI)

    def test_idempotent(self):
        once, _ = cpt.record_links_text(SEED, [], PR, CI)
        twice, _ = cpt.record_links_text(once, [], PR, CI)
        self.assertEqual(once, twice)


class RecordLinksFileTest(unittest.TestCase):
    def test_file_roundtrip_and_unchanged(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "spec-seed.yaml")
            with open(path, "w", encoding="utf-8") as f:
                f.write(SEED)
            ids, changed = cpt.record_links_file(path, [], PR, CI)
            self.assertEqual((ids, changed), (["SRS-001"], True))
            ids, changed = cpt.record_links_file(path, [], PR, CI)
            self.assertEqual((ids, changed), (["SRS-001"], False))

    def test_missing_file_rejected(self):
        with self.assertRaises(ValueError):
            cpt.record_links_file("/nonexistent/spec-seed.yaml",
                                  [], PR, CI)


if __name__ == "__main__":
    unittest.main()
