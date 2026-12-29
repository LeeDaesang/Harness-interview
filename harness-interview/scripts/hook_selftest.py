#!/usr/bin/env python3
"""생성 하네스 보호 훅 로컬 자가진단.

대상 프로젝트의 .claude/hooks/protect_paths.py를 케이스 fixture
(hook_selftest_cases.json, 단일 원본)의 차단·허용 쌍으로 직접 실행해
종료 코드가 기대와 같은지 확인한다. 파일을 만들거나 고치지 않는다
(읽기와 훅 실행만 한다).

주의: 이 진단은 훅 스크립트 자체가 막고 여는지를 보는 것이다.
실제 세션에서 호스트(Claude Code·Codex·OpenCode)가 훅을 불러 준다는
뜻이 아니다. 세션 발동 여부는 실제 세션에서 따로 확인해야 한다.
대상 프로젝트의 훅 스크립트를 실제로 실행하므로 신뢰한 프로젝트에서만
실행한다.

사용법:
  python3 scripts/hook_selftest.py [프로젝트경로] [--json] [--timeout 초]
종료 코드: 0=전부 기대대로, 1=기대와 다른 케이스 있음, 2=훅·케이스 fixture를 찾지 못하거나 fixture가 잘못됨.
사람용 출력은 같은 stderr를 한 번만 보여 주고, --json은 케이스별 stderr를 그대로 담는다.
"""
import argparse
import json
import math
import os
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from _pyversion import ensure_python_version, ensure_utf8_output  # noqa: E402

CASES_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                          "hook_selftest_cases.json")
HOOK_REL = os.path.join(".claude", "hooks", "protect_paths.py")
NOTE = ("훅 스크립트 자체의 차단·허용만 확인합니다. 실제 세션에서 "
        "호스트가 훅을 불러 준다는 뜻이 아닙니다.")


def load_cases(path=CASES_PATH):
    """케이스 fixture를 읽고 형식을 검증한다. 잘못되면 ValueError."""
    try:
        with open(path, encoding="utf-8") as f:
            cases = json.load(f)["cases"]
    except (OSError, ValueError, KeyError, TypeError) as exc:
        raise ValueError("케이스 fixture를 읽지 못했습니다: {} ({})".format(path, exc))
    if not isinstance(cases, list):
        raise ValueError("케이스 fixture의 cases는 리스트여야 합니다: " + path)
    if not cases:
        raise ValueError("케이스 fixture가 비어 있습니다: " + path)
    seen = set()
    for case in cases:
        if not isinstance(case, dict) or not {"id", "label", "expect_exit"} <= set(case):
            raise ValueError("케이스에 id·label·expect_exit가 필요합니다: {!r}".format(case)[:120])
        if not isinstance(case["id"], str) or not isinstance(case["label"], str):
            raise ValueError("케이스 id·label은 문자열이어야 합니다: " + str(case["id"]))
        if case["id"] in seen:
            raise ValueError("케이스 id가 중복됩니다: " + case["id"])
        seen.add(case["id"])
        if type(case["expect_exit"]) is not int or case["expect_exit"] not in (0, 2):
            raise ValueError("expect_exit는 0 또는 2여야 합니다: " + case["id"])
        if ("payload" in case) == ("raw" in case):
            raise ValueError("케이스는 payload와 raw 중 하나만 가져야 합니다: " + case["id"])
        if "payload" in case and not isinstance(case["payload"], dict):
            raise ValueError("케이스 payload는 객체여야 합니다: " + case["id"])
        if "raw" in case and not isinstance(case["raw"], str):
            raise ValueError("케이스 raw는 문자열이어야 합니다: " + case["id"])
    return cases


def run_case(hook_path, project, case, runner=subprocess.run, timeout=30):
    if "raw" in case:
        stdin = case["raw"]
    else:
        # 경로에 따옴표 등이 있어도 JSON이 깨지지 않게 이스케이프해 치환
        escaped = json.dumps(project.replace("\\", "/"), ensure_ascii=False)[1:-1]
        payload = json.loads(json.dumps(case["payload"]).replace(
            "{project}", escaped))
        stdin = json.dumps(payload, ensure_ascii=False)
    try:
        result = runner([sys.executable, hook_path], input=stdin,
                        capture_output=True, text=True, encoding="utf-8",
                        cwd=project, timeout=timeout)
        exit_code = result.returncode
        stderr = "\n".join((result.stderr or "").strip().splitlines()[:3])
    except (OSError, subprocess.TimeoutExpired) as exc:
        exit_code = None
        stderr = str(exc)
    return {"id": case["id"], "label": case["label"],
            "expect_exit": case["expect_exit"], "exit_code": exit_code,
            "ok": exit_code == case["expect_exit"], "stderr": stderr}


def selftest(project, runner=subprocess.run, timeout=30, cases_path=CASES_PATH):
    project = os.path.abspath(project)
    hook_path = os.path.join(project, HOOK_REL)
    if not os.path.isfile(hook_path):
        return {"project": project, "hook": hook_path, "note": NOTE,
                "error": "보호 훅을 찾지 못했습니다: " + HOOK_REL,
                "cases": [], "passed": 0, "failed": 0}
    try:
        cases = load_cases(cases_path)
    except ValueError as exc:
        return {"project": project, "hook": hook_path, "note": NOTE,
                "error": str(exc), "cases": [], "passed": 0, "failed": 0}
    results = [run_case(hook_path, project, case, runner=runner,
                        timeout=timeout)
               for case in cases]
    passed = sum(1 for r in results if r["ok"])
    return {"project": project, "hook": hook_path, "note": NOTE,
            "cases": results, "passed": passed,
            "failed": len(results) - passed}


def main(argv=None):
    ensure_python_version()
    ensure_utf8_output()
    parser = argparse.ArgumentParser(
        description="생성 하네스 보호 훅 자가진단 (파일 무변경)")
    parser.add_argument("project", nargs="?", default=".",
                        help="대상 프로젝트 경로 (기본: 현재 폴더)")
    parser.add_argument("--json", action="store_true",
                        help="결과를 JSON으로 출력")
    parser.add_argument("--timeout", type=float, default=30,
                        help="케이스당 훅 실행 제한 시간(초, 기본 30)")
    args = parser.parse_args(argv)
    if not math.isfinite(args.timeout) or args.timeout <= 0:
        parser.error("--timeout은 0보다 큰 초 단위 숫자여야 합니다")
    report = selftest(args.project, timeout=args.timeout)
    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    elif report.get("error"):
        print(report["error"])
        print(report["note"])
    else:
        seen_stderr = set()
        for r in report["cases"]:
            mark = "OK " if r["ok"] else "FAIL"
            print("[{}] {} (기대 exit {}, 실제 exit {})".format(
                mark, r["label"], r["expect_exit"], r["exit_code"]))
            if not r["ok"] and r["stderr"]:
                if r["stderr"] in seen_stderr:
                    print("     (위와 같은 stderr)")
                else:
                    seen_stderr.add(r["stderr"])
                    print("     " + r["stderr"])
        print("통과 {}/{}건. {}".format(
            report["passed"], len(report["cases"]), report["note"]))
    if report.get("error"):
        return 2
    return 0 if report["failed"] == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
