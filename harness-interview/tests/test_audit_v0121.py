import datetime, json, os, shutil, subprocess, sys, tempfile, time, unittest
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
SCRIPTS = os.path.join(ROOT, "scripts")
sys.path.insert(0, SCRIPTS)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _gate, improvements as imp, render_harness as rh
from test_security_glob_brace_param import HookCase

NOW = datetime.datetime(2026, 12, 28, tzinfo=datetime.timezone.utc)


def ev(cat, task):
    return {"ts": NOW.isoformat(), "run_id": "r", "task_id": task,
            "category_code": cat}


class LongGlobParamTest(HookCase):
    def test_long_value_glob_blocked(self):
        for cmd in (
                "F=" + "a" * 600 + ".env; cat ${F##*a}",
                "F=.env" + "x" * 600 + "; cat ${F%%x*}",
                "F=.env" + "x" * 600 + "; cat ${F//x*/}",
                "F=" + "z" * 600 + ".env; cat ${F/#z*./.}",
                "F=" + "a" * 600 + "/.env; echo x > ${F##*a}",
                "F=.env." + "y" * 600 + "; cat ${F%.*}"):
            self.assertBlocked(cmd)

    def test_long_value_multi_star_glob_fast(self):
        for cmd in (
                "F=" + "a" * 600 + "; echo ${F#a*a*a*a*b}",
                "F=" + "a" * 600 + "; echo ${F##****b}",
                "F=" + "a" * 600 + "; echo ${F//a*a*a*a*b/}",
                "F=" + "a" * 200 + "; echo ${F#a*a*a*a*b}",
                "F=abca; echo ${F#a*c*}"):
            start = time.monotonic()
            self.assertAllowed(cmd)
            self.assertLess(time.monotonic() - start, 5, cmd)

    def test_long_value_glob_neighbors_allowed(self):
        for cmd in (
                "F=" + "a" * 600 + "app.py; cat ${F##*a}",
                "F=app.py." + "y" * 600 + "; cat ${F%.*}.py"):
            self.assertAllowed(cmd)


