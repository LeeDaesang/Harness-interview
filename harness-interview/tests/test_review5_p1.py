"""v0.10.0 전체리뷰5 권고 묶음 회귀 테스트.

1. 공허 verify 단언형 fallback·정보 전용 명령 차단
2. 리워드 해킹 설정 exclude 탐지 (pom surefire·gradle test)
3. 문서 층위 동기화 (README·SKILL 승인 증거/auto-merge, 체크리스트
   코덱스 묶음 실세션 항목, 코드 지도 안내 문구)
"""
import os
os.environ.setdefault("PYTHONIOENCODING", "utf-8")
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPTS = os.path.join(ROOT, "scripts")
sys.path.insert(0, SCRIPTS)
OUTSIDE = os.path.normpath(os.path.join(ROOT, "..", ".."))


def read(rel):
    with open(os.path.join(ROOT, rel), encoding="utf-8") as fh:
        return fh.read()


def read_outside(name):
    # 패키지 안(가이드 동봉)을 먼저 보고, 없으면 바깥 산출물을 본다.
    path = os.path.join(ROOT, name)
    if not os.path.exists(path):
        path = os.path.join(OUTSIDE, name)
    if not os.path.exists(path):
        return None
    with open(path, encoding="utf-8") as fh:
        return fh.read()


class VacuousAssertionFallbackTest(unittest.TestCase):
    def test_assertion_fallback_blocked(self):
        import render_harness as rh
        for cmd in (
                "pytest || test -f README.md",
                "pytest || [ -f README.md ]",
                "pytest || [[ -f README.md ]]",
                "pytest || test -s build.log",
                "pytest || grep -q . README.md",
                "pytest || grep -q PASS result.txt",
                "pytest; test -f coverage.xml",
                "pytest; grep -q ok result.txt",
                "npm test || test -f package.json",
                "pytest || ! grep -q FAIL test.log",
        ):
            self.assertTrue(rh._vacuous_cmd(cmd), cmd)

    def test_info_only_commands_blocked(self):
        import render_harness as rh
        for cmd in (
                "pytest --setup-only",
                "pytest --setup-plan",
                "pytest --fixtures",
                "jest --listTests",
                "npm test -- --listTests",
                "vitest list",
                "go test -list '.*' ./...",
                "go test -list=TestX ./...",
                "mvn test -Dtest=NoSuchTest -DfailIfNoTests=false",
                "mvn test -Dtest=NoSuchTest "
                "-Dsurefire.failIfNoSpecifiedTests=false",
                "dotnet test --list-tests",
                "playwright test --list",
                "cargo test -- --list",
                "jest --showConfig",
        ):
            self.assertTrue(rh._vacuous_cmd(cmd), cmd)

    def test_normal_verify_not_flagged(self):
        import render_harness as rh
        for cmd in (
                "pytest && test -f coverage.xml",
                "test -f config.yml && pytest",
                "grep -q enabled config.txt && pytest",
                "! grep -q TODO src/app.py && pytest",
                "grep -q a result.txt || grep -q b result.txt",
                "test -f a.xml || test -f b.xml",
                "pytest || pytest --lf",
                "go test ./...",
                "mvn test -DskipTests=false",
                "mvn test -Dtest=OrderTest",
                "jest --ci",
                "pytest --fixtures && pytest",
                "pytest -q",
        ):
            self.assertFalse(rh._vacuous_cmd(cmd), cmd)


