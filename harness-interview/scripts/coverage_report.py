#!/usr/bin/env python3
"""테스트 커버리지 측정 (표준 라이브러리만 사용).

coverage.py가 없는 환경을 전제로, sitecustomize 주입 + sys.settrace로
테스트가 서브프로세스로 실행하는 scripts/*.py의 라인 실행을 수집한다.
생성 스크립트 사본(프로젝트 scripts/pm_report.py 등)과 템플릿 원본은
측정 대상에서 제외한다 (템플릿은 생성본 실행으로 간접 검증된다).

usage: coverage_report.py [--tests tests]   (패키지 루트에서 실행)
종료 코드는 테스트 실행 결과를 따른다.
"""
import argparse
import dis
import json
import os
import subprocess
import sys
import os as _os
sys.path.insert(0, _os.path.dirname(_os.path.abspath(__file__)))
from _pyversion import ensure_python_version  # noqa: E402
ensure_python_version()
import tempfile

SITECUSTOMIZE = r'''
import atexit, json, os, sys
_cover_dir = os.environ.get("HARNESS_COVER_DIR")
_scripts = os.environ.get("HARNESS_COVER_SCRIPTS")
if _cover_dir and _scripts:
    _counts = {}
    def _tracer(frame, event, arg):
        filename = os.path.abspath(frame.f_code.co_filename)
        if os.path.dirname(filename) == _scripts:
            if event == "line":
                per_file = _counts.setdefault(filename, {})
                line = str(frame.f_lineno)
                per_file[line] = per_file.get(line, 0) + 1
            return _tracer
        return None
    def _dump():
        try:
            path = os.path.join(_cover_dir, f"{os.getpid()}.json")
            with open(path, "w", encoding="utf-8", newline="\n") as f:
                json.dump(_counts, f)
        except Exception:
            pass
    sys.settrace(_tracer)
    atexit.register(_dump)
'''


def executable_lines(path):
    """코드 객체에서 실행 가능 라인 번호 집합을 뽑는다."""
    with open(path, encoding="utf-8", newline="\n") as f:
        code = compile(f.read(), path, "exec")
    lines = set()
    stack = [code]
    while stack:
        current = stack.pop()
        for _, line in dis.findlinestarts(current):
            if line:
                lines.add(line)
        for const in current.co_consts:
            if hasattr(const, "co_consts"):
                stack.append(const)
    return lines


def main(argv=None):
    ap = argparse.ArgumentParser(
        description="표준 라이브러리 trace 방식 라인 커버리지 측정 "
                    "(coverage.py 불필요, 서브프로세스 포함)")
    ap.add_argument("--tests", default="tests",
                    help="테스트 디렉터리 (기본: tests)")
    args = ap.parse_args(argv)
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    scripts_dir = os.path.join(root, "scripts")
    with tempfile.TemporaryDirectory() as tmp:
        site_dir = os.path.join(tmp, "site")
        cover_dir = os.path.join(tmp, "cover")
        os.makedirs(site_dir)
        os.makedirs(cover_dir)
        with open(os.path.join(site_dir, "sitecustomize.py"), "w",
                  encoding="utf-8", newline="\n") as f:
            f.write(SITECUSTOMIZE)
        env = dict(os.environ)
        env["HARNESS_COVER_DIR"] = cover_dir
        env["HARNESS_COVER_SCRIPTS"] = scripts_dir
        env["PYTHONPATH"] = site_dir + os.pathsep + env.get("PYTHONPATH", "")
        env["PYTHONDONTWRITEBYTECODE"] = "1"
        result = subprocess.run(
            [sys.executable, "-m", "unittest", "discover", "-s", args.tests],
            cwd=root, env=env)
        covered = {}
        for name in os.listdir(cover_dir):
            if not name.endswith(".json"):
                continue
            try:
                data = json.load(open(os.path.join(cover_dir, name),
                                      encoding="utf-8"))
            except Exception:
                continue
            for filename, per_line in data.items():
                covered.setdefault(filename, set()).update(
                    int(line) for line in per_line)
    total_exec = total_covered = 0
    print("\n파일별 라인 커버리지 (scripts/*.py, 템플릿 제외):")
    for name in sorted(os.listdir(scripts_dir)):
        if not name.endswith(".py") or name.endswith("_template.py") \
                or name == "coverage_report.py":
            continue
        path = os.path.join(scripts_dir, name)
        lines = executable_lines(path)
        hit = lines & covered.get(path, set())
        total_exec += len(lines)
        total_covered += len(hit)
        pct = 100.0 * len(hit) / len(lines) if lines else 100.0
        print(f"  {name:28s} {len(hit):5d}/{len(lines):5d}  {pct:5.1f}%")
    pct = 100.0 * total_covered / total_exec if total_exec else 100.0
    print(f"  {'합계':28s} {total_covered:5d}/{total_exec:5d}  {pct:5.1f}%")
    print("주의: 생성 스크립트 사본과 *_template.py는 제외한 수치입니다. "
          "coverage.py가 있으면 그쪽이 더 정확합니다.")
    return result.returncode


if __name__ == "__main__":
    sys.exit(main())