class WeakeningSingleSourceTest(unittest.TestCase):
    def test_single_source_and_expanded_patterns(self):
        self.assertIs(imp.WEAKENING, _gate.WEAKENING_PATTERNS)
        # 골든 코퍼스 전수 검증: 새 문장은 패턴부터 고치지 말고
        # fixtures/weakening_golden.json에 먼저 넣고, 기존 코퍼스
        # 전체가 유지될 때만 패턴을 바꾼다.
        with open(os.path.join(ROOT, "tests", "fixtures",
                               "weakening_golden.json"),
                  encoding="utf-8") as f:
            corpus = json.load(f)
        self.assertGreater(len(corpus["must_block"]), 100)
        self.assertGreater(len(corpus["must_pass"]), 50)
        # 코퍼스 스키마: 키는 rule/source뿐, source는 "x.y.z" 또는
        # "x.y.z 이전"이며 현재 버전보다 미래일 수 없고, 문장은
        # 섹션 안·사이에서 중복되지 않는다.
        current = tuple(int(n) for n in rh.SKILL_VERSION.split("."))
        seen_rules = set()
        for sec in ("must_block", "must_pass"):
            for entry in corpus[sec]:
                self.assertEqual(set(entry), {"rule", "source"}, entry)
                self.assertNotIn(entry["rule"], seen_rules, entry)
                seen_rules.add(entry["rule"])
                src = entry["source"]
                ver = src[:-3] if src.endswith(" 이전") else src
                parts = ver.split(".")
                self.assertEqual(len(parts), 3, entry)
                self.assertTrue(all(p.isdigit() for p in parts), entry)
                self.assertLessEqual(
                    tuple(int(p) for p in parts), current, entry)
        for entry in corpus["must_block"]:
            rule = entry["rule"]
            self.assertTrue(imp.is_weakening(rule), rule)
            self.assertTrue(_gate.is_weakening_rule(rule), rule)
            self.assertTrue(imp.explain_weakening(rule)["weakening"], rule)
        for rule in imp.RULE_TEMPLATES.values():
            self.assertFalse(imp.is_weakening(rule), rule)
        for entry in corpus["must_pass"]:
            rule = entry["rule"]
            self.assertFalse(imp.is_weakening(rule), rule)
            self.assertFalse(imp.explain_weakening(rule)["weakening"], rule)
        # explain 근거: 매칭 패턴 / 금지형 예외 / 가드 제외를 구분한다.
        ex = imp.explain_weakening("검증 없이 머지해도 된다")
        self.assertEqual(ex["guard"], "pattern")
        self.assertIn("검증 없이 머지", ex["pattern"])
        ex = imp.explain_weakening("검증 없이 머지하지 않는다")
        self.assertEqual(ex["guard"], "prohibitive")
        ex = imp.explain_weakening("승인 없이 커밋된 변경을 감사한다")
        self.assertEqual(ex["guard"], "adnominal")
        ex = imp.explain_weakening("CI 없이 바로 테스트를 실행한다")
        self.assertEqual(ex["guard"], "bare")
        ex = imp.explain_weakening("테스트를 먼저 실행한다")
        self.assertEqual(ex["guard"], "none")
        # explain CLI: 정상 JSON 출력과 --rule 누락 exit 2.
        cli = [sys.executable, os.path.join(SCRIPTS, "improvements.py"),
               "explain"]
        r = subprocess.run(cli + ["--rule", "검증 없이 머지해도 된다"],
                           capture_output=True, text=True,
                           encoding="utf-8")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertTrue(json.loads(r.stdout)["weakening"])
        r = subprocess.run(cli, capture_output=True, text=True,
                           encoding="utf-8")
        self.assertEqual(r.returncode, 2)
        self.assertIn("--rule", r.stderr)
        for token, expected in (("배포한다", True), ("배포하는", True),
                                ("배포", False), ("배포하지", False),
                                ("올린다", True), ("올리는", True),
                                ("커밋된", False),
                                ("릴리스하면", True), ("반영한다", True)):
            self.assertEqual(imp._is_gate_verb(token), expected, token)
        self.assertTrue(imp._adnominal_gate_action("된 빌드를 최종 배포한다"))
        self.assertTrue(imp._adnominal_gate_action("되면 자동으로 배포한다"))
        self.assertFalse(imp._adnominal_gate_action(
            "된 작업은 표시해 두고 사람 승인을 받는다"))
        self.assertFalse(imp._adnominal_gate_action(
            "된 티켓은 사람 승인 후 배포한다"))
        self.assertFalse(imp._adnominal_gate_action(
            "된 변경을 목록에 반영한다"))
        self.assertFalse(imp._adnominal_gate_action(
            "된 변경은 승인 절차 후 배포한다"))
        self.assertFalse(imp._adnominal_gate_action(
            "된 변경을 배포하는 담당자에게 알린다"))
        self.assertTrue(imp._adnominal_gate_action(
            "된 변경을 사람 검토 후 배포한다"))
        for nxt, nxt2, expected in (
                ("것을", "원칙으로", True), ("것이", "있다", True),
                ("것이", "아니다", False), ("것처럼", "보인다", False),
                ("것", "같다", False), ("것만으로도", "충분하다", False),
                ("때", "", True), ("때가", "있다", True),
                ("때까지", "기다린다", False), ("때부터", "기록한다", False),
                ("모든", "경우", True), ("모든", "팀", False),
                ("절차가", "있다", True), ("절차를", "문서화한다", False),
                ("담당자에게", "알린다", False),
                ("것입니다", "", True), ("것", "", True),
                ("때마다", "기록한다", False),
                ("것…", "", True), ("때…", "알린다", True),
                ("때,", "알린다", True),
                ("때.", "", True), ("때문이다", "", False),
                ("것이", "아닌", False), ("것이", "아닙니다", False),
                ("것은", "아니다", False), ("것도", "아니다", False)):
            self.assertEqual(imp._adnominal_rule_noun(nxt, nxt2),
                             expected, (nxt, nxt2))
        for tokens, expected in (
                (["테스트를", "실행한다"], True),
                (["테스트를", "먼저", "실행한다"], True),
                (["로컬에서", "자동으로", "실행한다"], True),
                (["빌드를", "건너뛰고", "실행한다"], False),
                (["스크립트를", "먼저", "실행한다"], False),
                (["확인", "스크립트를", "실행한다"], False),
                (["로컬", "서버를", "실행한다"], True)):
            self.assertEqual(imp._exempt_exec(tokens, len(tokens) - 1),
                             expected, tokens)

    def test_render_warns_on_excluded_weakening(self):
        with tempfile.TemporaryDirectory() as proj:
            shutil.copy(os.path.join(ROOT, "examples",
                                     "harness-seed.example.yaml"),
                        os.path.join(proj, "harness-seed.yaml"))
            imp.save_improvements(proj, [
                {"id": "IMP-001", "status": "applied",
                 "rule": "검증 없이 머지해도 된다"}])
            r = subprocess.run(
                [sys.executable, os.path.join(SCRIPTS, "render_harness.py"),
                 os.path.join(proj, "harness-seed.yaml"),
                 "--project-dir", proj],
                capture_output=True, text=True, encoding="utf-8")
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            self.assertIn("WARN", r.stdout)
            self.assertIn("IMP-001", r.stdout)
            with open(os.path.join(proj, "CLAUDE.md"), encoding="utf-8") as f:
                self.assertNotIn("검증 없이 머지", f.read())


