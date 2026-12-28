#!/usr/bin/env python3
"""생성 하네스 보호 훅 로컬 자가진단.

대상 프로젝트의 .claude/hooks/protect_paths.py를 케이스 fixture
(hook_selftest_cases.json, 단일 원본)의 차단·허용 쌍으로 직접 실행해
종료 코드가 기대와 같은지 확인한다. 파일을 만들거나 고치지 않는다
(읽기와 훅 실행만 한다).

주의: 이 진단은 훅 스크립트 자체가 막고 여는지를 보는 것이다.
실제 세션에서 호스트(Claude Code·Codex·OpenCode)가 훅을 불러 준다는
뜻이 아니다. 세션 발동 여부는 실제 세션에서 따로 확인해야 한다.

사용법:
  python3 scripts/hook_selftest.py [프로젝트경로] [--json]
종료 코드: 0=전부 기대대로, 1=기대와 다른 케이스 있음, 2=훅을 찾지 못함.
"""
import argparse
import json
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
    with open(path, encoding="utf-8") as f:
        return json.load(f)["cases"]


def run_case(hook_path, project, case, runner=subprocess.run):
    if "raw" in case:
        stdin = case["raw"]
    else:
        payload = json.loads(json.dumps(case["payload"]).replace(
            "{project}", project.replace("\\", "/")))
        stdin = json.dumps(payload, ensure_ascii=False)
    try:
        result = runner([sys.executable, hook_path], input=stdin,
                        capture_output=True, text=True, encoding="utf-8",
                        cwd=project, timeout=30)
        exit_code = result.returncode
        stderr = (result.stderr or "").strip()
    except (OSError, subprocess.TimeoutExpired) as exc:
        exit_code = None
        stderr = str(exc)
    return {"id": case["id"], "label": case["label"],
            "expect_exit": case["expect_exit"], "exit_code": exit_code,
            "ok": exit_code == case["expect_exit"], "stderr": stderr}


def selftest(project, runner=subprocess.run):
    project = os.path.abspath(project)
    hook_path = os.path.join(project, HOOK_REL)
    if not os.path.isfile(hook_path):
        return {"project": project, "hook": hook_path, "note": NOTE,
                "error": "보호 훅을 찾지 못했습니다: " + HOOK_REL,
                "cases": [], "passed": 0, "failed": 0}
    results = [run_case(hook_path, project, case, runner=runner)
               for case in load_cases()]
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
    args = parser.parse_args(argv)
    report = selftest(args.project)
    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    elif report.get("error"):
        print(report["error"])
        print(report["note"])
    else:
        for r in report["cases"]:
            mark = "OK " if r["ok"] else "FAIL"
            print("[{}] {} (기대 exit {}, 실제 exit {})".format(
                mark, r["label"], r["expect_exit"], r["exit_code"]))
            if not r["ok"] and r["stderr"]:
                print("     " + r["stderr"])
        print("통과 {}/{}건. {}".format(
            report["passed"], len(report["cases"]), report["note"]))
    if report.get("error"):
        return 2
    return 0 if report["failed"] == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