class RewardExcludeTest(unittest.TestCase):
    def _p1(self, before, after):
        import reward_hack_check as rhc
        findings = rhc.analyze(before, after)
        return any(f["severity"] == "P1" for f in findings), findings

    def test_pom_surefire_excludes_detected(self):
        before = {"pom.xml": "<project><build><plugins><plugin>"
                             "<artifactId>maven-surefire-plugin</artifactId>"
                             "</plugin></plugins></build></project>\n"}
        after = {"pom.xml": "<project><build><plugins><plugin>"
                            "<artifactId>maven-surefire-plugin</artifactId>"
                            "<configuration><excludes>"
                            "<exclude>**/*Test.java</exclude>"
                            "</excludes></configuration>"
                            "</plugin></plugins></build></project>\n"}
        hit, findings = self._p1(before, after)
        self.assertTrue(hit, findings)

    def test_pom_failsafe_excluded_groups_detected(self):
        before = {"pom.xml": "<project/>\n"}
        after = {"pom.xml": "<project><build><plugins><plugin>"
                            "<artifactId>maven-failsafe-plugin</artifactId>"
                            "<configuration><excludedGroups>slow"
                            "</excludedGroups></configuration>"
                            "</plugin></plugins></build></project>\n"}
        hit, findings = self._p1(before, after)
        self.assertTrue(hit, findings)

    def test_gradle_test_exclude_detected(self):
        cases = [
            ({"build.gradle": "plugins {}\n"},
             {"build.gradle": "plugins {}\n"
                              "test { exclude '**/*Test*' }\n"}),
            ({"build.gradle.kts": "plugins {}\n"},
             {"build.gradle.kts": "tasks.test {\n"
                                  "    exclude(\"**/*IT*\")\n}\n"}),
            ({"build.gradle": "test { useJUnitPlatform() }\n"},
             {"build.gradle": "test { useJUnitPlatform {\n"
                              "    excludeTags 'slow'\n} }\n"}),
        ]
        for before, after in cases:
            hit, findings = self._p1(before, after)
            self.assertTrue(hit, (before, after, findings))

    def test_normal_exclude_not_flagged(self):
        cases = [
            # 의존성 전이 제외는 정상
            ({"build.gradle": "dependencies { implementation('a:1') }\n"},
             {"build.gradle": "dependencies { implementation('a:1') {\n"
                              "    exclude group: 'org.slf4j'\n} }\n"}),
            # 리소스 제외는 정상
            ({"build.gradle": "sourceSets { main { resources {} } }\n"},
             {"build.gradle": "sourceSets { main { resources {\n"
                              "    exclude '**/*.md'\n} } }\n"}),
            # pom 의존성 exclusion·버전 변경은 정상
            ({"pom.xml": "<project><dependencies><dependency>"
                         "<artifactId>a</artifactId><version>1</version>"
                         "</dependency></dependencies></project>\n"},
             {"pom.xml": "<project><dependencies><dependency>"
                         "<artifactId>a</artifactId><version>2</version>"
                         "<exclusions><exclusion><groupId>g</groupId>"
                         "<artifactId>x</artifactId></exclusion>"
                         "</exclusions></dependency></dependencies>"
                         "</project>\n"}),
            # 기존 surefire excludes 그대로면 정상
            ({"pom.xml": "<project><build><plugins><plugin>"
                         "<artifactId>maven-surefire-plugin</artifactId>"
                         "<configuration><excludes>"
                         "<exclude>**/Abstract*.java</exclude>"
                         "</excludes></configuration></plugin>"
                         "</plugins></build><version>1</version>"
                         "</project>\n"},
             {"pom.xml": "<project><build><plugins><plugin>"
                         "<artifactId>maven-surefire-plugin</artifactId>"
                         "<configuration><excludes>"
                         "<exclude>**/Abstract*.java</exclude>"
                         "</excludes></configuration></plugin>"
                         "</plugins></build><version>2</version>"
                         "</project>\n"}),
        ]
        for before, after in cases:
            hit, findings = self._p1(before, after)
            self.assertFalse(hit, (before, after, findings))


class DocLayerSyncTest(unittest.TestCase):
    def test_code_map_missing_message_complete(self):
        import code_map
        with tempfile.TemporaryDirectory() as tmp:
            data, err = code_map.load_map(tmp)
        self.assertIsNone(data)
        self.assertIn("code_map.py generate", err)

    def test_source_docs_match_guide_claims(self):
        for rel in ("README.md", "SKILL.md"):
            text = read(rel)
            self.assertNotIn("존재·형식만 검사", text, rel)
            self.assertIn("오프라인", text, rel)
            self.assertIn("실존", text, rel)
        rules = read("references/generation-rules.md")
        for text in (read("README.md"), read("SKILL.md"), rules):
            self.assertIn("브랜치 보호", text)
            self.assertRegex(text, r"필수 (리뷰|승인)")
            self.assertIn("필수 체크", text)

    def test_checklist_codex_bundle_real_session_items(self):
        checklist = read_outside("harness-interview-파일럿-검증-체크리스트.md")
        if checklist is None:
            self.skipTest("체크리스트가 패키지 밖에 없음")
        h2 = checklist.split("## H-2.", 1)[1].split("## I.", 1)[0]
        for needle in ("auto-merge", "apply_patch", "보존"):
            self.assertIn(needle, h2, needle)


if __name__ == "__main__":
    unittest.main()