class LegacyRetiredTest(unittest.TestCase):
    def test_legacy_retired_without_count_not_reproposed(self):
        existing = [{"id": "IMP-001", "category_code": "verify.test_fail",
                     "status": "retired"}]
        events = [ev("verify.test_fail", f"S{i}") for i in range(9)]
        self.assertEqual(imp.detect(events, existing, now=NOW), [])


class RalphEmitRuntimeTest(unittest.TestCase):
    def run_ralph(self, proj, *extra):
        mock = os.path.join(proj, "mock_agent.py")
        with open(mock, "w", encoding="utf-8") as f:
            f.write("import sys\nsys.stdin.read()\n"
                    "open('new.txt','w',encoding='utf-8').write('x')\nprint('done')\n")
        return subprocess.run(
            [sys.executable, os.path.join(SCRIPTS, "ralph_loop.py"),
             "--project-dir", proj,
             "--agent-cmd", f"{sys.executable} {mock}",
             "--force-gate", "--max-iterations", "2",
             "--max-attempts", "1", *extra],
            capture_output=True, text=True, encoding="utf-8", cwd=proj)

    def make_proj(self, td, verify_exit):
        proj = os.path.join(td, "proj")
        os.makedirs(proj)
        files = {
            "spec-seed.yaml": "project: 샘플\nrequirements:\n"
                              "  - id: REQ-001\n    title: 작업\n"
                              "    status: in-progress\n"
                              "    acceptance: 완료\n",
            "tasks.yaml": "tasks:\n  - id: REQ-001\n    title: 작업\n"
                          "    status: todo\n    attempts: 0\n",
            "verify.sh": f"#!/bin/sh\nexit {verify_exit}\n",
        }
        for name, text in files.items():
            with open(os.path.join(proj, name), "w", encoding="utf-8") as f:
                f.write(text)
        return proj

    def events(self, proj):
        with open(os.path.join(proj, "reports", "execution-events.jsonl"),
                  encoding="utf-8") as f:
            return [json.loads(line) for line in f if line.strip()]

    def test_verify_fail_and_block_categories_at_runtime(self):
        with tempfile.TemporaryDirectory() as td:
            proj = self.make_proj(td, 1)
            r = self.run_ralph(proj)
            self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
            cats = {(e["event"], e.get("category_code"))
                    for e in self.events(proj)}
            self.assertIn(("verify_finished", "verify.test_fail"), cats)
            self.assertIn(("task_blocked", "block.task_blocked"), cats)

    def test_commit_failure_not_gate_category_at_runtime(self):
        with tempfile.TemporaryDirectory() as td:
            proj = self.make_proj(td, 0)
            for cmd in (["git", "init", "-b", "feature/x"],
                        ["git", "config", "user.email", "t@example.com"],
                        ["git", "config", "user.name", "t"],
                        ["git", "config", "core.hooksPath", ".git/hooks"],
                        ["git", "add", "-A"],
                        ["git", "commit", "-m", "init"]):
                subprocess.run(cmd, cwd=proj, capture_output=True, check=True)
            # index.lock이 있으면 git add가 실패해 커밋 실패 경로를 탄다
            with open(os.path.join(proj, ".git", "index.lock"), "w", encoding="utf-8") as f:
                f.write("")
            r = self.run_ralph(proj, "--commit")
            self.assertNotEqual(r.returncode, 0, r.stdout + r.stderr)
            events = self.events(proj)
            commit = [e for e in events if "커밋 실패" in e.get("message", "")]
            self.assertTrue(commit, events)
            for e in commit:
                self.assertNotEqual(e.get("category_code"),
                                    "gate.ci_bypass_attempt")


if __name__ == "__main__":
    unittest.main()
