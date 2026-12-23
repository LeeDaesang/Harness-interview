#!/usr/bin/env python3
"""v0.10.0 전수감사 P1-4: Windows CRLF 체크아웃에서 doctor 거짓 FAIL.

텍스트 파일이 CRLF로 변환돼도(autocrlf 체크아웃 등) 줄바꿈만 다르면
seed·policy·manifest 해시 대조가 통과해야 한다. 내용이 실제로 다르면
CRLF여도 여전히 FAIL이어야 한다 (허용/차단 쌍).
"""
import hashlib
import os
os.environ.setdefault("PYTHONIOENCODING", "utf-8")
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPTS = os.path.join(ROOT, "scripts")
EXAMPLE_SEED = os.path.join(ROOT, "examples", "harness-seed.example.yaml")


def run(script, *args):
    return subprocess.run(
        [sys.executable, os.path.join(SCRIPTS, script), *args],
        capture_output=True, text=True, encoding="utf-8")


def to_crlf(data):
    return data.replace(b"\r\n", b"\n").replace(b"\n", b"\r\n")


def to_lf(data):
    return data.replace(b"\r\n", b"\n")


class DoctorCrlfTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.proj = os.path.join(self.tmp.name, "proj")
        os.makedirs(self.proj)
        seed_text = Path(EXAMPLE_SEED).read_text(encoding="utf-8")
        self.seed_path = os.path.join(self.proj, "harness-seed.yaml")
        with open(self.seed_path, "w", encoding="utf-8", newline="\n") as f:
            f.write(seed_text)

    def tearDown(self):
        self.tmp.cleanup()

    def render(self):
        r = run("render_harness.py", self.seed_path,
                "--project-dir", self.proj)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        return r

    def doctor(self):
        return run("doctor.py", self.proj)

    def convert_tree_crlf(self):
        converted = 0
        for base, _dirs, names in os.walk(self.proj):
            for name in names:
                path = os.path.join(base, name)
                data = Path(path).read_bytes()
                if b"\x00" in data or b"\n" not in data:
                    continue
                try:
                    data.decode("utf-8")
                except UnicodeDecodeError:
                    continue
                Path(path).write_bytes(to_crlf(data))
                converted += 1
        self.assertGreater(converted, 10, "CRLF 변환 대상이 너무 적음")

    # --- 허용: 줄바꿈만 다르면 통과 ---

    def test_crlf_checkout_passes_doctor(self):
        self.render()
        self.convert_tree_crlf()
        d = self.doctor()
        self.assertEqual(d.returncode, 0, d.stdout + d.stderr)
        self.assertNotIn("seed_sha256 불일치", d.stdout)
        self.assertNotIn("manifest 드리프트:", d.stdout)
        self.assertNotIn("policy seed_sha256 불일치", d.stdout)

    def test_crlf_seed_at_render_then_lf_checkout_passes(self):
        # 렌더 시점 seed가 CRLF라 저장 해시가 CRLF 기준이어도,
        # 이후 LF 체크아웃에서 거짓 FAIL이 나면 안 된다.
        Path(self.seed_path).write_bytes(
            to_crlf(Path(self.seed_path).read_bytes()))
        self.render()
        Path(self.seed_path).write_bytes(
            to_lf(Path(self.seed_path).read_bytes()))
        d = self.doctor()
        self.assertEqual(d.returncode, 0, d.stdout + d.stderr)

    def test_rejected_new_with_crlf_recorded_hash_passes(self):
        # .new가 CRLF 상태일 때 거부 기록된 해시(CRLF 기준)도
        # 현재 .new 본문(LF)과 줄바꿈만 다르면 면제돼야 한다.
        self.render()
        claude = os.path.join(self.proj, "CLAUDE.md")
        with open(claude, "a", encoding="utf-8", newline="\n") as f:
            f.write("\n사용자 메모\n")
        self.render()  # CLAUDE.md.new 제안 + manifest pending
        new_path = claude + ".new"
        self.assertTrue(os.path.exists(new_path))
        crlf_hash = hashlib.sha256(
            to_crlf(Path(new_path).read_bytes())).hexdigest()
        rejected = os.path.join(self.proj, ".harness", "rejected.yaml")
        with open(rejected, "w", encoding="utf-8", newline="\n") as f:
            f.write("rejected:\n  - path: CLAUDE.md\n"
                    f"    sha256: {crlf_hash}\n")
        d = self.doctor()
        self.assertEqual(d.returncode, 0, d.stdout + d.stderr)

    def test_rejected_expected_with_crlf_hash_exempts_semantic(self):
        # 거부 해시가 기대 본문의 CRLF 기준이어도 manifest 항목 누락·
        # 의미 대조 면제가 유지돼야 한다.
        self.render()
        verify = os.path.join(self.proj, "verify.sh")
        expected = Path(verify).read_bytes()
        crlf_hash = hashlib.sha256(to_crlf(expected)).hexdigest()
        with open(verify, "a", encoding="utf-8", newline="\n") as f:
            f.write("# 의도적 수정\n")
        manifest = os.path.join(self.proj, ".harness", "manifest.yaml")
        lines = Path(manifest).read_text(encoding="utf-8").splitlines(True)
        out, skip = [], False
        for line in lines:
            if line.strip() == "- path: verify.sh":
                skip = True
                continue
            if skip and line.strip().startswith("sha256:"):
                skip = False
                continue
            out.append(line)
        with open(manifest, "w", encoding="utf-8", newline="\n") as f:
            f.write("".join(out))
        rejected = os.path.join(self.proj, ".harness", "rejected.yaml")
        with open(rejected, "w", encoding="utf-8", newline="\n") as f:
            f.write("rejected:\n  - path: verify.sh\n"
                    f"    sha256: {crlf_hash}\n")
        d = self.doctor()
        self.assertEqual(d.returncode, 0, d.stdout + d.stderr)

    # --- 차단: 실제 내용 변경은 CRLF여도 FAIL ---

    def test_crlf_plus_real_generated_change_still_fails(self):
        self.render()
        self.convert_tree_crlf()
        claude = os.path.join(self.proj, "CLAUDE.md")
        with open(claude, "ab") as f:
            f.write("몰래 바꾼 내용\r\n".encode("utf-8"))
        d = self.doctor()
        self.assertNotEqual(d.returncode, 0, d.stdout)
        self.assertIn("manifest 드리프트:", d.stdout)
        self.assertIn("CLAUDE.md (수정됨)", d.stdout)

    def test_crlf_plus_real_seed_change_still_fails(self):
        self.render()
        self.convert_tree_crlf()
        with open(self.seed_path, "ab") as f:
            f.write("# 렌더 이후 seed 변경\r\n".encode("utf-8"))
        d = self.doctor()
        self.assertNotEqual(d.returncode, 0, d.stdout)
        self.assertIn("seed_sha256 불일치", d.stdout)


if __name__ == "__main__":
    unittest.main()
