import pathlib, sys, unittest
ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

class VaccineFollowup(unittest.TestCase):
    def test_no_mixed_mode_term(self):
        skill = (ROOT / "SKILL.md").read_text(encoding="utf-8")
        self.assertNotIn("mixed-mode", skill.lower())
        self.assertIn("in-depth interview", skill.lower())

    def test_prompt_temp_atexit_cleanup(self):
        import ralph_loop
        self.assertTrue(hasattr(ralph_loop, "_cleanup_prompt_file"))

    def test_mcp_unpinned_warning_mentions_supply_chain(self):
        src = (ROOT / "scripts" / "render_harness.py").read_text(encoding="utf-8")
        self.assertIn("공급망", src.split("def mcp_info_for")[1].split("def ")[0])

if __name__ == "__main__":
    unittest.main()
