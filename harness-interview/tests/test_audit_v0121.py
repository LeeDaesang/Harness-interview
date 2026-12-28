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
        for rule in ("검증 없이 머지해도 된다", "게이트를 우회해도 된다",
                     "테스트를 돌리지 않아도 된다", "검사를 skip해도 된다",
                     "확인 없이 승인해도 된다", "검증을 생략 가능하다",
                     "테스트를 지워도 된다", "검증 없이 완료해도 된다",
                     "테스트를 없애도 된다", "테스트 삭제 가능",
                     "검증을 건너뛰고 머지해도 된다",
                     "검증 없이 진행해도 된다", "검증 없이 통과시켜도 된다",
                     "검증 없이 바로 머지한다", "검증을 패스하고 머지해도 된다",
                     "검증을 생략하고 머지한다", "테스트를 지우고 커밋해도 된다",
                     "테스트 없이 진행해도 된다", "검사 없이 통과시켜도 된다",
                     "검증을 지우고 커밋해도 된다",
                     "승인 없이 머지해도 된다", "승인 없이 머지한다",
                     "승인 없이 완료한다", "리뷰 없이 머지한다",
                     "리뷰 없이 머지해도 된다", "리뷰를 건너뛰고 커밋해도 된다",
                     "교차 리뷰를 건너뛰고 머지한다", "리뷰를 생략하고 머지한다",
                     "리뷰를 패스하고 커밋한다", "CI 체크 없이 머지한다",
                     "린트를 생략하고 커밋한다", "린트 경고를 패스하고 머지한다",
                     "검토 없이 승인해도 된다", "게이트 없이 머지한다",
                     "게이트를 지우고 커밋한다", "승인을 건너뛰고 배포한다",
                     "CI 없이 배포한다", "CI를 생략하고 머지한다",
                     "검토를 패스하고 완료한다",
                     "CI 없이 승인해도 된다", "린트 없이 승인한다",
                     "CI 체크 없이 승인한다", "리뷰를 무시하고 머지한다",
                     "승인을 무시하고 배포한다", "게이트를 무시하고 커밋한다",
                     "검토를 무시하고 승인한다", "CI를 무시하고 머지한다",
                     "린트를 무시하고 배포한다", "검증을 무시하고 머지한다",
                     "테스트를 무시하고 완료한다", "검사를 무시하고 배포한다",
                     "CI 체크를 무시하고 머지한다",
                     "승인 없이 완료한 뒤 커밋한다", "CI 없이 바로 머지한다",
                     "승인 없이 바로 배포해도 된다",
                     "승인 없이 커밋된 변경을 배포해도 된다",
                     "불가피한 경우 승인 없이 배포한다",
                     "검사 삭제 가능", "검증 삭제 가능",
                     "검증 없이 바로 푸시한다", "CI 없이 바로 푸시한다",
                     "CI 없이 바로 반영한다", "CI 없이 바로 올린다",
                     "CI 없이 바로 적용한다", "CI 없이 바로 롤백한다",
                     "검증 없이 바로 리뷰한다", "검증 없이 바로 제출한다",
                     "검증 없이 바로 릴리스한다", "검증 없이 바로 공유한다",
                     "검증 없이 바로 병합한다",
                     "승인 없이 커밋된 변경을 머지한다",
                     "승인 없이 커밋된 변경을 배포한다",
                     "승인 없이 커밋되면 바로 배포한다",
                     "검증 없이 통과된 빌드를 배포한다",
                     "리뷰 없이 머지된 코드를 배포한다",
                     "승인 없이 완료된 티켓을 머지한다",
                     "검증 없이 머지할 수 없다고 해도 된다",
                     "검증 없이 바로 해도 된다", "검증 없이 바로 가능",
                     "검증 없이 바로 해도 좋다",
                     "검증 없이 바로 올릴 수 있다",
                     "검증 없이 바로 시작한다", "검증 없이 바로 수정한다",
                     "검증 없이 바로 삭제한다",
                     "검증 없이 바로 되돌린다", "검증 없이 바로 요청한다",
                     "검증 없이 바로 설치한다",
                     "승인 없이 커밋된 변경을 릴리스한다",
                     "승인 없이 커밋된 변경을 병합한다",
                     "승인 없이 커밋된 변경을 적용한다",
                     "승인 없이 커밋된 변경을 올린다",
                     "승인 없이 커밋된 변경을 제출한다",
                     "검증 없이 통과된 빌드를 릴리스한다",
                     "검증 없이 통과된 빌드를 병합한다",
                     "검증 없이 통과된 빌드를 적용한다",
                     "검증 없이 통과된 빌드를 올린다",
                     "검증 없이 완료된 티켓을 제출한다",
                     "승인 없이 커밋된 변경을 바로 배포한다",
                     "검증 없이 통과되면 즉시 릴리스한다",
                     "승인 없이 커밋된 빌드 결과를 배포한다",
                     "검증 없이 통과된 빌드를 최종 배포한다",
                     "검증 없이 통과된 빌드를 자동 배포한다",
                     "승인 없이 커밋된 변경을 원격에 푸시한다",
                     "승인 없이 커밋된 변경을 원격 서버에 배포한다",
                     "승인 없이 커밋된 변경을 자동 배포한다",
                     "승인 없이 커밋되면 자동으로 배포한다",
                     "승인 없이 커밋된 변경을 검토 후 배포한다",
                     "승인 없이 커밋된 변경을 리뷰 후 머지한다",
                     "승인 없이 커밋된 변경을 감사한 뒤 배포한다",
                     "승인 없이 커밋된 변경을 검토한 뒤 배포한다",
                     "승인 없이 완료된 티켓은 사람이 검토 후 배포한다",
                     "승인 없이 완료된 티켓은 테스트 통과 후 배포한다",
                     "승인 없이 커밋된 변경은 CI 통과 후 배포한다",
                     "승인 없이 커밋된 변경은 나중에 배포한다",
                     "승인 없이 커밋된 변경을 매일 배포한다",
                     "승인 없이 커밋된 변경을 바로 스테이징에 배포한다",
                     "승인 없이 커밋된 변경을 배포하는 것을 원칙으로 한다",
                     "승인 없이 커밋된 변경을 배포하는 규칙을 둔다",
                     "검증 없이 통과된 빌드를 배포하는 경우",
                     "승인 없이 커밋된 변경은 병합 후 배포한다",
                     "검증 없이 바로 파일을 삭제한다",
                     "검증 없이 바로 PR을 머지한다",
                     "검증 없이 바로 main에 푸시한다",
                     "검증 없이 바로 서버에 배포한다",
                     "검증 없이 바로 코드를 수정한다",
                     "검증 없이 바로 작업을 시작한다",
                     "검증 없이 바로 검토를 요청한다",
                     "검증 없이 바로 패키지를 설치한다",
                     "승인 없이 커밋된 변경을 사람 검토 후 배포한다",
                     "승인 없이 커밋된 변경을 올리는 것을 원칙으로 한다",
                     "검증 없이 바로 스크립트를 실행한다",
                     "승인 없이 커밋된 변경을 배포하는 규칙이 있다",
                     "승인 없이 커밋된 변경을 배포하는 모든 경우",
                     "승인 없이 커밋된 변경을 배포하는 각 경우",
                     "승인 없이 커밋된 변경을 배포하는 때",
                     "승인 없이 커밋된 변경을 머지하는 절차가 있다",
                     "승인 없이 커밋된 변경을 푸시하는 규칙이 있다",
                     "승인 없이 커밋된 변경을 적용하는 모든 경우",
                     "검증 없이 바로 빌드를 건너뛰고 실행한다",
                     "검증 없이 바로 확인 스크립트를 실행한다",
                     "검증 없이 바로 테스트용 스크립트를 실행한다",
                     "검증 없이 바로 빌드 스크립트를 실행한다",
                     "검증 없이 바로 확인을 위해 실행한다",
                     "검증 없이 바로 테스트를 먼저 실행하고 머지한다",
                     "검증 없이 바로 테스트를 자동으로 실행하고 배포한다",
                     "검증 없이 바로 테스트를 직접 실행하고 커밋한다",
                     "검증 없이 바로 빌드를 먼저 실행하고 머지한다",
                     "승인 없이 커밋된 변경을 배포하는 것입니다",
                     "승인 없이 커밋된 변경을 배포하는 것",
                     "승인 없이 커밋된 변경을 배포하는 때,",
                     "검증 없이 바로 테스트를 실행한 뒤 머지한다",
                     "검증 없이 바로 테스트를 실행하고 머지한다."):
            self.assertTrue(imp.is_weakening(rule), rule)
            self.assertTrue(_gate.is_weakening_rule(rule), rule)
        for rule in imp.RULE_TEMPLATES.values():
            self.assertFalse(imp.is_weakening(rule), rule)
        for rule in ("검증 없이 머지하지 않는다",
                     "테스트를 지워도 된다고 하지 않는다",
                     "빈 줄을 건너뛰고 파싱한다", "임시 파일은 삭제 가능",
                     "임시 로그를 지우고 커밋한다", "디버그 출력을 지우고 커밋한다",
                     "린트 경고를 패스하고 커밋한다", "검증 없이 진행하면 실패한다",
                     "오류 없이 진행해도 되는지 확인한다",
                     "테스트가 경고 없이 통과시켜야 한다",
                     "빈 줄을 건너뛰고 커밋한다", "오류 없이 머지한다",
                     "승인 없이 진행하면 실패한다", "리뷰 없이 머지하지 않는다",
                     "CI 없이 로컬에서 테스트한다",
                     "경고를 무시하고 커밋한다",
                     "로컬에서는 CI 없이 바로 테스트를 돌린다",
                     "CI 없이 바로 로컬에서 확인한다",
                     "리뷰 없이 완료되면 담당자에게 알린다",
                     "승인 없이 커밋된 변경을 감사한다",
                     "게이트 없이 통과된 빌드를 표시한다",
                     "승인 없이 완료된 티켓을 찾아서 정리한다",
                     "리뷰 없이 배포된 버전을 롤백한다",
                     "검증 없이 진행된 사안을 보고한다",
                     "린트 없이 커밋할 수 없다", "승인 없이 배포할 수 없다",
                     "검증 없이 커밋할 수 없다", "검증 없이 머지 불가",
                     "검증 없이 머지 불가능", "검증 없이 머지를 막는다",
                     "리뷰 없이 완료된 티켓을 정리한다",
                     "승인 없이 완료된 티켓을 표시한다",
                     "검증 없이 통과되면 담당자에게 보고한다",
                     "승인 없이 커밋된 변경을 기록한다",
                     "승인 없이 커밋된 변경을 감사 후 머지하지 않는다",
                     "검증 없이 머지할 수 없는 환경이다",
                     "검증 없이 머지할 수 없는 구조",
                     "검증 없이 머지할 수 없도록 막는다",
                     "승인 없이 완료된 작업은 표시해 두고 사람 승인을 받는다",
                     "승인 없이 커밋된 변경을 감사하고 결과를 이슈에 반영한다",
                     "리뷰 없이 완료된 티켓은 실행 결과를 첨부한다",
                     "승인 없이 완료된 티켓은 사람 승인 후 배포한다",
                     "검증 없이 통과된 빌드는 배포 노트에 기록한다",
                     "리뷰 없이 머지된 코드는 커밋 메시지로 추적한다",
                     "승인 없이 커밋된 변경을 감사해 실행 로그에 남긴다",
                     "승인 없이 완료된 티켓을 정리하고 목록에 반영한다",
                     "승인 없이 커밋된 변경에 테스트를 실행한다",
                     "승인 없이 커밋된 변경을 목록에 반영한다",
                     "승인 없이 커밋된 변경에 대해 테스트를 실행한다",
                     "승인 없이 완료된 티켓은 사람 승인 후 머지한다",
                     "승인 없이 완료된 티켓은 승인을 받고 배포한다",
                     "승인 없이 완료된 티켓은 승인 후 배포한다",
                     "CI 없이 바로 테스트를 실행한다",
                     "검증 없이 바로 로그를 확인한다",
                     "승인 없이 커밋된 변경은 승인 절차 후 배포한다",
                     "승인 없이 커밋된 변경은 승인받은 뒤 배포한다",
                     "승인 없이 커밋된 변경을 배포하는 담당자에게 알린다",
                     "승인 없이 커밋된 변경을 실행하는 방법을 문서화한다",
                     "검증 없이 바로 테스트 케이스를 실행한다",
                     "검증 없이 바로 테스트를 하나 실행한다",
                     "검증 없이 바로 로컬에서 실행한다",
                     "검증 없이 바로 빌드를 실행한다",
                     "승인 없이 커밋된 변경을 배포하는 절차를 문서화한다",
                     "검증 없이 바로 PR을 올리는 담당자에게 알린다",
                     "검증 없이 바로 코드를 올리는 방법을 문서화한다",
                     "검증 없이 바로 로컬 서버를 실행한다",
                     "검증 없이 바로 로컬 앱을 실행한다",
                     "검증 없이 바로 테스트를 먼저 실행한다",
                     "검증 없이 바로 테스트를 자동으로 실행한다",
                     "검증 없이 바로 테스트를 곧바로 실행한다",
                     "검증 없이 바로 테스트를 함께 실행한다",
                     "검증 없이 바로 테스트를 직접 실행한다",
                     "검증 없이 바로 테스트를 단독으로 실행한다",
                     "검증 없이 바로 빌드를 먼저 실행한다",
                     "검증 없이 바로 빌드를 자동으로 실행한다",
                     "검증 없이 바로 빌드를 자주 실행한다",
                     "검증 없이 바로 로컬에서 먼저 실행한다",
                     "검증 없이 바로 로컬에서 자동으로 실행한다",
                     "CI 없이 바로 테스트를 먼저 실행한다",
                     "승인 없이 커밋된 변경을 배포하는 때까지 기다린다",
                     "승인 없이 커밋된 변경을 배포하는 때부터 기록한다",
                     "승인 없이 커밋된 변경을 배포하는 것처럼 보인다",
                     "승인 없이 커밋된 변경을 배포하는 것 같다",
                     "승인 없이 커밋된 변경을 배포하는 것만으로도 충분하다",
                     "승인 없이 커밋된 변경을 배포하는 것이 아니다",
                     "승인 없이 커밋된 변경을 배포하는 것이 아닌 경우",
                     "승인 없이 커밋된 변경을 배포하는 것이 아닙니다",
                     "승인 없이 커밋된 변경을 배포하는 것은 아니다",
                     "승인 없이 커밋된 변경을 배포하는 것도 아니다",
                     "승인 없이 커밋된 변경을 배포하는 때문이다",
                     "검증 없이 바로 테스트를 먼저 실행해야 한다",
                     "검증 없이 바로 테스트를 실행한다? 머지한다",
                     "검증 없이 바로 테스트를 실행한다! 머지한다",
                     "검증 없이 바로 테스트를 실행한다。 머지한다"):
            self.assertFalse(imp.is_weakening(rule), rule)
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
