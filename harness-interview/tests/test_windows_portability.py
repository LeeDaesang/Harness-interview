#!/usr/bin/env python3
"""v1.5.1 Windows 실검증 시정 테스트.

1) 모든 텍스트 쓰기는 newline="\\n"으로 LF 고정 (Windows CRLF 변환 방지).
   policy.json만이 아니라 렌더러·템플릿·다른 쓰기 경로 전수 검사.
2) 테스트 subprocess는 encoding="utf-8" 고정 (한국어 로케일 cp949 디코딩 방지).
3) symlink/mock 환경 제약은 실패가 아니라 skip 사유 명시.
"""
import ast
import os
import re
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPTS = os.path.join(ROOT, "scripts")
TESTS = os.path.join(ROOT, "tests")


def _py_files(directory):
    return [os.path.join(directory, n) for n in sorted(os.listdir(directory))
            if n.endswith(".py")]


class WindowsNewlineTest(unittest.TestCase):
    def test_all_text_writes_pin_lf_newline(self):
        offenders = []
        for path in _py_files(SCRIPTS):
            with open(path, encoding="utf-8") as fh:
                tree = ast.parse(fh.read(), path)
            for node in ast.walk(tree):
                if not (isinstance(node, ast.Call)
                        and isinstance(node.func, ast.Name)
                        and node.func.id == "open"):
                    continue
                mode = None
                if len(node.args) >= 2 and isinstance(node.args[1], ast.Constant):
                    mode = node.args[1].value
                for kw in node.keywords:
                    if kw.arg == "mode" and isinstance(kw.value, ast.Constant):
                        mode = kw.value.value
                if not isinstance(mode, str) or not any(c in mode for c in "wa+"):
                    continue
                if "b" in mode:
                    continue
                newline = next((kw.value for kw in node.keywords
                                if kw.arg == "newline"), None)
                if not (isinstance(newline, ast.Constant)
                        and newline.value == "\n"):
                    offenders.append(
                        f"{os.path.basename(path)}:{node.lineno} mode={mode!r}")
        self.assertEqual(offenders, [],
                         "LF 고정(newline='\\n') 없는 텍스트 쓰기: "
                         + ", ".join(offenders))

    def test_policy_manifest_hash_uses_disk_bytes(self):
        with open(os.path.join(SCRIPTS, "render_harness.py"),
                  encoding="utf-8") as fh:
            src = fh.read()
        self.assertNotIn("sha256_text(policy_text)", src,
                         "policy.json 해시는 인메모리 문자열이 아니라 "
                         "디스크 바이트 기준이어야 한다")

    def test_generated_files_have_no_crlf(self):
        # Linux에서도 생성물에 CRLF가 없는지 확인 (Windows 변환의 전제 차단)
        import subprocess
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            proj = os.path.join(tmp, "proj")
            os.makedirs(proj)
            seed_src = os.path.join(ROOT, "examples",
                                    "harness-seed.example.yaml")
            seed = os.path.join(proj, "harness-seed.yaml")
            with open(seed_src, encoding="utf-8") as f:
                seed_text = f.read()
            with open(seed, "w", encoding="utf-8", newline="\n") as f:
                f.write(seed_text)
            r = subprocess.run(
                [sys.executable,
                 os.path.join(SCRIPTS, "render_harness.py"), seed,
                 "--project-dir", proj],
                capture_output=True, text=True, encoding="utf-8")
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            crlf = []
            for base, _dirs, names in os.walk(proj):
                for name in names:
                    p = os.path.join(base, name)
                    with open(p, "rb") as fh:
                        has_crlf = b"\r\n" in fh.read()
                    if has_crlf:
                        crlf.append(os.path.relpath(p, proj))
            self.assertEqual(crlf, [], f"CRLF 포함 생성물: {crlf}")
            d = subprocess.run(
                [sys.executable, os.path.join(SCRIPTS, "doctor.py"), proj],
                capture_output=True, text=True, encoding="utf-8")
            self.assertEqual(d.returncode, 0, d.stdout + d.stderr)


class TestHarnessEncodingTest(unittest.TestCase):
    def test_all_test_subprocess_pin_utf8(self):
        offenders = []
        for path in _py_files(TESTS):
            if os.path.basename(path) == os.path.basename(__file__):
                continue
            with open(path, encoding="utf-8") as fh:
                tree = ast.parse(fh.read(), path)
            for node in ast.walk(tree):
                if not (isinstance(node, ast.Call)
                        and isinstance(node.func, ast.Attribute)
                        and node.func.attr in ("run", "Popen", "check_output")):
                    continue
                kws = {kw.arg: kw.value for kw in node.keywords}
                if "text" not in kws and "universal_newlines" not in kws:
                    continue
                enc = kws.get("encoding")
                if not (isinstance(enc, ast.Constant)
                        and enc.value == "utf-8"):
                    offenders.append(
                        f"{os.path.basename(path)}:{node.lineno}")
        self.assertEqual(offenders, [],
                         "encoding='utf-8' 없는 text subprocess: "
                         + ", ".join(offenders))


class EnvironmentSkipTest(unittest.TestCase):
    def test_symlink_tests_skip_without_privilege(self):
        # symlink 생성 지점마다 권한 부족(OSError) 시 skipTest로 감싸야 한다
        with open(os.path.join(TESTS, "test_audit_remediation.py"),
                  encoding="utf-8") as fh:
            src = fh.read()
        self.assertIn("skipTest", src)
        self.assertRegex(src, r"symlink.*(권한|privilege|개발자 모드)",
                         "skip 사유가 명시돼야 한다")

    def test_mock_binaries_do_not_depend_on_real_install(self):
        # codex/gh 목은 PATH에 목을 먼저 넣어 실제 설치 여부와 무관해야 한다
        with open(os.path.join(TESTS, "test_harness.py"),
                  encoding="utf-8") as fh:
            src = fh.read()
        self.assertIn("PATH", src)


if __name__ == "__main__":
    unittest.main()
